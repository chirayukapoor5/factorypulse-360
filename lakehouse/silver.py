"""Typed factory snapshots and incremental observation processing with Spark/Delta."""

from contextlib import closing, contextmanager
import logging
import os
from pathlib import Path
import sqlite3
import shutil

from delta import DeltaTable, configure_spark_with_delta_pip
from pyspark.sql import SparkSession, Window, functions as F, types as T

from lakehouse.storage import new_directory, read_json, write_json
from src.bi_handoff import TABLES, export_handoff
from src import load_external_ai4i, load_sqlite, validate

LOGGER = logging.getLogger(__name__)
OBS_PATH = "silver/delta/observations"
SPARK_TYPES = {"INTEGER": T.LongType(), "BOOLEAN": T.LongType(), "REAL": T.DoubleType(),
               "TEXT": T.StringType(), "TIME": T.StringType(), "DATE": T.StringType()}


@contextmanager
def spark_session():
    threads = int(os.environ.get("FP_SPARK_THREADS", "2"))
    if not 1 <= threads <= 8:
        raise ValueError("FP_SPARK_THREADS must be between 1 and 8")
    builder = (SparkSession.builder.master(f"local[{threads}]").appName("FactoryPulseLakehouse")
               .config("spark.ui.enabled", "false")
               .config("spark.driver.memory", os.environ.get("FP_SPARK_MEMORY", "768m"))
               .config("spark.sql.shuffle.partitions", str(threads))
               .config("spark.databricks.delta.snapshotPartitions", str(threads))
               .config("spark.sql.session.timeZone", "UTC")
               .config("spark.sql.ansi.enabled", "false")
               .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
               .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog"))
    jars = os.environ.get("FP_DELTA_JARS")
    if jars:
        builder = builder.config("spark.jars", jars)
    else:
        builder = configure_spark_with_delta_pip(builder)
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        yield spark
    finally:
        spark.stop()


def materialize_factory(spark, root, factory_id):
    """Reuse V2's domain rules on the small factory snapshot, then enforce Spark types."""
    dest = root / "silver" / "factory" / factory_id
    if dest.exists():
        return
    source = root / "bronze" / "factory" / factory_id / "raw"
    with new_directory(dest) as stage:
        work = stage / "validation"
        validate.run_validation(source, work, strict=True)
        compat = work / "types.db"
        load_sqlite.load_sqlite(compat, work, work)
        load_external_ai4i.load_ai4i(compat)
        with closing(sqlite3.connect(compat)) as conn:
            for table in TABLES:
                columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
                schema = T.StructType([
                    T.StructField(name, SPARK_TYPES[kind], not (notnull or pk))
                    for _, name, kind, notnull, _, pk in columns
                ])
                rows = conn.execute(f"SELECT * FROM {table}").fetchall()
                spark.createDataFrame(rows, schema=schema).coalesce(1).write.parquet(str(stage / table))
        write_json(stage / "dq.json", read_json(work / "validation_summary.json"))
        # Build an independent SQLite reference for this exact input snapshot.
        export_handoff(compat, work / "reference")
        shutil.copyfile(work / "reference" / "kpi_reference.csv", stage / "v2_reference.csv")
        # The temporary compatibility dataset stays inside staging.
        shutil.rmtree(work)
    LOGGER.info("stage=silver_factory snapshot=%s", factory_id)


def _classify(raw, machines, manifest):
    days = F.to_date("event_timestamp")
    requested = F.lit(manifest["requested_date"]).cast("date")
    cleaned = (raw.withColumn("event_timestamp", F.to_timestamp("event_time"))
               .withColumn("reading_value", F.col("reading").cast("double"))
               .withColumn("event_date", days)
               .withColumn("firmware_revision", F.when(F.col("stream") == "sensor",
                                                        F.coalesce("firmware_revision", F.lit("cal-v1")))))
    missing_id = ((F.col("stream") == "sensor") &
                  (F.col("machine_id").isNull() | (F.trim("machine_id") == "")))
    rules = {
        "NullPrimaryIdentifier": missing_id | F.col("event_time").isNull() | F.col("sensor_name").isNull(),
        "InvalidTimestamp": F.col("event_time").isNotNull() & F.col("event_timestamp").isNull(),
        "FutureEvent": days > requested,
        "InvalidReading": (F.col("reading_value").isNull() | F.isnan("reading_value") |
                           (F.abs("reading_value") == float("inf"))),
        "OrphanMachine": (F.col("stream") == "sensor") & ~missing_id & ~F.col("machine_id").isin(machines),
        "InvalidCategory": F.when(F.col("stream") == "sensor",
                                  (~F.col("unit").eqNullSafe(F.lit("C"))) | (~F.col("sensor_name").isin("temperature")) |
                                  (~F.col("firmware_revision").isin("cal-v1", "cal-v2")))
                               .otherwise(~F.col("sensor_name").isin("temperature_2m", "wind_speed_10m")),
    }
    return (cleaned.withColumn("rules", F.array_compact(F.array(*[
                F.when(F.coalesce(predicate, F.lit(False)), F.lit(rule)) for rule, predicate in rules.items()
            ])))
            .withColumn("record_id", F.concat_ws(":", F.lit(manifest["batch_id"]), F.col("ordinal")))
            .withColumn("event_id", F.sha2(F.concat_ws("|", "source", F.coalesce("machine_id", F.lit("-")),
                                                       "sensor_name", F.col("event_timestamp").cast("string")), 256))
            .withColumn("batch_id", F.lit(manifest["batch_id"]))
            .withColumn("ingested_at", F.to_timestamp(F.lit(manifest["ingested_at"])))
            .withColumn("is_late", days < requested))


def materialize_observations(spark, root, batch_id, machines, max_reject_rate=0.05):
    source = root / "bronze" / "observations" / batch_id
    manifest = read_json(source / "manifest.json")
    dest = root / "silver" / "observations" / batch_id
    if dest.exists():
        return read_json(dest / "dq.json")
    raw = spark.read.parquet(str(source / "events.parquet"))
    classified = _classify(raw, machines, manifest).persist()
    valid = classified.where(F.size("rules") == 0)
    ranked = valid.withColumn("duplicate_rank", F.row_number().over(
        Window.partitionBy("event_id").orderBy("ordinal"))).persist()
    duplicate = ranked.where("duplicate_rank > 1").withColumn("rules", F.array(F.lit("DuplicateEvent")))
    invalid = classified.where(F.size("rules") > 0)
    rejected = invalid.unionByName(duplicate.drop("duplicate_rank"))
    candidate = ranked.where("duplicate_rank = 1").select(
        "event_id", "record_id", "event_date", "event_timestamp", "stream", "source",
        "machine_id", "sensor_name", "reading_value", "unit", "firmware_revision",
        "batch_id", "ingested_at", "is_late",
    )
    try:
        n_valid = candidate.count()
        quarantine = rejected.agg(F.count("*"), F.sum(F.size("rules"))).first()
        if n_valid + quarantine[0] != manifest["rows"]:
            raise ValueError("Silver observation conservation failed")
        if quarantine[0] / max(1, manifest["rows"]) > max_reject_rate:
            failed = root / "silver" / "rejected_batches" / batch_id
            if not failed.exists():
                with new_directory(failed) as stage:
                    rejected.write.parquet(str(stage / "quarantine"))
                    write_json(stage / "dq.json", {
                        "raw": manifest["rows"], "accepted": n_valid, "quarantined": quarantine[0],
                        "violations": quarantine[1] or 0, "status": "FAILED",
                    })
            raise ValueError(f"Observation quality gate failed before Delta write: {quarantine[0]} quarantined")
        target = root / OBS_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        dates = [row[0].isoformat() for row in candidate.select("event_date").distinct().collect()]
        date_predicate = ", ".join(f"DATE '{day}'" for day in sorted(dates))
        if not DeltaTable.isDeltaTable(spark, str(target)):
            candidate.write.format("delta").partitionBy("event_date").save(str(target))
        elif dates:
            # Restrict target partition scans to actual event dates, including late arrivals.
            (DeltaTable.forPath(spark, str(target)).alias("t")
             .merge(candidate.alias("s"), f"t.event_date IN ({date_predicate}) "
                                           "AND t.event_date = s.event_date AND t.event_id = s.event_id")
             .whenNotMatchedInsertAll().execute())
        table = DeltaTable.forPath(spark, str(target))
        version = table.history(1).select("version").first()[0]
        committed = (spark.read.format("delta").option("versionAsOf", version).load(str(target))
                     .where(F.col("event_date").isin(dates) & (F.col("batch_id") == batch_id)))
        metrics = committed.agg(F.count("*"), F.sum(F.col("is_late").cast("long")),
                                F.max("event_timestamp")).first()
        summary = {
            "raw": manifest["rows"], "accepted": n_valid, "quarantined": quarantine[0],
            "violations": quarantine[1] or 0, "inserted": metrics[0], "already_present": n_valid - metrics[0],
            "late_inserted": metrics[1] or 0,
            "latest_event_utc": metrics[2].isoformat() + "Z" if metrics[2] else None,
            "delta_version": version, "event_dates": sorted(dates),
        }
        with new_directory(dest) as stage:
            rejected.write.parquet(str(stage / "quarantine"))
            # The bridge is immutable and contains only rows this batch inserted into Delta.
            committed.write.parquet(str(stage / "bridge"))
            write_json(stage / "dq.json", summary)
        LOGGER.info("stage=silver_observations batch_id=%s metrics=%s", batch_id, summary)
        return summary
    finally:
        ranked.unpersist()
        classified.unpersist()


def inspect_history(root):
    with spark_session() as spark:
        target = str(Path(root) / OBS_PATH)
        table = DeltaTable.forPath(spark, target)
        for row in table.history().select("version", "operation", "operationMetrics").collect():
            print(row.asDict())
        first = spark.read.format("delta").option("versionAsOf", 0).load(target)
        print(f"Version 0 rows: {first.count()}. Current rows: {table.toDF().count()}.")

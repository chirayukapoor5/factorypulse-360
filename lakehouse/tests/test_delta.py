from datetime import date
import pytest

from delta import DeltaTable

from lakehouse.bronze import ingest_observations
from lakehouse.silver import OBS_PATH, materialize_observations, spark_session

HEADER = "event_time,machine_id,sensor_name,reading,unit,firmware_revision\n"


def test_delta_dedup_quarantine_late_delivery_and_time_travel(tmp_path):
    machines = ["M111"]
    first = ingest_observations(tmp_path, date(2024, 1, 1), "fixture", 1, machines)
    events = tmp_path / "late.csv"
    events.write_text(HEADER +
                      "2024-01-01T04:00:00Z,M111,temperature,42,C,cal-v1\n" * 2 +
                      "2024-01-02T01:00:00Z,,temperature,40,C,cal-v2\n" +
                      "2024-01-02T02:00:00Z,M111,temperature,oops,C,cal-v2\n")
    second = ingest_observations(tmp_path, date(2024, 1, 2), "fixture", 1, machines, events)
    with spark_session() as spark:
        a = materialize_observations(spark, tmp_path, first, machines)
        target = str(tmp_path / OBS_PATH)
        with pytest.raises(ValueError, match="before Delta write"):
            materialize_observations(spark, tmp_path, second, machines, 0)
        assert DeltaTable.forPath(spark, target).history(1).first()["version"] == a["delta_version"]
        b = materialize_observations(spark, tmp_path, second, machines, 0.1)
        assert (b["quarantined"], b["violations"], b["late_inserted"]) == (3, 3, 1)
        assert b == materialize_observations(spark, tmp_path, second, machines, 0.1)
        delta = DeltaTable.forPath(spark, target)
        assert delta.history(1).first()["operation"] == "MERGE"
        assert spark.read.format("delta").option("versionAsOf", 0).load(target).count() == 49
        assert delta.toDF().count() == 98


def test_missing_sensor_unit_is_quarantined(tmp_path):
    events = tmp_path / "short.csv"
    events.write_text("event_time,machine_id,sensor_name,reading,unit\n"
                      "2024-01-02T00:00:00Z,M111,temperature,40\n"
                      "2024-01-02T01:00:00Z,M111,temperature,41,C\n")
    machines = ["M111"]
    batch = ingest_observations(tmp_path, date(2024, 1, 2), "fixture", 1, machines, events)

    with spark_session() as spark:
        metrics = materialize_observations(spark, tmp_path, batch, machines)
        assert (metrics["accepted"], metrics["quarantined"], metrics["violations"]) == (49, 1, 1)
        quarantine = tmp_path / "silver" / "observations" / batch / "quarantine"
        rejected = spark.read.parquet(str(quarantine)).select("unit", "rules").collect()
        assert len(rejected) == 1
        assert (rejected[0].unit, rejected[0].rules) == (None, ["InvalidCategory"])
        rows = (DeltaTable.forPath(spark, str(tmp_path / OBS_PATH)).toDF()
                .where("stream = 'sensor'").select("reading_value", "unit").collect())
        assert [(row.reading_value, row.unit) for row in rows] == [(41.0, "C")]

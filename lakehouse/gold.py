"""Build the DuckDB/dbt warehouse in staging and reconcile it to V2."""

import csv
import json
import logging
import math
import os
from pathlib import Path
import shutil
import subprocess

import duckdb

from lakehouse.storage import REPO, current_snapshot, read_json, write_json
from src.bi_handoff import TABLES

LOGGER = logging.getLogger(__name__)
DBT = REPO / "lakehouse" / "dbt"
MODELS = {
    "DimDate": "dim_date",
    "DimShift": "dim_shift",
    "DimLine": "dim_line",
    "DimMachine": "dim_machine",
    "DimProduct": "dim_product",
    "DimReason": "dim_reason",
    "FactProduction": "fact_production",
    "FactDowntime": "fact_downtime",
    "FactQuality": "fact_quality",
    "FactEnergy": "fact_energy",
    "FactSensor": "fact_legacy_sensor",
    "FactDQExceptions": "fact_dq_exceptions"
}
FLOAT_TOLERANCE = 1e-8
EXACT_METRICS = {"ScheduledMachineShifts", "ProductionObservedShifts", "DowntimeObservedShifts",
                 "EnergyObservedShifts", "TotalUnits", "TargetUnits", "GoodUnits",
                 "RejectedUnits", "TargetVarianceUnits"}


def _dbt(command, stage, database, variables):
    cli = os.environ.get("FP_DBT_CLI") or shutil.which("dbt")
    if not cli:
        raise FileNotFoundError("dbt is unavailable. Install the lakehouse requirements.")
    args = [cli, "--log-path", str(stage / "dbt-logs"), *command, "--project-dir", str(DBT),
            "--profiles-dir", str(DBT), "--target-path", str(stage / "dbt-target"),
            "--vars", json.dumps(variables)]
    env = {**os.environ, "FP_DBT_DATABASE": str(database), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    result = subprocess.run(args, env=env, check=False)
    if result.returncode:
        raise ValueError(f"dbt {' '.join(command)} failed with exit {result.returncode}")


def build(root, stage, state):
    database = stage / "gold.duckdb"
    database.with_suffix(".duckdb.wal").unlink(missing_ok=True)
    database.unlink(missing_ok=True)
    previous = current_snapshot(root)
    previous_batches = []
    if previous:
        shutil.copyfile(previous / database.name, database)
        previous_batches = read_json(previous / "pipeline.json")["applied_batches"]
    batches = sorted(p.name for p in (root / "silver" / "observations").iterdir()
                     if (p / "dq.json").is_file() and len(p.name) == 64)
    fresh = sorted(set(batches) - set(previous_batches))
    variables = {
        "factory_path": (root / "silver" / "factory" / state["factory_id"]).as_posix().replace("'", "''"),
        "observation_paths": [(root / "silver" / "observations" / b / "bridge" / "*.parquet").as_posix().replace("'", "''")
                              for b in (fresh or batches[:1])],
        "new_batches": fresh,
    }
    _dbt(["build"], stage, database, variables)
    results_path = stage / "dbt-target" / "run_results.json"
    status = read_json(results_path)
    _dbt(["docs", "generate"], stage, database, variables)
    write_json(results_path, status)
    state.update(parent_run_id=previous.name if previous else None, applied_batches=batches,
                 new_batches=fresh)
    LOGGER.info("stage=gold dbt_results=%d incremental_batches=%d", len(status["results"]), len(fresh))


def _reference(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return {(row["Scope"], row["Entity"]): row for row in csv.DictReader(stream)}


def reconcile(root, stage, state):
    expected = _reference(root / "silver" / "factory" / state["factory_id"] / "v2_reference.csv")
    with duckdb.connect(str(stage / "gold.duckdb"), read_only=True) as db:
        cursor = db.execute("select * from mart_kpi_reference")
        columns = [d[0] for d in cursor.description]
        actual = {(row[0], row[1]): dict(zip(columns, row, strict=True)) for row in cursor.fetchall()}
        measures = {
            "ProducedUnits": ("fact_production", "ProducedUnits", "TotalUnits"),
            "GoodUnits": ("fact_production", "GoodUnits", "GoodUnits"),
            "DowntimeMinutes": ("fact_downtime", "DowntimeMinutes", "DowntimeMinutes"),
            "EnergyKWh": ("fact_energy", "EnergyKWh", "TotalEnergyKWh"),
        }
        totals = []
        factory = actual["Factory", "All machines"]
        for metric, (table, column, kpi) in measures.items():
            total = db.execute(f"select coalesce(sum({column}), 0) from {table}").fetchone()[0]
            aggregate = factory[kpi] or 0
            tolerance = 0 if metric.endswith("Units") else FLOAT_TOLERANCE
            difference = abs(total - aggregate)
            totals.append([metric, total, aggregate, difference, tolerance,
                           "BALANCED" if difference <= tolerance else "UNBALANCED"])
    if actual.keys() != expected.keys():
        raise ValueError("Gold and SQLite reference scopes differ")
    if set(columns) != set(next(iter(expected.values()))):
        raise ValueError("Gold and SQLite reference columns differ")
    max_delta = 0.0
    compared = 0
    failures = []
    for key, row in expected.items():
        for name, value in row.items():
            if name in {"Scope", "Entity"}:
                continue
            result = actual[key][name]
            if value == "" and result is None:
                continue
            tolerance = 0 if name in EXACT_METRICS else FLOAT_TOLERANCE
            compared += 1
            if result is None or value == "" or not math.isclose(float(value), result, rel_tol=0, abs_tol=tolerance):
                failures.append((key, name, value, result))
                continue
            max_delta = max(max_delta, abs(float(value) - result))
    if failures or any(row[-1] != "BALANCED" for row in totals):
        raise ValueError(f"Gold KPI reconciliation failed: {failures[:3]} totals={totals}")
    result = {"status": "BALANCED", "scopes": len(actual), "values_compared": compared,
              "max_absolute_difference": max_delta, "tolerance": FLOAT_TOLERANCE}
    write_json(stage / "reconciliation.json", result)
    LOGGER.info("stage=reconcile result=%s", result)
    return totals


def csv_rows(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n", quoting=csv.QUOTE_ALL)
        writer.writerow(columns)
        writer.writerows(rows)


def export(root, stage, state):
    handoff = stage / "bi_handoff"
    exported = {}
    with duckdb.connect(str(stage / "gold.duckdb"), read_only=True) as db:
        files = {
            **{f"{TABLES[table]}/{table}.csv": (model, "1") for table, model in MODELS.items()},
            "kpi_reference.csv": ("mart_kpi_reference", "Scope, Entity"),
            "quality_coverage.csv": ("mart_quality_coverage", "ProductFamily"),
            "throughput.csv": ("mart_throughput", "Date, LineName"),
        }
        for file, (model, order) in files.items():
            cursor = db.execute(f"select * from {model} order by {order}")
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()
            csv_rows(handoff / file, columns, rows)
            exported[file] = {"rows": len(rows), "columns": columns}
    write_json(handoff / "export_manifest.json", exported)
    factory = read_json(root / "silver" / "factory" / state["factory_id"] / "dq.json")
    write_json(handoff / "validation_summary.json", factory)
    shutil.copyfile(stage / "reconciliation_report.csv", handoff / "reconciliation_report.csv")
    shutil.copyfile(stage / "reconciliation.json", handoff / "kpi_parity.json")


def monitoring(root, stage, state, completed_at, elapsed):
    factory = read_json(root / "silver" / "factory" / state["factory_id"] / "dq.json")
    obs = read_json(root / "silver" / "observations" / state["batch_id"] / "dq.json")
    latest = max((read_json(root / "silver" / "observations" / batch / "dq.json")["latest_event_utc"] or ""
                  for batch in state["applied_batches"]), default="")
    manifest = read_json(root / "bronze" / "observations" / state["batch_id"] / "manifest.json")
    from datetime import datetime
    freshness_hours = round((datetime.fromisoformat(completed_at) -
                             datetime.fromisoformat(latest.replace("Z", "+00:00"))).total_seconds() / 3600, 3) if latest else None
    status = {
        "RunId": state["run_id"], "LastSuccessfulRefreshUTC": completed_at,
        "LatestSourceEventUTC": latest, "DataFreshnessHours": freshness_hours,
        "ObservationIngestedUTC": manifest["ingested_at"], "FactoryRaw": factory["raw"],
        "FactoryAccepted": factory["accepted"], "FactoryRejected": factory["quarantined"],
        "ObservationRaw": obs["raw"], "ObservationAccepted": obs["accepted"],
        "ObservationRejected": obs["quarantined"], "DurationSeconds": round(elapsed, 3),
        "DataQualityStatus": "PASS", "ReconciliationStatus": "BALANCED",
    }
    csv_rows(stage / "bi_handoff" / "pipeline_status.csv", status.keys(), [status.values()])
    return status

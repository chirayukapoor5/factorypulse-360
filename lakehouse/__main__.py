"""Command-line runner shared by local execution and the Airflow tasks."""

import argparse
import csv
from datetime import date, datetime
import logging
import os
from pathlib import Path
import re
import shutil
import time

import requests

from lakehouse import bronze, gold
from lakehouse.storage import REPO, current_snapshot, new_directory, read_json, utc_now, write_json, writer_lock

LOGGER = logging.getLogger(__name__)
STAGES = ("ingest", "bronze_check", "silver", "quality", "gold", "reconcile", "export", "publish")
DEFAULT_FACTORY = REPO / "data" / "raw" / "faulty"


def read_machines(path):
    with (path / "DimMachine.csv").open(newline="", encoding="utf-8-sig") as file:
        return [row["MachineId"] for row in csv.DictReader(file)]


def _stage(name, root, directory, state):
    opts = state["options"]
    if os.environ.get("FP_FAIL_STAGE") == name:
        raise ValueError(f"Injected {name} failure")
    if name == "ingest":
        source = Path(opts["factory_dir"])
        machines = read_machines(source)
        if not machines or len(machines) != len(set(machines)):
            raise ValueError("Factory machine IDs must be nonempty and unique")
        state["factory_id"] = bronze.ingest_factory(root, source)
        state["batch_id"] = bronze.ingest_observations(
            root, date.fromisoformat(opts["event_date"]), opts["weather_mode"], opts["sensor_count"],
            machines, Path(opts["events_csv"]) if opts["events_csv"] else None,
        )
    elif name == "bronze_check":
        bronze.validate_bronze(root, state["factory_id"], state["batch_id"])
    elif name == "silver":
        from lakehouse.silver import materialize_factory, materialize_observations, spark_session

        source = root / "bronze" / "factory" / state["factory_id"] / "raw"
        with spark_session() as spark:
            materialize_factory(spark, root, state["factory_id"])
            materialize_observations(spark, root, state["batch_id"], read_machines(source), opts["max_reject_rate"])
    elif name == "quality":
        dq = read_json(root / "silver" / "observations" / state["batch_id"] / "dq.json")
        if (dq["raw"] != dq["accepted"] + dq["quarantined"]
                or dq["accepted"] != dq["inserted"] + dq["already_present"]
                or dq["quarantined"] / max(1, dq["raw"]) > opts["max_reject_rate"]):
            raise ValueError(f"Observation quality gate failed: {dq}")
    elif name == "gold":
        gold.build(root, directory, state)
    elif name == "reconcile":
        totals = gold.reconcile(root, directory, state)
        gold.csv_rows(directory / "reconciliation_report.csv",
                      ["Metric", "SourceTotal", "AggregatedTotal", "Variance", "AbsoluteTolerance", "Status"], totals)
    elif name == "export":
        gold.export(root, directory, state)
    elif name == "publish":
        previous = current_snapshot(root)
        dest = root / "published" / state["run_id"]
        previous_id = previous.name if previous else None
        if previous_id == state["run_id"]:
            return
        if previous_id != state["parent_run_id"]:
            raise ValueError("Published parent changed while this run was staged. Start the run with a new run ID.")
        completed_at = utc_now()
        elapsed = (datetime.fromisoformat(completed_at) - datetime.fromisoformat(state["started_at"])).total_seconds()
        status = gold.monitoring(root, directory, state, completed_at, elapsed)
        if not dest.exists():
            with new_directory(dest) as stage:
                for file in ("gold.duckdb", "reconciliation.json"):
                    shutil.copyfile(directory / file, stage / file)
                shutil.copytree(directory / "bi_handoff", stage / "bi_handoff")
                (stage / "dbt").mkdir()
                for file in ("manifest.json", "catalog.json", "run_results.json", "index.html"):
                    shutil.copyfile(directory / "dbt-target" / file, stage / "dbt" / file)
                state["finished_at"] = completed_at
                state["monitoring"] = status
                published_state = {**state, "stages": {**state["stages"], "publish": {"status": "SUCCESS"}}}
                write_json(stage / "pipeline.json", published_state)
        # Publication is one pointer switch after a complete, immutable snapshot exists.
        write_json(root / "latest.json", {"run_id": state["run_id"]})


def run_stage(root, run_id, name, options):
    directory = root / "runs" / run_id
    path = directory / "state.json"
    with writer_lock(root):
        state = read_json(path) if path.exists() else {
            "run_id": run_id, "options": options, "started_at": utc_now(), "stages": {},
        }
        if state["options"] != options:
            raise ValueError("Run parameters differ from persisted state. Use a new run ID.")
        if state["stages"].get(name, {}).get("status") == "SUCCESS":
            return
        previous = STAGES[:STAGES.index(name)]
        if any(state["stages"].get(stage, {}).get("status") != "SUCCESS" for stage in previous):
            raise ValueError(f"Cannot run {name} before its prerequisites")
        start = time.perf_counter()
        state["stages"][name] = {"status": "RUNNING"}
        write_json(path, state)
        try:
            _stage(name, root, directory, state)
        except Exception as exc:
            state["stages"][name] = {"status": "FAILED", "error": str(exc)}
            write_json(path, state)
            LOGGER.error("run_id=%s stage=%s status=FAILED error=%s", run_id, name, exc)
            raise
        elapsed = round(time.perf_counter() - start, 3)
        state["stages"][name] = {"status": "SUCCESS", "seconds": elapsed}
        write_json(path, state)
        LOGGER.info("run_id=%s stage=%s status=SUCCESS seconds=%.3f", run_id, name, elapsed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "history", *STAGES])
    parser.add_argument("--root", type=Path, default=Path(os.environ.get("FP_ROOT", REPO / "build/lakehouse")))
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--event-date", type=date.fromisoformat, default=date(2024, 1, 1))
    parser.add_argument("--factory-dir", type=Path, default=DEFAULT_FACTORY)
    parser.add_argument("--weather-mode", choices=["fixture", "live"], default=os.environ.get("FP_WEATHER_MODE", "fixture"))
    parser.add_argument("--sensor-count", type=int, default=96)
    parser.add_argument("--events-csv", type=Path)
    parser.add_argument("--max-reject-rate", type=float, default=0.05)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    root = args.root.resolve()
    target = args.run_id or f"local-{args.event_date.isoformat()}"
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,100}", target):
        parser.error("Use a run ID with letters, numbers, underscores or hyphens.")
    if not 0 <= args.max_reject_rate <= 1 or args.sensor_count < 1:
        parser.error("Invalid max reject rate or sensor count.")
    protected = [REPO / name for name in (".git", "lakehouse", "bi_handoff", "docs", "data", "reports", "src", "tests")]
    if any(root.is_relative_to(path) or path.is_relative_to(root) for path in protected):
        parser.error("Choose a lakehouse state directory outside tracked source and baseline paths.")
    if args.command == "history":
        from lakehouse.silver import inspect_history

        inspect_history(root)
        return 0
    options = {
        "event_date": args.event_date.isoformat(), "factory_dir": str(args.factory_dir.resolve()),
        "weather_mode": args.weather_mode, "sensor_count": args.sensor_count,
        "events_csv": str(args.events_csv.resolve()) if args.events_csv else None,
        "max_reject_rate": args.max_reject_rate,
    }
    stages = STAGES if args.command == "run" else (args.command,)
    for stage in stages:
        run_stage(root, target, stage, options)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, requests.RequestException) as exc:
        logging.getLogger(__name__).error("error=%s", exc)
        raise SystemExit(1) from exc

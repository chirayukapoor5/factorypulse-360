"""Confirm Airflow backfill, snapshot recovery and V2 compatibility in integration runs."""

import argparse
import csv
from pathlib import Path

import duckdb

from lakehouse.storage import current_snapshot, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--expected-days", type=int, default=2)
    args = parser.parse_args()
    snapshot = current_snapshot(args.root)
    status = read_json(snapshot / "pipeline.json")
    with duckdb.connect(str(snapshot / "gold.duckdb"), read_only=True) as db:
        stats = db.execute("""
            select count(*), count(distinct event_id), count(distinct event_date)
            from fact_observations
        """).fetchone()
        assert stats == (144 * args.expected_days, 144 * args.expected_days, args.expected_days), stats
        if args.expected_days > 1:
            assert db.execute("select count(*) from dim_sensor_configuration where valid_to is not null").fetchone()[0] == 24
        assert db.execute("select sum(QualityOnlyGrains), sum(UnmatchedDefects) from mart_quality_coverage").fetchone() == (24, 109)
    assert set(status["stages"]) == {"ingest", "bronze_check", "silver", "quality", "gold", "reconcile", "export", "publish"}
    assert all(stage["status"] == "SUCCESS" for stage in status["stages"].values())
    assert len(status["applied_batches"]) == args.expected_days
    with (snapshot / "bi_handoff" / "pipeline_status.csv").open(newline="", encoding="utf-8") as file:
        monitor = next(csv.DictReader(file))
    assert monitor["DataQualityStatus"] == "PASS" and monitor["ReconciliationStatus"] == "BALANCED"
    print(f"Verified published runs, {stats[0]} distinct observations and {args.expected_days} event dates.")
    print(read_json(snapshot / "reconciliation.json"))


if __name__ == "__main__":
    main()

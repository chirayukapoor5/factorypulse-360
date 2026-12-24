"""Measure separate clean and incremental runs with increasing event volumes."""

import argparse
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

import duckdb

from lakehouse.storage import current_snapshot, read_json, write_json


def disk_usage(path):
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())


def measure(root, day, count, label):
    start = time.perf_counter()
    subprocess.run([sys.executable, "-m", "lakehouse", "run", "--root", str(root),
                    "--event-date", day, "--sensor-count", str(count), "--run-id", label], check=True)
    wall_seconds = time.perf_counter() - start
    snapshot = current_snapshot(root)
    state = read_json(snapshot / "pipeline.json")
    stages = state["stages"]
    with duckdb.connect(str(snapshot / "gold.duckdb"), read_only=True) as db:
        query_start = time.perf_counter()
        query = db.execute("""
            select event_date, avg(reading_value)
            from fact_observations where stream = 'sensor' group by event_date order by event_date
        """).fetchall()
        query_seconds = time.perf_counter() - query_start
    result = {
        "mode": label, "new_sensor_rows": count, "weather_rows": 48,
        "query_result_dates": len(query), "end_to_end_s": round(wall_seconds, 4),
        "ingestion_s": stages["ingest"]["seconds"], "silver_s": stages["silver"]["seconds"],
        "dbt_s": stages["gold"]["seconds"], "query_s": round(query_seconds, 6),
        "sensor_ingestion_rows_per_s": round(count / max(stages["ingest"]["seconds"], 0.001), 2),
        "silver_delta_bytes": disk_usage(root / "silver" / "delta"),
        "bronze_bytes": disk_usage(root / "bronze"),
        "duckdb_bytes": (snapshot / "gold.duckdb").stat().st_size,
        "child_peak_rss_kib_running_max": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    }
    print(json.dumps(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Empty benchmark directory")
    parser.add_argument("--rows", nargs="+", type=int, default=[100_000, 1_000_000])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    samples = []
    for count in args.rows:
        root = args.root / str(count)
        if root.exists():
            raise ValueError(f"Benchmark requires a fresh directory: {root}")
        samples.extend((measure(root, "2024-01-01", count, "full"),
                        measure(root, "2024-01-02", count // 100, "incremental")))
        write_json(args.output, samples)


if __name__ == "__main__":
    main()

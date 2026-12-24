"""Verify native scheduled, retry and backfill execution in an isolated Airflow instance."""

from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import time

from lakehouse.storage import current_snapshot, read_json, write_json


AIRFLOW = "/opt/airflow/bin/airflow"
DAG = "factorypulse_lakehouse"
GOLD_TASK = "build_gold"
TASK_COUNT = 8


def wait_for_run(metadata, process, run_type, logical_day):
    deadline = time.monotonic() + 360
    observed_retry = False
    run = None
    tasks = []
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Airflow standalone exited with code {process.returncode}")
        if metadata.is_file():
            with closing(sqlite3.connect(f"{metadata.as_uri()}?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                initialized = db.execute("select 1 from sqlite_master where name = 'task_instance'").fetchone()
                if initialized:
                    run = db.execute(
                        "select run_id, run_type, state, logical_date from dag_run "
                        "where dag_id = ? and run_type = ? and date(logical_date) = ?",
                        (DAG, run_type, logical_day.isoformat()),
                    ).fetchone()
                if run:
                    tasks = [dict(row) for row in db.execute(
                        "select task_id, state, try_number from task_instance "
                        "where dag_id = ? and run_id = ? order by task_id", (DAG, run["run_id"]),
                    )]
        observed_retry |= any(task["task_id"] == GOLD_TASK and task["state"] == "up_for_retry" for task in tasks)
        if run and run["state"] in {"success", "failed"}:
            if run["state"] != "success" or len(tasks) != TASK_COUNT or any(task["state"] != "success" for task in tasks):
                raise RuntimeError(f"Unexpected Airflow run outcome: {dict(run)} {tasks}")
            return {**dict(run), "tasks": tasks, "observed_gold_up_for_retry": observed_retry}
        time.sleep(2)
    raise TimeoutError(f"Timed out waiting for {run_type} on {logical_day}: {dict(run) if run else None}, {tasks}")


def assert_fixture_snapshot(root, evidence, day):
    published = read_json(current_snapshot(root) / "pipeline.json")
    assert published["options"]["event_date"] == day.isoformat(), published["options"]
    assert published["stages"]["publish"]["status"] == "SUCCESS", published["stages"]
    evidence["published_run_id"] = published["run_id"]
    evidence["fixture_event_date"] = day.isoformat()


def main():
    home = Path(os.environ["AIRFLOW_HOME"])
    root = Path(os.environ["FP_ROOT"])
    metadata = home / "airflow.db"
    log_path = home / "standalone.log"
    scheduled_day = datetime.now(timezone.utc).date() - timedelta(days=1)
    backfill_day = scheduled_day - timedelta(days=1)
    scheduled_fixture = date(2024, 1, 2)
    env = {
        **os.environ,
        "AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION": "false",
        "FP_WEATHER_LAG_DAYS": str((scheduled_day - scheduled_fixture).days),
    }
    with log_path.open("w") as log:
        process = subprocess.Popen([AIRFLOW, "standalone"], env=env, stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            scheduled = wait_for_run(metadata, process, "scheduled", scheduled_day)
            assert_fixture_snapshot(root, scheduled, scheduled_fixture)
            gold = next(task for task in scheduled["tasks"] if task["task_id"] == GOLD_TASK)
            if not scheduled["observed_gold_up_for_retry"] or gold["try_number"] != 2:
                raise RuntimeError(f"The scheduled Gold task did not automatically retry once: {scheduled}")
            interval = f"{backfill_day.isoformat()}T00:00:00+00:00"
            subprocess.run([AIRFLOW, "backfill", "create", "--dag-id", DAG, "--from-date", interval,
                            "--to-date", interval, "--max-active-runs", "1"], env=env, check=True, timeout=60)
            backfill = wait_for_run(metadata, process, "backfill", backfill_day)
            assert_fixture_snapshot(root, backfill, scheduled_fixture - timedelta(days=1))
            evidence = {"scheduled": scheduled, "backfill": backfill}
            write_json(root / "airflow-verification.json", evidence)
            print(json.dumps(evidence, indent=2), flush=True)
        except Exception:
            # Standalone logs can include generated local credentials. Show only scheduling diagnostics.
            for line in log_path.read_text(errors="replace").splitlines()[-120:]:
                if "password" not in line.casefold() and ("scheduler" in line or "ERROR" in line):
                    print(line, flush=True)
            raise
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=30)


if __name__ == "__main__":
    main()

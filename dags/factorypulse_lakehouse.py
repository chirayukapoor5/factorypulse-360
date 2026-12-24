"""Daily lakehouse DAG with interval-based replay and isolated task runtimes."""

from datetime import timedelta
import hashlib
import logging
import os
import subprocess

import pendulum
from airflow.sdk import dag, get_current_context, task
from airflow.timetables.interval import CronDataIntervalTimetable

LOGGER = logging.getLogger(__name__)


def execute(stage):
    context = get_current_context()
    dag_run = context["dag_run"]
    logical_date = context["logical_date"] or context["data_interval_start"]
    lag = int(os.environ.get("FP_WEATHER_LAG_DAYS", "0"))
    config = dag_run.conf or {}
    event_date = config.get("event_date") or (logical_date.date() - timedelta(days=lag)).isoformat()
    key = hashlib.sha256(dag_run.run_id.encode()).hexdigest()[:16]
    run_id = f"airflow-{event_date}-{key}"
    args = [os.environ.get("FP_PYTHON", "/usr/local/bin/python"), "-m", "lakehouse", stage,
            "--event-date", event_date, "--run-id", run_id]
    if "sensor_count" in config:
        args += ["--sensor-count", str(config["sensor_count"])]
    LOGGER.info("stage=%s run_id=%s event_date=%s", stage, run_id, event_date)
    subprocess.run(args, check=True)


@dag(
    dag_id="factorypulse_lakehouse",
    start_date=pendulum.datetime(2024, 1, 1, tz="UTC"),
    schedule=CronDataIntervalTimetable("@daily", timezone="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=1)},
    tags=["factorypulse", "lakehouse"],
)
def factorypulse():
    tasks = [
        task(task_id=task_id)(execute)(stage)
        for task_id, stage in (
            ("ingest_sources", "ingest"), ("validate_bronze", "bronze_check"),
            ("transform_silver", "silver"), ("check_data_quality", "quality"),
            ("build_gold", "gold"), ("reconcile_kpis", "reconcile"),
            ("export_power_bi", "export"), ("report_and_publish", "publish"),
        )
    ]
    for upstream, downstream in zip(tasks, tasks[1:]):
        upstream >> downstream


factorypulse_lakehouse = factorypulse()

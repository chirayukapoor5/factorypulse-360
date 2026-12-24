# Operations runbook

## Run the offline profile

```bash
docker compose build lakehouse
docker compose run --rm lakehouse python -m lakehouse run --run-id sample-jan1
docker compose run --rm lakehouse python -m lakehouse run --run-id sample-jan2 --event-date 2024-01-02
docker compose run --rm lakehouse python -m lakehouse history
```

The embedded fixture covers January 1–3, 2024. The volume survives container exits. For Linux with Java 17 and local Python environments, use the Dockerfile as the versioned setup reference. Keep the dbt environment separate from the V2 and Airflow requirements.

## Execute and schedule Airflow

```bash
docker compose -p factorypulse-v3-check run --rm lakehouse bash lakehouse/verify_airflow.sh
docker compose --profile orchestration up airflow
```

Run the verification script with a fresh Compose project name so its published snapshots start empty. The script starts Airflow standalone with isolated metadata, waits for a scheduler-created run, and injects one Gold failure. It checks that Airflow records `up_for_retry` and completes Gold on attempt two. It then uses `airflow backfill create` for the preceding UTC interval and checks that all eight tasks succeed. It validates replay and CLI recovery separately. The script writes `airflow-verification.json` to the lakehouse state and CI uploads it with the published evidence.

For regular local scheduling, use the `orchestration` profile and unpause `factorypulse_lakehouse` in the UI at `http://localhost:8080`. It schedules the most recent closed daily UTC interval and processes one active run at a time, with up to two retries per task. The scheduler defaults to live Open-Meteo data with a seven-day source-date lag for ERA5. Set `FP_AIRFLOW_WEATHER_MODE` and `FP_AIRFLOW_WEATHER_LAG_DAYS` to override those settings. The one-shot `lakehouse` service defaults to the offline fixture. The verification script derives a lag that maps its actual Airflow intervals to January 1–2, 2024, so it can test scheduling without a live weather dependency.

## Recover a failed run

1. Inspect `runs/<run-id>/state.json` and the task logs for the last successful stage and its error.
2. Clear the Airflow task or repeat the exact CLI run parameters and run ID. Completed stages are skipped. A new run ID is required for changed parameters or a stale publication parent.
3. Review the Delta log with `python -m lakehouse history`. A bridge failure can be replayed because the inserted rows retain their original batch ID and can be read from Delta even if the bridge was interrupted.
4. Use `latest.json` to locate the published snapshot. It moves only after dbt tests, V2 reconciliation, and export succeed.
5. For a known-good older reporting snapshot, point Power BI at that snapshot's export folder. Keep Delta history and immutable snapshots for the applicable recovery window.

## Backfill and observe

With Airflow running, create a scheduler-managed backfill for the desired logical dates. For example, with the default seven-day lag, these February 8–9 logical dates read February 1–2, 2024 source data:

```bash
docker compose --profile orchestration exec airflow /opt/airflow/bin/airflow backfill create \
  --dag-id factorypulse_lakehouse --from-date 2024-02-08T00:00:00+00:00 \
  --to-date 2024-02-09T00:00:00+00:00 --max-active-runs 1
```

The CLI accepts `--event-date`, custom source paths, and an explicit `--run-id` for one-off deliveries. Published snapshots contain dbt lineage artifacts and `pipeline_status.csv` with the pipeline publication timestamp, event freshness, row counts, duration and gate status. Power BI displays this timestamp as the last successful refresh of the pipeline snapshot. The V2 mode remains `python -m src.run_pipeline`.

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

The script initializes Airflow metadata and executes historical daily DAG runs through Airflow's test command. The DAG uses daily scheduling, serial runs, task dependencies and two retries. The local scheduler UI binds to localhost. For unattended live weather, set `FP_WEATHER_MODE=live` and `FP_WEATHER_LAG_DAYS=7` before starting the scheduler so ERA5 has time to arrive. Use a fresh project volume for a fresh demo.

## Recover a failed run

1. Inspect `runs/<run-id>/state.json` and the task logs for the last successful stage and its error.
2. Clear the Airflow task or repeat the exact CLI run parameters and run ID. Completed stages are skipped. A new run ID is required for changed parameters or a stale publication parent.
3. Review the Delta log with `python -m lakehouse history`. A bridge failure can be replayed because the inserted rows retain their original batch ID and can be read from Delta even if the bridge was interrupted.
4. Use `latest.json` to locate the published snapshot. It moves only after dbt tests, V2 reconciliation, and export succeed.
5. For a known-good older reporting snapshot, point Power BI at that snapshot's export folder. Keep Delta history and immutable snapshots for the applicable recovery window.

## Backfill and observe

Airflow `dags test factorypulse_lakehouse 2024-01-01T00:00:00+00:00` and a subsequent logical day replay the two fixture intervals through orchestration. The CLI accepts `--event-date`, custom source paths, and an explicit `--run-id` for one-off deliveries. Published snapshots contain dbt lineage artifacts and `pipeline_status.csv` with run timestamps, event freshness, row counts, duration and gate status. The V2 mode remains `python -m src.run_pipeline`.

#!/bin/bash
set -euo pipefail

af=/opt/airflow/bin/airflow
"$af" db migrate
"$af" dags list-import-errors --output json
"$af" dags test factorypulse_lakehouse 2024-01-01T00:00:00+00:00
"$af" dags test factorypulse_lakehouse 2024-01-02T00:00:00+00:00
# A different run ID on the same input exercises ingestion and Delta idempotency.
python -m lakehouse run --event-date 2024-01-02 --run-id replay-20240102
python -m lakehouse.check_run "$FP_ROOT"
# Introduce a failure after Silver and check the published pointer stays unchanged.
previous=$(cat "$FP_ROOT/latest.json")
if FP_FAIL_STAGE=gold python -m lakehouse run --event-date 2024-01-03 --run-id recovery-20240103; then
  echo "Expected the Gold stage to fail"
  exit 1
fi
test "$(cat "$FP_ROOT/latest.json")" = "$previous"
python -m lakehouse run --event-date 2024-01-03 --run-id recovery-20240103
python -m lakehouse.check_run "$FP_ROOT" --expected-days 3
python -m lakehouse history

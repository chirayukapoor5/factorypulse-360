#!/bin/bash
set -euo pipefail

if [[ -e "$FP_ROOT/latest.json" ]]; then
  echo 'Use a fresh Compose project name for Airflow verification.' >&2
  exit 1
fi
export FP_WEATHER_MODE=fixture
export AIRFLOW_HOME
AIRFLOW_HOME=$(mktemp -d /state/airflow-verification.XXXXXX)
export FP_PYTHON="$AIRFLOW_HOME/lakehouse-with-one-failure"
cat > "$FP_PYTHON" <<'EOF'
#!/bin/bash
set -euo pipefail
# The first Gold attempt exercises the normal CLI failure and retry path.
if [[ "$3" == gold && ! -e "$AIRFLOW_HOME/gold-failure-injected" ]]; then
  touch "$AIRFLOW_HOME/gold-failure-injected"
  export FP_FAIL_STAGE=gold
fi
exec /usr/local/bin/python "$@"
EOF
chmod +x "$FP_PYTHON"
python -m lakehouse.check_airflow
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

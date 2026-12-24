# V3 verification report

## Revisions and environments

- Replayed V2 revision `d1c42396c5f0755c0d9150158033e0d63d88f35e` on Windows with CPython 3.12.10. All 152 tests passed with 92% line coverage. The reference pipeline and canonical check also passed.
- Hosted V3 integration ran on `201594f7772aec2ead1f96d0f17a373a65ddc6fe`. The large benchmark ran on `bf5ccf05f84953d592d54f242ced5074e803dc8f`. The Compose runtime pins Spark 3.5.8, Delta 3.3.2, dbt Core 1.10.15, dbt DuckDB 1.10.1, DuckDB 1.4.3, PyArrow 22.0.0, Airflow 3.1.8 and Java 17.
- The default V3 Compose run on Docker Desktop Linux published in 150.658 seconds with the Power BI handoff and monitoring CSV.

## Checks and commands

```bash
python -m coverage run --source=src -m pytest -q
python -m src.run_pipeline
python -m src.publish_baseline build/factorypulse --check

docker compose build lakehouse
docker compose run --rm -e COVERAGE_FILE=/state/.coverage-v3 lakehouse python -m coverage run --source=lakehouse -m pytest lakehouse/tests -q -p no:cacheprovider
docker compose -p factorypulse-v3-check run --rm lakehouse bash lakehouse/verify_airflow.sh
```

Seven V3 pytest cases passed with 52% line coverage in the pytest process. The suite includes a short sensor CSV row that omits its required unit. Running the new regression against the previous Silver code accepted all 50 observations. With the fix, Silver accepts 49, quarantines the missing-unit row as `InvalidCategory`, and writes only the valid sensor row to Delta. The orchestration check runs Airflow and dbt separately. The verified dbt build ran 32 models and passed 63 data tests, including a non-null test for observation units.

The verification uses Airflow standalone and checks run type and task state in its metadata database. In the recorded Docker Desktop run, Airflow scheduled the December 23, 2026 UTC interval and processed the January 2, 2024 fixture. The first Gold attempt failed deliberately, Airflow recorded `up_for_retry`, and attempt two succeeded. The native backfill command scheduled the December 22, 2026 UTC interval and processed the January 1, 2024 fixture. Both runs finished all eight tasks. See the [recorded Airflow metadata](evidence/v3-airflow-scheduler.json). CI also uploads the metadata from each run as `airflow-verification.json`.

A separate CLI replay processes January 2 under a different run ID and checks for 288 distinct observations. An injected CLI Gold failure must leave the published pointer byte-for-byte unchanged. The successful recovery then verifies 432 distinct observations across three dates.

Delta time travel verifies 144 rows at version 0 and 432 at the end of replay. A separate Spark test accepts a late January 1 delivery, rejects invalid types and null identifiers, collapses repeated events, and confirms a failed quality threshold leaves the Delta version unchanged.

## V2 to Gold reconciliation

| Value | V2 SQLite | V3 Gold |
| --- | ---: | ---: |
| Produced machine units | 133,478 | 133,478 |
| Good machine units | 127,133 | 127,133 |
| Downtime minutes | 7,056.832989 | 7,056.832989 |
| Energy kWh | 92,885.218251 | 92,885.218251 |
| Availability | 99.42% | 99.42% |
| Performance | 19.51% | 19.51% |
| Unit yield | 95.25% | 95.25% |
| OEE | 18.48% | 18.48% |
| Rejection rate | 4.75% | 4.75% |
| Energy per good machine unit | 0.7306 kWh | 0.7306 kWh |
| Production target variance | -7,779 units | -7,779 units |

5,520 values agreed across 240 slices. The maximum absolute difference was 2.33 × 10⁻¹⁰ against an absolute float tolerance of 10⁻⁸. V3 adds a defect rate over matched production and quality records. The reference contains 24 quality-only grains carrying 109 defects, which the new rate excludes and reports separately. V3 also reports observed final-stage good units as a separate simulated measure.

## Native Power BI verification

Refreshed the V3 report in Power BI Desktop 2.161.851.0 using the published Docker handoff. The first full import revealed a legacy logical conversion on DimDate.IsWeekend. After fixing the V3 report conversion, the refresh loaded all 30 dates and eight weekend flags. Native DAX agreed with V3 Gold on 4,560 values across 240 slices. The largest observed absolute difference was 3.49 × 10⁻¹⁰. The monitoring page renders all 14 fields from the actual local run. The report was saved with a portable DataRootPath parameter. [V3 report](../bi_handoff/FactoryPulse-V3.pbix) · [Monitoring screenshot](../bi_handoff/screenshots/v3-pipeline-monitoring.jpg) · [Source CSV](evidence/v3-native-monitoring.csv)

## Scope of verification

Automated scheduler coverage uses the single-node Compose profile with the attributed weather fixture. The public weather endpoint was checked separately. Long-running operation with live weather, distributed workers, Power BI Service refresh, and cloud deployment remain outside the verified scope.

[PR #2](https://github.com/chirayukapoor5/factorypulse-360/pull/2) · [KPI parity JSON](evidence/v3-kpi-parity.json) · [Reconciliation CSV](evidence/v3-reconciliation.csv) · [Benchmarks](PERFORMANCE_BENCHMARKS.md)

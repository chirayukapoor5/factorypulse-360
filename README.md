# FactoryPulse 360

FactoryPulse 360 is an independent industrial data engineering and analytics case study. It simulates a discrete manufacturing operation so analysts can compare line performance, diagnose time and quality losses, and trace dashboard totals back to source records.

<!-- baseline:begin -->

| Verified 30-day baseline | Result |
| --- | ---: |
| Machine production / good units | 133,478 / 127,133 |
| OEE / availability / performance / unit yield | 18.48% / 99.42% / 19.51% / 95.25% |
| Downtime / energy | 7,056.83 min / 92,885.22 kWh |
| Target variance / rejected-unit rate | -7,779 / 4.75% |
| Fault events / affected source rows | 120 / 140 |
| Validation violations / unique quarantined rows | 140 / 140 |
| Record conservation | 10,100 raw = 9,960 accepted + 140 quarantined |
| Reconciliation | 4 independent checks balanced |

<!-- baseline:end -->

## V3 industrial lakehouse

The local V3 profile ingests immutable manufacturing CSVs, simulated time-series and attributed Helsinki weather. Spark and Delta process observation batches through quality gates and preserve history. dbt and DuckDB build dimensional marts and reconcile them with the V2 SQLite reference before publishing a Power BI snapshot.

```mermaid
flowchart LR
    A[Manufacturing, sensors, Helsinki weather] --> B[Bronze CSV and Parquet]
    B --> C[Spark validation and Delta Silver]
    C --> D[Version-pinned Parquet bridge]
    D --> E[dbt and DuckDB Gold]
    E --> F[V2 reconciliation and publication]
    F --> G[Power BI and run monitoring]
    H[Airflow] -. schedules and retries .-> B
    H -. runs quality gates .-> F
```

```bash
docker compose build lakehouse
docker compose run --rm lakehouse python -m lakehouse run
docker compose -p factorypulse-v3-check run --rm lakehouse bash lakehouse/verify_airflow.sh
```

The V2 SQLite quickstart and dashboard are supported below. V3 stores immutable batches and published snapshots in the Compose volume. The offline weather capture covers January 1–3, 2024. [Architecture](docs/LAKEHOUSE_ARCHITECTURE.md) · [Data contracts](docs/DATA_CONTRACTS.md) · [Operations and recovery](docs/OPERATIONS_RUNBOOK.md) · [V3 interview preparation](docs/INTERVIEW_PREPARATION_V3.md)

The V3 verification exercises a scheduler-created run, an automatic Airflow task retry, a scheduler-managed backfill, and a separate CLI replay and recovery. Gold matched 5,520 SQLite KPI values across 240 slices. The 5 million-row benchmark completed in 145.91 seconds. The V3 report preserves the manufacturing pages and adds pipeline monitoring. [Verification](docs/V3_VERIFICATION_REPORT.md) · [Benchmarks](docs/PERFORMANCE_BENCHMARKS.md) · [V3 Power BI report](bi_handoff/FactoryPulse-V3.pbix) · [V3 refresh guide](bi_handoff/v3_refresh.md)

![Power BI Desktop pipeline monitoring page showing the recorded Lakehouse replay](bi_handoff/screenshots/v3-pipeline-monitoring.jpg)

## V2 reference architecture

```mermaid
flowchart LR
    S[Seeded factory simulation] --> R[Raw and fault-injected CSVs]
    R --> V[Schema and business rule validation]
    R --> F[Fault-event manifest]
    F --> V
    V --> C[Curated facts and exception register]
    C --> W[(SQLite dimensional warehouse)]
    U[UCI AI4I benchmark CSV] --> W
    W --> A[SQL KPIs and reconciliation]
    A --> G{All checks balanced}
    G -->|Pass| B[Validated CSV handoff and baseline evidence]
    B --> P[Power BI Desktop]
    G -->|Fail| E[Nonzero exit and previous output retained]
```

Python and pandas generate and validate the snapshots. SQLite enforces relational integrity and calculates manufacturing rollups. pytest and GitHub Actions exercise the pipeline, reconcile outputs and compare the regenerated baseline against the checked-in evidence.

## Engineering decisions

- Validate source facts at their natural grain, identify quarantined physical rows, and score individual rule and field outcomes against the injection manifest. [Validation report](docs/validation_report.md)
- Aggregate facts independently at machine, date and shift before combining them. Roll up time and quantity inputs before dividing. Across sequential machine stages, the unit totals describe machine activity. [KPI definitions](bi_handoff/kpi_definitions.md)
- Load synthetic AI4I benchmark observations with source IDs and empty factory machine and date references. [Data lineage](bi_handoff/data_lineage.md)
- Stage the full refresh and publish only after reconciliation and SQLite-to-CSV validation succeed. [Engineering case study](docs/ENGINEERING_CASE_STUDY.md)

## Data model and dashboard

The warehouse has six dimensions, five fact tables and a disconnected data quality register. Date, shift and machine are shared where the fact supports that grain. Line filters reach facts through machine. [Fact grains and relationships](bi_handoff/model_relationships.md)

Open the existing [Power BI report](bi_handoff/FactoryPlus-360.pbix) in Power BI Desktop for executive KPIs, production line comparisons, daily OEE, downtime Pareto, quality and energy analysis, and exception drill-down with reconciliation status. [Refresh and filter instructions](bi_handoff/refresh_instructions.md)

![Power BI Desktop overview of the simulated 30-day baseline](bi_handoff/screenshots/v2-overview.jpg)

[Data quality and reconciliation page](bi_handoff/screenshots/v2-data-quality.jpg)

## Quickstart

Use Python 3.12 from the repository root. Create and activate a virtual environment, then run:

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m src.run_pipeline
python -m src.publish_baseline build/factorypulse --check
python -m coverage run --source=src -m pytest -q
python -m coverage report
```

The default run writes under `build/factorypulse`. Use `--output-dir` to choose another run root, or set `--reports-dir` and `--bi-dir` for separate destinations. The default run is seed 42, 30 days from 2024-01-01. The handoff includes typed exports, a column and row-count manifest, a data quality summary, a KPI reference and the reconciliation CSV.

## Verification and limitations

CI runs the suite and a fresh baseline in workflow-local storage. The reports and BI handoff are uploaded after verification succeeds. [Workflow](.github/workflows/ci.yml) · [Verification report](docs/VERIFICATION_REPORT.md)

The factory simulation has one-minute ideal cycles and produces roughly 95 units per observed machine-shift. Small downtime losses and high yield therefore coexist with low modeled speed. Missing observations affect the reported ratios and are visible in the KPI reference. V2 rebuilds its SQLite warehouse on every full refresh. V3 versions the simulated factory snapshots and incrementally processes separate simulated sensor and public Helsinki weather observations. [Engineering case study](docs/ENGINEERING_CASE_STUDY.md) · [Interview preparation](docs/INTERVIEW_PREPARATION.md) · [Role-specific résumé bullets](docs/RESUME_BULLETS.md)

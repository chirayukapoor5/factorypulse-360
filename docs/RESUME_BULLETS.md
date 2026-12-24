# Résumé bullets by role

## Data Engineer

- Built a reproducible Python and SQLite manufacturing ETL that accepted 9,960 of 10,100 source fact rows and accounted for 140 unique quarantines. [Validation report](validation_report.md)
- Staged full refreshes with transactional warehouse loading, enforced foreign keys and guarded prior outputs against failed loads or reconciliation. [Regression tests](../tests/test_v2_regressions.py)
- Loaded 50,000 long-form AI4I readings idempotently, retaining source observation IDs and separating benchmark records from factory dimensions. [BI export manifest](../bi_handoff/export_manifest.json)

## Analytics Engineer

- Modeled a SQLite manufacturing warehouse at machine, shift and product grain, with additive KPI inputs for date, line and factory rollups. [Warehouse model](../sql/schema.sql)
- Reconciled produced units, good units, downtime and energy with exact count checks and explicit numeric tolerances. [Reconciliation report](../reports/analytics/reconciliation_report.csv)
- Verified 4,560 KPI values between Power BI DAX and SQLite across 240 reporting slices. [Verification report](VERIFICATION_REPORT.md)

## Data Analyst

- Explained 18.48% OEE by comparing 19.51% performance with 99.42% availability and 95.25% unit yield in a simulated factory. [KPI reference](../bi_handoff/kpi_reference.csv)
- Ranked downtime reasons and identified planned maintenance and mechanical failure as 69.57% of observed downtime minutes. [Downtime Pareto](../reports/analytics/downtime_pareto.csv)
- Quantified a 7,779-unit shortfall against target and used line-level yield and energy intensity to compare operating outcomes. [KPI reference](../bi_handoff/kpi_reference.csv)

## Business Intelligence Developer

- Refreshed a native Power BI report with validated fact and dimension exports, replacing per-query local paths with one source directory parameter. [Refresh guide](../bi_handoff/refresh_instructions.md)
- Aligned DAX and SQLite time-weighted OEE, target variance and energy intensity across date, line, machine and shift contexts. [Verification query](../bi_handoff/dax/verify_model.dax)
- Added reconciliation visibility to the data quality page alongside rule counts and a source-row exception explorer. [Rendered Power BI audit page](../bi_handoff/screenshots/v2-data-quality.jpg)

## Software Test Engineer

- Exercised invalid keys, partial publication failure and repeated full refreshes with pytest, validating retention of the previous warehouse and BI artifacts after failures. [Regression tests](../tests/test_v2_regressions.py)
- Added regression checks for multi-field fault attribution, independent reconciliation failures and warehouse-to-CSV synchronization. [Regression tests](../tests/test_v2_regressions.py)
- Built a GitHub Actions gate that rebuilds the baseline, checks for artifact drift and uploads evidence after successful validation. [CI workflow](../.github/workflows/ci.yml)


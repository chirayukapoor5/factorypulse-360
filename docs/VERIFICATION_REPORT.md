# Verification report

## Revisions and environment

| Item | Observed value |
| --- | --- |
| Original baseline revision | `fc6b5da1abf6254dee57bca4068c1f3ce1378f7c` |
| V2 implementation and baseline revision tested | `1b5d4f9b4ad0ec8dc7bcff7e4d5fbd9c6b8a5bb3` |
| Local runtime | Windows x64, CPython 3.12.10, SQLite 3.49.1 |
| Main Python tools | pandas 3.1.2, NumPy 2.5.5, pytest 9.2.0, coverage.py 7.18.0, openpyxl 3.1.5 |
| Native BI | Power BI Desktop 2.161.851.0, Microsoft ADOMD.NET 19.120.4 |
| Hosted verification | GitHub Actions Ubuntu, Python 3.12, same pinned project dependencies |

See the complete [dependency pins](../requirements.txt). The pull request links the final check for each branch revision. [Pull request #1](https://github.com/chirayukapoor5/factorypulse-360/pull/1)

## Commands and results

```bash
# Original revision, run before implementation
python -m src.run_pipeline --output-dir ../original-baseline
python -m pytest -q

# V2 implementation revision, from the repository root
python -m pip check
python -m src.run_pipeline --output-dir ../v2-verified
python -m src.publish_baseline ../v2-verified --check
python -m coverage run --source=src -m pytest -q
python -m coverage report
```

| Check | Result |
| --- | --- |
| Original 30-day run | Exit 0, 153 rule violations and balanced reconciliation. |
| Original test suite | 124 passed in 44.25 seconds. |
| V2 local test suite | 152 passed in 123.87 seconds on the recorded V2 revision. |
| V2 local line coverage | 92% across `src`. 944 of 1,031 statements covered. |
| V2 30-day pipeline | Exit 0. Local wall time 5.10 seconds including CLI startup and CSV publication, with the original benchmark CSV already present. |
| V2 canonical drift check | Passed after comparing the clean run with checked-in evidence. |
| V2 hosted test suite and baseline | 152 passed in 28.25 seconds, 92% line coverage, verified baseline and uploaded evidence. [GitHub Actions run](https://github.com/chirayukapoor5/factorypulse-360/actions/runs/51566838517) |

## Record counts and label agreement

Seed 42, 30 days beginning 2024-01-01. The cleaning stage reads facts after injection. SQLite and the handoff add the external benchmark after validation.

| Table | Raw fact rows | Accepted simulated rows | BI rows |
| --- | ---: | ---: | ---: |
| FactProduction | 1,441 | 1,416 | 1,416 |
| FactDowntime | 1,444 | 1,416 | 1,416 |
| FactQuality | 1,444 | 1,430 | 1,430 |
| FactEnergy | 1,441 | 1,423 | 1,423 |
| FactSensor | 4,330 | 4,275 | 54,275 |
| FactDQExceptions | | | 140 |

10,100 raw facts = 9,960 accepted + 140 unique quarantines. 120 injection events affected 140 physical records and yielded 140 expected record/rule/field labels. The validator matched all 140 labels with zero additional detections and zero misses in this run. Precision, recall and F1 were each 100% against this manifest. The test suite also checks undefined denominators and cases with both missed and unlabelled detections. [Validation details](validation_report.md)

Dimension row counts were Date 30, Line 3, Machine 24, Product 5, Reason 8 and Shift 2. The benchmark delivered 50,000 sensor observations from 10,000 UCI source rows and left benchmark machine and date keys blank. [BI export manifest](../bi_handoff/export_manifest.json) · [UCI source](https://doi.org/10.24432/C5HS5C)

## Reconciliation and analytical results

| Metric | Source total | Aggregate total | Absolute difference |
| --- | ---: | ---: | ---: |
| Produced machine units | 133,478 | 133,478 | 0 |
| Good machine units | 127,133 | 127,133 | 0 |
| Downtime minutes | 7,056.832989152841 | 7,056.832989152841 | 0 |
| Energy kWh | 92,885.21825140707 | 92,885.21825140706 | 1.4552 × 10⁻¹¹ |

All four checks passed. Unit counts use exact equality. Downtime minutes and energy use an absolute tolerance of 10⁻⁸ in their respective units. [Reconciliation CSV](../reports/analytics/reconciliation_report.csv)

- Availability was 99.42%, performance was 19.51%, unit yield was 95.25%, and OEE was 18.48%.
- The rejection rate was 4.75%. Energy intensity was 0.7306 kWh per good machine unit.
- Production was 7,779 units below target, a variance of −5.51%. Planned maintenance and mechanical failure accounted for 69.57% of observed downtime minutes. [KPI reference](../bi_handoff/kpi_reference.csv) · [Pareto data](../reports/analytics/downtime_pareto.csv)

## Native Power BI verification

Refreshed the existing PBIX in Desktop from V2 CSVs, saved it with a portable source-directory parameter and reopened it. Confirmed the 30-day overview rendered and the refreshed audit page showed 140 violations, 140 affected source IDs and all four checks balanced. Executed [the verification DAX query](../bi_handoff/dax/verify_model.dax) and compared factory, line, machine, shift, date and date/line/shift slices with SQLite. All 4,560 KPI values across 240 slices agreed within 10⁻⁸ absolute units. The largest observed difference was approximately 5.82 × 10⁻¹¹. Compared native all-downtime Pareto reason totals and percentages with the SQL baseline. [Overview capture](../bi_handoff/screenshots/v2-overview.jpg) · [Audit capture](../bi_handoff/screenshots/v2-data-quality.jpg)

## Failed checks addressed and remaining limitations

The original suite passed despite the incorrect detection-efficiency calculation and the non-failing reconciliation CLI. Fault-injection regressions now test duplicates, multi-field outcomes, missing data and field-level agreement. Failure-path tests exercise independent reconciliation errors, a sub-centiminute discrepancy, a warehouse constraint failure and partial publication rollback. Protected-path tests verify that temporary runs and pytest leave canonical data and documentation alone.

The native dashboard stores a cached baseline. Set `DataRootPath` before refreshing a new snapshot on another machine. The benchmark and manufacturing inputs are synthetic. KPI coverage shows missing observations, and machine-stage volumes cannot establish finished factory throughput. Validation writes stable source ordinals tied to a given raw snapshot. This is a full refresh with rollback on handled failures. A forced process stop during publication may require removing abandoned lock files and rerunning from the same configuration. Power BI Service deployment and automatic incremental refresh were outside the verified scope.

# Engineering case study

## The business problem

A manufacturing analyst needs to explain a line’s output gap without trusting one dashboard number in isolation. A duplicate meter record can inflate energy, a rejected production record can remove volume, and averaging already calculated OEE percentages can misstate the factory rollup. FactoryPulse 360 models these problems with reproducible data and shows how to verify the path from source rows to dashboard values.

## Starting point and confirmed defects

The original 30-day pipeline generated 153 violation rows and reported balanced totals. The checked-in validation report described a smaller run with 9 injection events and 13 detected rows. Validation selected a documentation path based on the output directory and could write the repository report during a run inside the checkout. The report divided rule violations by injection events, so one duplicated ID could count twice and produce 200%. Its cross-table comparison also used faulty production totals. For example, duplicated production inflated rejected units for comparison with unrelated valid quality data.

The reporting CLI printed an unbalanced status without failing. It measured rounded aggregates against rounded source totals and emitted a second Pareto file with a misspelled name. CI uploaded an existing BI folder without regenerating it from the tested database. The legacy handoff omitted the loaded AI4I benchmark and hardcoded machine-specific input locations.

The original report generator looked up one-minute product cycles, while the standalone SQL used 4.5 minutes in two OEE queries. The previous DAX also used a fixed 480-minute shift. These definitions agreed only under selected simulation assumptions.

## Decisions and alternatives

| Decision | Consequence |
| --- | --- |
| Keep seeded CSV simulation and SQLite | Anyone can run the same full refresh without infrastructure. SQLite supplies transactions, foreign keys and analytical SQL views. |
| Quarantine every repeated primary key | Choosing one copy would require an upstream ordering or trust signal. Separate source-row identifiers preserve diagnostics for both copies. |
| Match rule labels at record and field level | Duplicate events can label two rows, and separate field violations can coexist on one row. The documentation reports raw, accepted, quarantined and violation counts independently. |
| Stage the complete refresh before publication | A failed load, reconciliation or export leaves the preceding successful output available. Destination locks and rollback protect concurrent publication attempts and ordinary replacement failures. |
| Aggregate each fact before cross-fact joins | Grain-aware SQL avoids fan-out. A machine-shift scaffold makes the schedule explicit even when fact rows are missing. |
| Keep SQLite and Power BI as authoritative paths | The existing dashboard refreshed successfully against V2 and native DAX matched the SQL reference. A second dashboard would duplicate the analytical interface. |
| Defer incremental loads and dbt with DuckDB | The sources are complete deterministic snapshots with no change events, update watermark or arrival-order contract. Adding a second SQL engine would duplicate transformations and expand the testing surface without answering a current need. |

## Verified result

The reference run covers 30 dates, two shifts and 24 machines. It accepted 9,960 of 10,100 source facts and quarantined 140 distinct rows. All 140 labeled rule outcomes matched for the default seed. Four independent measures reconciled, including 7,056.83 downtime minutes and 92,885.22 kWh. Power BI’s verified model matched 19 SQL measures across 240 slices. [Validation report](validation_report.md) · [Reconciliation evidence](../reports/analytics/reconciliation_report.csv) · [KPI reference](../bi_handoff/kpi_reference.csv)

Modeled factory availability was 99.42% and unit yield was 95.25%. Performance was 19.51% and OEE was 18.48%. The simulator plans 480 minutes per shift, assigns one ideal minute per unit and typically generates roughly 95 units per observed machine-shift. The modeling choices explain the gap between scheduled time and ideal work. [KPI definitions](../bi_handoff/kpi_definitions.md)

## Limitations and future work

Counts across stages represent machine activity. A factory throughput model needs serial events, routing and WIP boundaries. Missing measurements are visible through observation counts. Ratios based on accepted totals describe the available sample. Real deployments would require shift calendars by machine, trustworthy time intervals for overlapping stoppages, versioned product-rate standards, and a documented ingestion watermark before considering incremental loading. The separate AI4I benchmark contains synthetic observations with no factory relationship. [Data lineage](../bi_handoff/data_lineage.md)


# Manufacturing KPI definitions

All calculations describe simulated equipment. The SQL reference uses percentage points. DAX measures use ratios formatted as percentages.

| Metric | Definition |
| --- | --- |
| Planned production minutes | Sum scheduled machine-shift minutes from DimShift, less planned maintenance minutes. |
| Operating minutes | Planned production minutes less unplanned downtime minutes. |
| Availability | Operating minutes divided by planned production minutes. |
| Performance | Sum of produced units × product ideal cycle minutes, divided by operating minutes. |
| Unit yield | Good units divided by produced units. |
| OEE | Sum of good units × product ideal cycle minutes, divided by planned production minutes. When product cycles differ, its quality component is ideal good minutes divided by ideal produced minutes. |
| Rejection rate | Rejected units divided by produced units. This is a scrap proxy because the simulator’s rejected units can include rework and minor defects. |
| Downtime Pareto | Sum event minutes by reason and divide by the selected total. Sort by descending duration, then ascending reason code for ties. |
| Energy intensity | Sum accepted energy in kWh divided by accepted good machine units, with observation counts for both facts. |
| Target variance | Produced units minus target units. Divide by targets for the percentage. |

A zero or absent denominator yields SQL NULL or DAX blank in the handoff KPIs. Rollups aggregate additive inputs and divide once. The rolling seven-day OEE divides summed ideal good minutes by summed planned minutes across the window. A performance ratio above one can expose mismatched cycle standards or source counts and remains visible.

The scheduled machine population is explicit, even when a measurement was quarantined. Missing production contributes no units to the observed numerator. Missing downtime contributes no observed loss. Missing energy contributes no observed kWh. Use the observation coverage columns in the [KPI reference](kpi_reference.csv) alongside partial-fact ratios. No true throughput is inferred from stage-level totals because serial-unit flow and WIP are absent.

The baseline yields roughly 18.48% OEE because the simulation schedules 480 minutes per shift, defines one minute of ideal time per unit, and typically generates roughly 95 actual units per machine-shift. Availability and yield are comparatively high. The previous standalone SQL hardcoded 4.5 minutes in two queries, which inflated performance relative to the simulation model.

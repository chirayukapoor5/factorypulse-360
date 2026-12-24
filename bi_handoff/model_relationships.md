# Model grain and relationships

The generated `export_manifest.json` lists each CSV’s ordered SQLite columns, declared types and row count. The exporter checks referential integrity, type compatibility and the round-trip content of each file.

| Fact | Grain | Aggregation |
| --- | --- | --- |
| FactProduction | Date, shift, machine and product | Sum target, produced, good and rejected machine units. Multiply each row by the product’s ideal cycle time before summing ideal minutes. |
| FactDowntime | Date, shift, machine, reason and planned flag | Sum minutes by reason and planned flag. Validate combined time per machine-shift against the schedule. |
| FactQuality | Date, shift, machine, product and defect reason | Sum defect count where breakdowns are present. Compare complete accepted breakdowns to production rejected units at the shared grain. |
| FactEnergy | Date, shift and machine | Sum kWh. Compute intensity from selected totals and inspect missing meter observations. |
| FactSensor | One synthetic observation per SensorKey, or one benchmark value per UDI and sensor name | Count readings by provenance and sensor. Aggregate values only within comparable sensor units. The simulated sensor table has no shift key. |
| FactDQExceptions | One rule and field violation per physical source record | Count rows for violations and distinct RecordIdentifier for quarantine totals. Keep the table disconnected. |

## Cardinality and propagation

Use active, single-direction, one-to-many relationships from unique dimensions to referencing facts.

- Date and machine filter production, downtime, quality, energy and simulated sensors. Line filters those facts via DimMachine.
- Shift filters production, downtime, quality and energy. Product filters production and quality. Reason filters downtime and, in models that use a defect-reason relationship, quality through DefectReasonKey.
- Benchmark sensors have blank machine and date keys. Keep the benchmark separate in reporting using the provenance flag. These blanks are excluded from the scheduled-machine and date counts.
- Data quality exceptions and reconciliation report rows have their own audit scope. Their figures describe the pipeline run.

Use date, line, machine and shift for cross-fact KPI comparisons. Product and reason slicers have different grain across the facts, so the DAX OEE and energy intensity measures return blank for those contexts. Keep fact tables independent. Where all dates, shifts and machines are scheduled, the SQLite scaffold contains one row for each combination.

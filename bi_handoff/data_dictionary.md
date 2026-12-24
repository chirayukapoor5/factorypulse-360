# Export data dictionary

The machine-readable [export manifest](export_manifest.json) is generated from SQLite and provides every ordered field, declared SQL type and row count. [Power Query transformations](power_query/transformations.m) declare import types. [Model relationships](model_relationships.md) describes key routing and grain.

| Field or group | Meaning |
| --- | --- |
| Keys ending in Key | Integer warehouse surrogate identifiers. DateKey uses YYYYMMDD. |
| StageSequence and IsEndOfLine | Position within a cell and simulated final-stage flag. Counts across all stages measure machine activity. |
| ScheduledMinutes | Scheduled production minutes per machine on a shift before planned-maintenance deductions. |
| IdealCycleTimeMinutes / IdealCycleTimeSeconds | Product ideal processing time per unit, expressed in two validated units. |
| TargetUnits, ProducedUnits, GoodUnits, RejectedUnits | Machine unit counts. Produced equals good plus rejected. |
| Planned | 1 for scheduled maintenance and 0 for other losses, including changeover and setup in this simulation. |
| EnergyKWh | Metered energy in kWh for one machine-shift. |
| SensorName / SensorValue | Measurement type and value. Compare within type and provenance. |
| is_external, UDI, external_machine_id | Benchmark provenance flag, source observation identifier and derived observation label. |
| RecordIdentifier / RuleField | Source table and one-based physical row ordinal, and optional field under validation. |
| RawPayload | JSON serialization of the faulty input row, including its original business key value when present. |
| ExecutionTimestamp | Deterministic simulation batch date in the legacy-named audit field. |
| Variance / AbsoluteTolerance | Full-precision absolute difference and threshold for the reconciliation metric in its original unit. |

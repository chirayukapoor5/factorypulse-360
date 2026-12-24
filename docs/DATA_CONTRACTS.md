# Data contracts

## Sources and license

| Source | Provenance and storage |
| --- | --- |
| Factory CSVs | Independent simulation committed under `data/raw/faulty`, including a manifest of deliberately injected faults. The warehouse date begins at the simulation date. |
| Simulated sensor events | Deterministic temperature measurements for the simulated machine IDs, with a calibration-revision change on 2024-01-02. A sensor CSV can deliver an older event in a later batch. |
| Helsinki weather | Open-Meteo Historical Weather API, ERA5 model at the grid near Helsinki. The three-day offline fixture preserves the API response for 2024-01-01 through 2024-01-03. Temperature is in °C and wind speed in km/h. The free endpoint is used for this non-commercial project and the data is attributed under CC BY 4.0. [Open-Meteo API and license](https://open-meteo.com/) |
| AI4I benchmark | The original synthetic UCI file and provenance contract remain available through the V2-compatible factory package. UDI and sensor identify observations, and machine and date links remain blank. [Dataset attribution](https://doi.org/10.24432/C5HS5C) |

The weather endpoint takes one date window per request. There are no pagination tokens. The live client bounds connection and read time and retries timeouts, transient network errors, rate limits and server errors. Weather keeps its external source ID and a null machine ID.

## Ingestion, grain and quality

- Factory source IDs contain the table and one-based physical ordinal. They are stable for a specific file snapshot and preserve rows with null or duplicated business keys. The V2 manifest records events and expected rule/field matches separately from physical quarantines.
- The raw observation key is source batch and ordinal. The business event ID hashes the source, machine when applicable, sensor and normalized UTC timestamp. Spark types readings as doubles and rejects null IDs, non-finite numerics, invalid categories and unknown machines.
- Sensor CSV version 1 requires the event_time, machine_id, sensor_name, reading and unit columns. Version 2 adds an optional firmware_revision. Missing revisions default to cal-v1. Other columns or missing required headers fail before Bronze publication. A sensor row with a missing or invalid unit is quarantined in Silver. Gold also enforces a non-null unit on published observations.
- Duplicate deliveries with the same event ID preserve the first accepted event. Within a batch the earliest physical ordinal wins. Exact replays use the same immutable batch. A date before the requested delivery date is late and updates the older Delta partition. Future dates fail validation.
- Factory and observation audits independently enforce raw equals accepted plus quarantined. A separate count tracks rule violations because one row can fail multiple rules. Observation accepted equals inserted plus already present. The quality gate runs before a failing observation batch can affect Delta.
- Machine productivity and OEE follow the [V2 KPI definitions](../bi_handoff/kpi_definitions.md). V3 also publishes a defect rate over matched quality and production grain, plus unmatched counts. Throughput fields distinguish observed final-stage good units from total machine-stage activity.
- Sensor configuration is keyed by simulated machine and effective timestamp. The calibrated sensor mart resolves the single applicable interval. A later calibration revision changes the applied offset while historical readings keep their prior context.

# Data lineage and provenance

| Source | Transformation | Destination |
| --- | --- | --- |
| Seed and simulation dates | Generate six dimensions and five simulated fact CSVs | `data/raw` |
| Clean simulated facts | Mutate deterministic rows and write event labels by record, rule and field | `data/raw/faulty` |
| Faulty facts and reference dimensions | Validate keys, required fields, types and domains. Verify that accepted and quarantined rows partition each source table | `data/curated` |
| Curated facts and dimensions | Construct a checked SQLite snapshot and load within a transaction | `data/factorypulse.db` |
| UCI AI4I CSV | Unpivot five numeric sensor columns per UDI and replace the prior benchmark snapshot | External-provenance rows in `FactSensor` |
| Verified SQLite snapshot | Calculate KPIs and audit totals. Round-trip typed CSVs against SQL rows | `reports/analytics` and `bi_handoff` |

## Manufacturing scenario

The topology, schedule, product mix, readings and production quantities are generated locally. The simulator emphasizes three scenarios for testing analysis. Line 2 cell 1 has more downtime on shift 2, Family E has a higher baseline rejection rate, and Line 3 cell 2 has higher simulated energy use per good unit. The model describes a portfolio simulation with no industrial affiliation.

## External benchmark

Stephan Matzka’s **AI4I 2020 Predictive Maintenance Dataset** is a separate synthetic predictive-maintenance benchmark distributed by the UCI Machine Learning Repository under **CC BY 4.0**. The unchanged repository CSV contains 10,000 rows. The loader maps air temperature in K, process temperature in K, rotational speed in rpm, torque in Nm and tool wear in minutes to 50,000 sensor observations. [UCI dataset and license](https://doi.org/10.24432/C5HS5C)

`UDI` preserves the source key. The derived label `AI4I-{Type}-{UDI:05d}` is a stable identifier for a source observation. The input file retains Product ID, Type and failure labels for joins or benchmark work. Facility keys and dates are null on benchmark rows. Filtering simulated sensor readings uses `is_external = 0`. Manufacturing KPIs read the production, downtime, quality and energy facts. The previous loader distributed benchmark rows across fabricated factory machine and date assignments.

## Regenerating the canonical snapshot

Run the default full refresh, then run `python -m src.publish_baseline build/factorypulse --write` to intentionally update the checked-in artifacts. Use `--check` to verify the generated evidence without editing the repository. The command accepts only the documented seed, date range and balanced status.

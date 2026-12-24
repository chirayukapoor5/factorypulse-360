# FactoryPulse 360 interview preparation

### 1. What business decision does this project support?

A production analyst can compare lines and shifts, investigate the OEE gap, and decide whether to examine speed, machine stops, rejection or energy. A separate data quality page shows whether quarantined inputs should change confidence in the results. The scenario models an independent simulated operation.

### 2. Why generate deterministic data?

A seeded generator and fixed start date make failures reproducible. The tests compare repeated runs and distinguish seed-dependent data changes from clock time. Canonical verification adds an independent run in CI and ties published numbers to machine-readable artifacts.

### 3. What is the distinction between an injection and a violation?

An injection is an operation recorded in the fault manifest, such as copying a row. A violation is one record, rule and field emitted by validation. One copy operation makes both primary keys ambiguous, so it labels two records.

### 4. How do you identify a row whose primary key is missing?

The audit uses the source table and its one-based row ordinal in the faulty input. The original source payload remains attached to every violation. That identifier is stable on rerun for identical inputs and does not rely on the faulty business key.

### 5. How do you calculate precision, recall and F1?

Join the expected and detected sets by physical row, rule and field. Precision is matched divided by detected, recall is matched divided by expected, and F1 is twice matched divided by the combined expected and detected count. Missing denominators produce N/A. These scores assess agreement with injection labels, so a valid collateral finding can be unlabelled.

### 6. What prevents a source row from disappearing silently?

Validation compares the physical ID sets. Accepted and quarantined sets must be disjoint, and their union must cover all raw fact rows. Counting distinct quarantined IDs ensures two rule failures on one record do not double count it in conservation.

### 7. How do you handle two rows at the same business grain?

After structural and domain checks, the validator checks the natural key of each applicable fact. Multiple structurally valid candidates at one grain are quarantined. Surrogate-key collisions are checked earlier, and each conflicting physical row retains its own evidence.

### 8. Why validate both in Python and SQLite?

Python can explain malformed source rows and quarantine them while preserving diagnostics. The warehouse enforces foreign keys and essential domain constraints so a flawed load cannot silently persist. SQLite foreign-key enforcement is enabled per connection where writes occur.

### 9. What makes the warehouse refresh transactional?

The loader builds a replacement database in a sibling temporary directory. It inserts all tables with a single transaction and checks references, then replaces the target after commit. The main pipeline stages reports and BI outputs separately and publishes them after verification, with rollback for ordinary file replacement failures.

### 10. How does reconciliation detect an error?

It compares independent raw warehouse sums with the grouped analytical report totals. Unit counts must match exactly. Downtime and energy allow an absolute tolerance of 0.00000001 in their own units to accommodate floating point summation order. A nonzero exit blocks CI and the staged publication.

### 11. How would a naive join inflate production?

Joining one production row to several downtime or defect reason rows repeats the same unit counts for each match. Each fact is aggregated independently at machine, date and shift before combining measures. Product time is calculated on production rows before aggregation.

### 12. Why use a schedule scaffold?

A quarantined production row can remove the only observation for a shift. A production-driven schedule would also remove its planned time and inflate performance. The date/shift/machine scaffold preserves the modeled schedule and lets the report expose observation counts.

### 13. How do you calculate OEE with different product cycles?

Multiply good units by each product’s ideal cycle time, sum those ideal good minutes, then divide by planned production minutes. If decomposing OEE as availability × performance × quality, use ideal-time-weighted quality for the product mix. Unit yield remains a separate count-based measure.

### 14. Why is V2 OEE still about 18.48%?

The model produces roughly 95 units per machine-shift at a one-minute ideal cycle and schedules 480 minutes per shift. The main constraint in the synthetic inputs is low ideal work per operating minute. The correction aligned the different calculation paths and kept the simulator’s inputs intact.

### 15. What is the difference between rejection rate and scrap?

All rejected units contribute to the rejection rate. The defect reasons include scrap, rework and minor defects. A real scrap measure needs an explicit disposition or write-off count. The portfolio treats the rejected-unit rate as a documented proxy.

### 16. How do you handle a missing meter reading or zero production?

The meter rule quarantines missing values. The KPI reference shows production and energy coverage so a reader can interpret the accepted-total intensity. A zero denominator results in SQL NULL or DAX blank in the reported ratios.

### 17. How do you interpret the Pareto?

Group minutes by reason, sort descending and use reason code to break ties. Divide both reason and accumulated minutes by the total of the selected scope. The native downtime page’s unplanned Pareto uses that subset, while the SQL baseline Pareto includes planned maintenance.

### 18. How is AI4I isolated from simulated production?

UDI identifies the source observation, and the loader creates one observation per selected feature with an external provenance flag. AI4I date and machine keys remain blank. Manufacturing metrics use separate fact tables and are unchanged by reloading the benchmark.

### 19. How did you test Power BI filter propagation?

The semantic model uses dimension-to-fact relationships in a single direction. The native verification query compares the refreshed model’s results at factory, line, machine, shift, date and date/line/shift scopes against SQLite. The Python suite independently tests combined machine filters, unequal shift durations and mixed cycle times.

### 20. When would you introduce incremental loading or dbt?

A measured full-refresh bottleneck and upstream support for late arrivals, deletions and corrections would justify incremental loading. dbt is useful when transformation lineage, modular reuse or support for multiple consumers has measurable value. The current snapshot is small, so SQLite and CI give one reproducible reference path.

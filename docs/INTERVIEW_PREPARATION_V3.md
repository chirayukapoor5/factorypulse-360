# V3 interview preparation

### 1. What decision does the platform support?
An analyst can compare equipment loss and quality by shift while tracing each published snapshot to reviewed raw data and independent KPI checks.

### 2. Why keep V2?
SQLite provides a stable behavioral reference. Gold is computed independently in DuckDB and compared with that reference before publication.

### 3. What differs between Bronze and Silver?
Bronze preserves recoverable bytes and arrival metadata. Silver enforces types and rules and keeps valid observations and quarantine evidence.

### 4. What makes Bronze immutable?
A complete directory is staged, then renamed to a content-addressed location. A duplicate delivery resolves to the same committed batch.

### 5. How do you identify a row with a broken primary key?
The factory ID includes table and physical ordinal. Its identity survives a null or duplicated business key within the source snapshot.

### 6. What is the distinction between event time and ingestion time?
Event time determines the actual observation date. Ingestion time describes delivery to the platform and supports traceability across historical replays.

### 7. What makes an observation late?
Its UTC event date precedes the requested delivery date. It is processed into its own event-date partition.

### 8. Why include the data source in the event key?
Different sources can report the same sensor label at the same instant. Including the source prevents conflating independent instruments.

### 9. What happens when one file arrives twice?
The source content resolves to the same ID. When overlapping deliveries use different IDs, the Delta event key still prevents duplicate business rows.

### 10. Why keep original payloads alongside Parquet?
The original payload is evidence for replay and schema debugging. Parquet provides column selection, compression and an explicit landing layout.

### 11. How does schema evolution work?
The supported optional firmware field can arrive while older files remain valid. Unsupported columns or missing required columns fail at the input boundary.

### 12. How do you handle the weather API going down?
Connection and read timeouts are bounded. Transient errors are retried, and the offline fixture supplies historical observations for automated tests.

### 13. Why use daily partitions?
Daily event partitions align with normal delivery and time queries. The merge predicate includes dates actually touched, including late arrivals.

### 14. Where does Spark shuffle?
Ranking duplicates repartitions by event ID. The Delta merge also joins candidates against the relevant target partitions. The local profile limits shuffle partitions.

### 15. How do quality failures affect Delta?
The observation threshold is evaluated before inserting a rejected batch. Diagnostic quarantine remains available for investigation.

### 16. How do you distinguish quality violations from quarantines?
A record can have several rule codes. Conservation uses one quarantined record per physical row, while detection metrics count exact rule outcomes.

### 17. How do you recover after an interrupted Silver bridge?
Rows retain their original batch ID in Delta. Replaying a merge inserts no new keys, and the bridge can be rebuilt from the already committed batch rows.

### 18. How does dbt read Delta safely?
Spark interprets the versioned log and exports only visible committed rows owned by a batch. dbt reads those Parquet files as an explicit interoperability contract.

### 19. What is incremental in Gold?
The observations fact consumes unseen bridge batches. Small factory and reporting marts are rebuilt, which keeps their current snapshot semantics simple.

### 20. What is a Type 2 dimension here?
Sensor calibration revisions become effective intervals per machine. Calibrated observations join the correct interval by event timestamp.

### 21. How do you make a historical dimension key stable?
The key derives from machine and effective start, while the natural machine identifier remains available for the time-aware join.

### 22. How does a late record affect history?
The valid-time dimension is rebuilt from the complete accepted event timeline. A late revision can adjust the boundary and available calibrated facts.

### 23. What does dbt validate?
Models enforce key uniqueness, non-null values, references and stream categories. Custom SQL tests check count conservation and the single applicable configuration.

### 24. How do you avoid an inflated production count?
Aggregate production, downtime and energy independently at machine-shift grain. Join the results against the scheduled machine-shift scaffold.

### 25. How is OEE calculated across products?
Sum good units weighted by each product cycle time and divide by planned production time. Unit yield separately uses good and produced counts.

### 26. How do you handle report disagreement?
The four reconciliation totals and each supported KPI slice must agree with the V2 reference at the documented tolerance. Publication stops if a comparison fails.

### 27. What did V3 change about defect rate?
The coverage mart pairs quality and production observations at a common grain. It counts gaps so unmatched defects are visible beside the rate.

### 28. Can this measure genuine finished-factory throughput?
The simulation exposes a final-stage flag, so the mart can report observed final-stage good units. Serial routing and WIP would be required to infer actual factory throughput.

### 29. How does Airflow recover after a failed task?
Dependencies halt downstream work. Retries reuse persisted stage state, and manually clearing a task repeats only work that has yet to complete.

### 30. How do you avoid publishing partial output?
The Gold database and report files are staged separately from the prior snapshot. Publication is one atomic pointer replacement after validation.

### 31. How would you scale the architecture?
Move immutable objects and Delta tables to shared durable storage, add managed orchestration and verify multi-writer behavior. Use measured partition sizes and query plans to guide changes.

### 32. How can a reviewer reproduce the portfolio evidence?
Run the offline Compose profile and the Airflow verification script, inspect dbt lineage, compare the SQLite reference and open the published Power BI handoff.

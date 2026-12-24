# Lakehouse architecture

FactoryPulse models a shop-floor analyst who needs traceable production, quality and energy metrics while new sensor observations continue arriving. The merged V2 simulator and SQLite pipeline remain runnable and supply the reference calculations.

```mermaid
flowchart LR
    C[Factory CSV snapshot] --> B[Bronze immutable CSV and Parquet]
    S[Synthetic sensor events] --> B
    W[Helsinki Open-Meteo reanalysis] --> B
    B --> V[Silver factory validation and Spark schemas]
    B --> D[Silver Spark Delta observations]
    D --> P[Version-pinned Parquet batch bridge]
    V --> G[dbt and DuckDB Gold]
    P --> G
    G --> R[V2 parity and dbt gates]
    R --> X[Published reporting snapshot]
    X --> BI[Power BI data and monitoring]
    A[Airflow DAG] -. orchestrates .-> B
    A -. orchestrates .-> G
    A -. publishes .-> X
```

## Technology choices

| Decision | Implementation |
| --- | --- |
| Source snapshot identity | A manifest hashes immutable factory CSV bytes by table. The sensor/weather batch identity includes the interval and source content or deterministic generation inputs. |
| Bronze storage | Preserve CSV and API bytes along with ordinal-based Parquet landing files. Atomically rename only complete batches. |
| Factory data in Silver | Reuse the V2 manufacturing validation rules and ground-truth checks, then enforce Spark types on accepted rows. SQLite is a temporary compatibility and reference adapter for this small extract. |
| Incremental observations in Silver | PySpark validates the schema and ranges, applies row-level quality rules and deterministically drops within-batch repeats. Delta MERGE inserts unseen event IDs within the actual event-date partitions. |
| Delta to dbt | Spark reads a committed Delta version and exports exactly the rows this batch inserted. DuckDB reads these immutable Parquet parts using a pinned adapter and requires no Delta extension or remote catalogs. |
| Gold | dbt builds dimensions, facts, machine-shift inputs and business marts. Incremental observation builds track completed batches and apply delete+insert by event ID. A sensor configuration history uses effective intervals and as-of calibration. |
| Publication | dbt tests, KPI parity and export finish in an isolated run directory. The previous database remains readable while the next run builds, then one pointer publishes a complete snapshot. |

The factory source is versioned as a file snapshot keyed by content. The streaming-style feed is delivered in bounded microbatches. This keeps incremental event handling independent of the V2 manufacturing fixture and avoids attaching unrelated Finnish weather to a machine.

Airflow serializes active DAG runs locally. A filesystem writer lock protects concurrent stage mutations, and Gold publication checks its parent snapshot before switching the pointer.

The Compose profile is a single-node development environment with local disk and UTC. Spark can use multiple local execution threads. An enterprise deployment would need durable shared object storage, multi-writer controls, distributed scheduling, and access controls. No cloud environment is provisioned. [Airflow prerequisites](https://airflow.apache.org/docs/apache-airflow/stable/installation/prerequisites.html) · [Delta runtime compatibility](https://docs.delta.io/releases/) · [dbt DuckDB configuration](https://docs.getdbt.com/reference/resource-configs/duckdb-configs)

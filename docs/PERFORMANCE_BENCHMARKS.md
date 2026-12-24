# Performance benchmarks

Measured in the Linux Docker profile on GitHub Actions. Standard measurements used Spark local[2] with a 768 MiB driver setting. The separate large run used local[2] and 1,536 MiB. Full runs started from a clean state. Incremental runs added a second day with 1% as many new sensor records. Each day also added 48 weather observations.

| Initial sensor rows | Mode | New sensor rows | Ingest s | Sensor rows/s | Silver s | dbt s | End-to-end s | Gold query ms |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100,000 | Full | 100,000 | 0.395 | 253,165 | 19.264 | 8.490 | 29.180 | 3.568 |
| 100,000 | Incremental | 1,000 | 0.010 | 100,000 | 13.575 | 8.440 | 23.061 | 2.589 |
| 1,000,000 | Full | 1,000,000 | 3.006 | 332,668 | 38.058 | 9.954 | 52.083 | 7.905 |
| 1,000,000 | Incremental | 10,000 | 0.045 | 222,222 | 14.096 | 10.925 | 26.187 | 6.773 |
| 5,000,000 | Full | 5,000,000 | 18.084 | 276,488 | 107.140 | 19.414 | 145.909 | 25.326 |
| 5,000,000 | Incremental | 50,000 | 0.204 | 245,098 | 17.859 | 18.874 | 38.567 | 24.787 |

| Initial records | Full Bronze MiB | Full Delta MiB | Full Gold MiB | Gold MiB after incremental | Child peak RSS observed after full |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100,000 | 1.36 | 7.94 | 15.26 | 24.26 | 238 MiB |
| 1,000,000 | 6.26 | 78.22 | 113.01 | 163.01 | 565 MiB |
| 5,000,000 | 29.89 | 390.95 | 489.51 | 705.92 | 1,023 MiB |

Storage covers the Bronze, Delta, and DuckDB files at the measured checkpoint. The Parquet bridge and older published snapshots are outside those totals. RSS is the running `RUSAGE_CHILDREN` peak observed by the benchmark process. The query groups simulated readings by event date and returns a daily average. It was timed on a newly opened DuckDB connection inside the same runner. Each row represents one observation.

Full refresh includes factory materialization, window deduplication and the first Delta commit. Incremental runs reuse the factory snapshot and merge a smaller date partition. dbt rebuilds downstream reporting marts and the configuration history, so incremental runs retain visible fixed costs. The two profiles compare different arrival sizes and driver settings.

A local Spark formatted plan showed the event-date predicate under `PartitionFilters`. The ranking plan showed a hash exchange on event ID with two shuffle partitions, then a sort before the window operator.

```bash
docker compose run --rm lakehouse python -m lakehouse.benchmark \
  --root /state/benchmarks --output /state/measurements.json
docker compose run --rm -e FP_SPARK_MEMORY=1536m lakehouse python -m lakehouse.benchmark \
  --root /state/benchmark-large --output /state/measurements-large.json --rows 5000000
```

[Standard measurements](evidence/v3-benchmark-standard.json) · [Large measurements](evidence/v3-benchmark-large.json) · [Standard run](https://github.com/chirayukapoor5/factorypulse-360/actions/runs/51572390956) · [Large run](https://github.com/chirayukapoor5/factorypulse-360/actions/runs/51573774474)

# Open and refresh the V3 report

[FactoryPulse-V3.pbix](FactoryPulse-V3.pbix) contains the manufacturing pages and a Pipeline Monitoring page. It opens with an already verified local replay. The original [V2 report](FactoryPlus-360.pbix) remains available.

From the repository root, create a snapshot with a known run ID and copy its handoff to the host:

```bash
docker compose run --rm lakehouse python -m lakehouse run --run-id sample-jan1
docker compose up --no-start lakehouse
mkdir -p build/v3-power-bi
docker compose cp lakehouse:/state/lakehouse/published/sample-jan1/bi_handoff/. ./build/v3-power-bi/
```

Set the report's `DataRootPath` parameter to the absolute path of the copied handoff folder and refresh. The same parameter routes manufacturing tables, audit data and the monitoring table. Age compares the latest historical event with the successful replay timestamp, so a replay of the fixture is expected to show a large freshness age. The monitoring table is disconnected from manufacturing slicers. [Editable Power Query](power_query/lakehouse_monitoring_display.m) · [Native screenshot](screenshots/v3-pipeline-monitoring.jpg)

"""Capture immutable source payloads and an ordinal-preserving Parquet landing."""

import csv
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import io
import json
import logging
from pathlib import Path
import shutil
import time as clock

import pyarrow as pa
import pyarrow.parquet as pq
import requests

from lakehouse.storage import REPO, digest, new_directory, read_json, utc_now, write_json
from src.bi_handoff import TABLES

LOGGER = logging.getLogger(__name__)
FACTORY_TABLES = tuple(t for t in TABLES if t != "FactDQExceptions")
WEATHER_ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
WEATHER_FIELDS = ("temperature_2m", "wind_speed_10m")
EVENT_FIELDS = ("event_time", "machine_id", "sensor_name", "reading", "unit")
SCHEMA_V2_FIELD = "firmware_revision"
RAW_FIELDS = (*EVENT_FIELDS, SCHEMA_V2_FIELD, "stream", "source")
RAW_SCHEMA = pa.schema([("ordinal", pa.int64()), *((field, pa.string()) for field in RAW_FIELDS)])


def factory_files(source):
    files = {f"{t}.csv": source / f"{t}.csv" for t in FACTORY_TABLES}
    fault_manifest = source / "fault_events.json"
    if fault_manifest.is_file():
        files[fault_manifest.name] = fault_manifest
    return files


def ingest_factory(root, source):
    files = factory_files(source)
    hashes = {name: sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
    snapshot = digest(hashes)
    output = root / "bronze" / "factory" / snapshot
    if output.exists():
        return snapshot
    with new_directory(output) as temp:
        raw = temp / "raw"
        raw.mkdir()
        counts = {}
        ingestion_time = utc_now()
        for name, path in files.items():
            shutil.copyfile(path, raw / name)
            if path.suffix == ".csv":
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    reader = csv.DictReader(stream)
                    rows = [
                        {"source_record_id": f"{path.stem}:{ordinal}",
                         "source_timestamp": row.get("Date") or row.get("DateKey"),
                         "payload": json.dumps(row, separators=(",", ":"))}
                        for ordinal, row in enumerate(reader, 1)
                    ]
                counts[path.stem] = len(rows)
                schema = pa.schema([(k, pa.string()) for k in ("source_record_id", "source_timestamp", "payload")])
                pq.write_table(pa.Table.from_pylist(rows, schema=schema), temp / f"{path.stem}.parquet")
        write_json(temp / "manifest.json", {"batch_id": snapshot, "ingested_at": ingestion_time,
                                             "sha256": hashes, "rows": counts})
    LOGGER.info("stage=bronze_factory snapshot=%s rows=%d", snapshot, sum(counts.values()))
    return snapshot


def weather_payload(event_date, mode, *, get=requests.get, attempts=3, pause=clock.sleep):
    if mode == "fixture":
        fixture = REPO / "lakehouse" / "fixtures" / "helsinki_era5.json"
        return fixture.read_bytes()
    if mode != "live":
        raise ValueError(f"Unknown weather mode {mode!r}")
    params = {"latitude": 60.1699, "longitude": 24.9384, "start_date": event_date.isoformat(),
              "end_date": event_date.isoformat(), "hourly": ",".join(WEATHER_FIELDS),
              "timezone": "GMT", "models": "era5"}
    for attempt in range(attempts):
        try:
            response = get(WEATHER_ENDPOINT, params=params, timeout=(5, 15))
            response.raise_for_status()
            return response.content
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            status = exc.response.status_code if getattr(exc, "response", None) is not None else None
            if (status is not None and status < 500 and status != 429) or attempt + 1 == attempts:
                raise
            LOGGER.warning("stage=weather_retry attempt=%d status=%s", attempt + 1, status)
            pause(2 ** attempt)
    raise AssertionError("At least one API attempt is required")


def weather_records(content, event_date):
    data = json.loads(content)
    if data["utc_offset_seconds"] != 0:
        raise ValueError("Weather timestamps must be UTC")
    hourly, units = data["hourly"], data["hourly_units"]
    records = []
    for timestamp, *values in zip(hourly["time"], *(hourly[f] for f in WEATHER_FIELDS), strict=True):
        if date.fromisoformat(timestamp[:10]) != event_date:
            continue
        for field, value in zip(WEATHER_FIELDS, values, strict=True):
            records.append({"event_time": timestamp + ":00Z", "machine_id": None, "sensor_name": field,
                            "reading": None if value is None else str(value), "unit": units[field],
                            "stream": "weather", "source": "open-meteo-era5-helsinki"})
    if len(records) != 24 * len(WEATHER_FIELDS):
        raise ValueError(f"Expected 24 UTC hours of Helsinki weather for {event_date}")
    return records


def sensor_file(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        missing = set(EVENT_FIELDS) - set(columns)
        unexpected = set(columns) - set(EVENT_FIELDS) - {SCHEMA_V2_FIELD}
        if missing or unexpected or len(columns) != len(set(columns)):
            raise ValueError(f"Sensor schema mismatch: missing={sorted(missing)}, unexpected={sorted(unexpected)}")
        for row in reader:
            if None in row:
                raise ValueError("Sensor CSV row exceeds declared column count")
            yield {**row, "stream": "sensor", "source": "simulated-industrial-events"}


def simulated_sensors(event_date, count, machine_ids):
    midnight = datetime.combine(event_date, time(), timezone.utc)
    firmware = "cal-v2" if event_date >= date(2024, 1, 2) else "cal-v1"
    for index in range(count):
        event_time = midnight + timedelta(microseconds=index * 86400000000 // count)
        yield {"event_time": event_time.isoformat(), "machine_id": machine_ids[index % len(machine_ids)],
               "sensor_name": "temperature", "reading": str(35 + (index % 613) / 20), "unit": "C",
               "firmware_revision": firmware, "stream": "sensor", "source": "simulated-industrial-events"}


def ingest_observations(root, event_date, mode, count, machine_ids, input_file=None):
    payload = weather_payload(event_date, mode)
    weather = weather_records(payload, event_date)
    sensor_identity = sha256(input_file.read_bytes()).hexdigest() if input_file else [count, machine_ids, 1]
    batch_id = digest([event_date.isoformat(), weather, sensor_identity])
    output = root / "bronze" / "observations" / batch_id
    if output.exists():
        return batch_id
    with new_directory(output) as temp:
        (temp / "weather-response.json").write_bytes(payload)
        if input_file:
            shutil.copyfile(input_file, temp / "sensor-source.csv")
        sensors = sensor_file(input_file) if input_file else simulated_sensors(event_date, count, machine_ids)
        with pq.ParquetWriter(temp / "events.parquet", RAW_SCHEMA, compression="zstd") as writer:
            rows = []
            sensor_count = 0
            for sensor_count, sensor in enumerate(sensors, 1):
                rows.append({**sensor, "ordinal": sensor_count})
                if len(rows) == 32768:
                    writer.write_table(pa.Table.from_pylist(rows, schema=RAW_SCHEMA))
                    rows.clear()
            rows.extend({**row, "ordinal": ordinal} for ordinal, row in enumerate(weather, sensor_count + 1))
            writer.write_table(pa.Table.from_pylist(rows, schema=RAW_SCHEMA))
        write_json(temp / "manifest.json", {
            "batch_id": batch_id, "requested_date": event_date.isoformat(), "ingested_at": utc_now(),
            "rows": sensor_count + len(weather), "sensor_rows": sensor_count, "weather_rows": len(weather),
            "weather_mode": mode, "weather_source": WEATHER_ENDPOINT,
        })
    LOGGER.info("stage=bronze_observations batch_id=%s rows=%s", batch_id, sensor_count + len(weather))
    return batch_id


def validate_bronze(root, factory_id, batch_id):
    factory = root / "bronze" / "factory" / factory_id
    obs = root / "bronze" / "observations" / batch_id
    factory_manifest = read_json(factory / "manifest.json")
    for filename, expected in factory_manifest["sha256"].items():
        if sha256((factory / "raw" / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Bronze factory checksum changed: {filename}")
    for table, rows in factory_manifest["rows"].items():
        if pq.ParquetFile(factory / f"{table}.parquet").metadata.num_rows != rows:
            raise ValueError(f"Bronze factory row count changed: {table}")
    manifest = read_json(obs / "manifest.json")
    parquet = pq.ParquetFile(obs / "events.parquet")
    if parquet.schema_arrow != RAW_SCHEMA or parquet.metadata.num_rows != manifest["rows"]:
        raise ValueError("Bronze observation schema or count differs from manifest")

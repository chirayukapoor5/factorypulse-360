from datetime import date
import io
import json
from pathlib import Path
import shutil

import pytest
import requests

from lakehouse import bronze
from lakehouse import __main__ as cli
from lakehouse.storage import read_json

DAY = date(2024, 1, 2)


def test_duplicate_payload_and_filename_are_idempotent(tmp_path):
    a = tmp_path / "a.csv"
    a.write_text("event_time,machine_id,sensor_name,reading,unit\n2024-01-02T00:00:00Z,M111,temperature,40,C\n")
    b = tmp_path / "b.csv"
    shutil.copyfile(a, b)
    first = bronze.ingest_observations(tmp_path, DAY, "fixture", 1, ["M111"], a)
    assert bronze.ingest_observations(tmp_path, DAY, "fixture", 1, ["M111"], b) == first
    assert len(list((tmp_path / "bronze" / "observations").iterdir())) == 1


@pytest.mark.parametrize("header", ["event_time,machine_id", "event_time,machine_id,sensor_name,reading,unit,mystery"])
def test_missing_or_unapproved_columns_block_immutable_commit(tmp_path, header):
    source = tmp_path / "broken.csv"
    source.write_text(header + "\n")
    with pytest.raises(ValueError, match="schema mismatch"):
        bronze.ingest_observations(tmp_path, DAY, "fixture", 1, ["M111"], source)
    assert not list((tmp_path / "bronze" / "observations").iterdir())


def test_api_timeout_retries_three_times_and_never_assembles_partial_response():
    calls, waits = [], []

    def fail(url, *, params, timeout):
        calls.append((url, params, timeout))
        raise requests.Timeout("test timeout")

    with pytest.raises(requests.Timeout):
        bronze.weather_payload(DAY, "live", get=fail, pause=waits.append)
    assert len(calls) == 3 and waits == [1, 2]
    assert all(call[2] == (5, 15) for call in calls)


def test_interrupted_stage_can_be_restarted_without_skipping_it(tmp_path, monkeypatch):
    def interrupted(*args):
        raise SystemExit(90)

    original = cli._stage
    monkeypatch.setattr(cli, "_stage", interrupted)
    options = { "event_date": DAY.isoformat(), "factory_dir": str(cli.DEFAULT_FACTORY),
                "weather_mode": "fixture", "sensor_count": 1, "events_csv": None,
                "max_reject_rate": 0.05 }
    with pytest.raises(SystemExit):
        cli.run_stage(tmp_path, "recover", "ingest", options)
    assert read_json(tmp_path / "runs" / "recover" / "state.json")["stages"]["ingest"]["status"] == "RUNNING"
    assert not (tmp_path / "latest.json").exists()
    monkeypatch.setattr(cli, "_stage", original)
    cli.run_stage(tmp_path, "recover", "ingest", options)
    cli.run_stage(tmp_path, "recover", "bronze_check", options)
    assert read_json(tmp_path / "runs" / "recover" / "state.json")["stages"]["bronze_check"]["status"] == "SUCCESS"

"""Regression coverage for fault matching, publication and analytical contracts."""

from contextlib import closing
from datetime import datetime
import json
import re
import sqlite3
import subprocess
import sys

import pandas as pd
import pytest

from src import bi_handoff, generate_reports, inject_faults, load_external_ai4i, load_sqlite, run_pipeline, simulate, validate
from src.dq_audit import audit_validation


def corruption(conn, table, column, value):
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute(
        f"UPDATE {table} SET {column} = ? WHERE rowid = (SELECT MIN(rowid) FROM {table})",
        (value,),
    )
    conn.commit()


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    path = tmp_path_factory.mktemp("v2_snapshot")
    run_pipeline.run_pipeline(days=3, output_dir=path)
    return path


def test_manifest_matches_physical_records_and_field_labels(tmp_path, monkeypatch):
    sim = tmp_path / "source"
    simulate.simulate_production(datetime(2024, 1, 1), 1, 42, sim)
    raw = sim / "raw"
    faulty = raw / "faulty"
    config = dict.fromkeys(inject_faults.FAULT_CONFIG, 0)
    config["duplicate_id"] = 1
    monkeypatch.setattr(inject_faults, "FAULT_CONFIG", config)
    events = inject_faults.inject_faults(raw, faulty)
    validate.run_validation(faulty, sim / "curated", strict=True)
    summary = json.loads((sim / "curated" / "validation_summary.json").read_text())
    assert summary["injected_events"] == events["DuplicatePrimaryKey"]
    assert summary["affected_records"] == summary["quarantined"] == 2 * summary["injected_events"]
    assert summary["scores"]["precision"] == summary["scores"]["recall"] == 1
    assert summary["accepted"] == 0


def test_precision_recall_match_by_record_rule_and_field(tmp_path):
    a = {"RecordIdentifier": "FactProduction:1", "RuleViolated": "NegativeValue",
         "RuleField": "GoodUnits", "SourceTable": "FactProduction"}
    b = {**a, "RuleField": "ProducedUnits"}
    c = {**a, "RuleField": "TargetUnits"}
    events = [{"event_id": "a", "labels": [a]}, {"event_id": "b", "labels": [b]}]
    (tmp_path / "fault_events.json").write_text(json.dumps(events))
    frame = pd.DataFrame({"GoodUnits": [-1, 5]})
    facts = {"FactProduction": frame}
    accepted = {"FactProduction": frame.iloc[1:]}
    summary = audit_validation(tmp_path, facts, accepted, [a, c])
    assert (summary["injected_events"], summary["affected_records"]) == (2, 1)
    assert (summary["violations"], summary["quarantined"], summary["accepted"]) == (2, 1, 1)
    assert summary["scores"] == {
        "matched": 1, "unlabelled_detections": 1, "missed": 1,
        "precision": 0.5, "recall": 0.5, "f1": 0.5,
    }


def test_empty_facts_yield_undefined_detection_scores(snapshot, tmp_path):
    raw = tmp_path / "faulty"
    raw.mkdir()
    original = snapshot / "data" / "raw" / "faulty"
    for table in validate.DIMENSIONS:
        (raw / f"{table}.csv").write_bytes((original / f"{table}.csv").read_bytes())
    for table in validate.FACTS:
        frame = pd.read_csv(original / f"{table}.csv", nrows=0)
        frame.to_csv(raw / f"{table}.csv", index=False)
    (raw / "fault_events.json").write_text("[]")
    curated = tmp_path / "curated"
    assert validate.run_validation(raw, curated, strict=True) == (0, 0)
    result = json.loads((curated / "validation_summary.json").read_text())
    assert all(result["scores"][metric] is None for metric in ("precision", "recall", "f1"))
    db = tmp_path / "empty.db"
    load_sqlite.load_sqlite(db, curated, curated)
    assert generate_reports.generate_reports(db, tmp_path / "reports")["status"] == "BALANCED"
    assert bi_handoff.export_handoff(db, tmp_path / "bi")["FactProduction"]["rows"] == 0


def test_missing_required_column_fails_before_warehouse_load(snapshot, tmp_path):
    source = snapshot / "data" / "raw" / "faulty"
    raw = tmp_path / "faulty"
    raw.mkdir()
    for path in source.iterdir():
        (raw / path.name).write_bytes(path.read_bytes())
    file = raw / "FactProduction.csv"
    pd.read_csv(file).drop(columns="TargetUnits").to_csv(file, index=False)
    with pytest.raises(ValueError, match="FactProduction.*TargetUnits"):
        validate.run_validation(raw, tmp_path / "curated", strict=True)


def test_invalid_fact_grain_and_nulls_are_quarantined(snapshot, tmp_path):
    raw = tmp_path / "faulty"
    raw.mkdir()
    for name in validate.DIMENSIONS:
        source = snapshot / "data" / "raw" / "faulty" / f"{name}.csv"
        (raw / source.name).write_bytes(source.read_bytes())
    production = pd.read_csv(snapshot / "data" / "curated" / "FactProduction.csv").iloc[:3].copy()
    grain = validate.PRODUCT_GRAIN
    production.loc[1, grain] = production.loc[0, grain]
    production.loc[2, "ShiftKey"] = None
    production.to_csv(raw / "FactProduction.csv", index=False)
    out = tmp_path / "curated"
    assert validate.run_validation(raw, out) == (3, 3)
    exc = pd.read_csv(out / "FactDQExceptions.csv")
    assert exc["RuleViolated"].value_counts().to_dict() == {"DuplicateNaturalKey": 2, "NullRequired": 1}


def test_warehouse_fault_rolls_back_existing_snapshot(snapshot, tmp_path):
    old = snapshot / "data" / "factorypulse.db"
    db = tmp_path / old.name
    db.write_bytes(old.read_bytes())
    curated = tmp_path / "curated"
    curated.mkdir()
    for source in (snapshot / "data" / "curated").glob("*.csv"):
        (curated / source.name).write_bytes(source.read_bytes())
    path = curated / "FactEnergy.csv"
    frame = pd.read_csv(path)
    frame.loc[0, "MachineKey"] = -99
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="FactEnergy.*FOREIGN KEY"):
        load_sqlite.load_sqlite(db, curated, curated)
    assert db.read_bytes() == old.read_bytes()


def test_uci_ingestion_is_idempotent_and_isolated(snapshot, tmp_path):
    db = tmp_path / "warehouse.db"
    db.write_bytes((snapshot / "data" / "factorypulse.db").read_bytes())
    with closing(sqlite3.connect(db)) as conn:
        original = conn.execute("SELECT * FROM FactSensor ORDER BY SensorKey").fetchall()
        before = conn.execute(f"SELECT {bi_handoff.KPI_TOTALS} FROM v_ManufacturingMetrics").fetchone()
        assert load_external_ai4i.load_ai4i(db) == 50_000
        assert conn.execute("SELECT * FROM FactSensor ORDER BY SensorKey").fetchall() == original
        assert conn.execute(f"SELECT {bi_handoff.KPI_TOTALS} FROM v_ManufacturingMetrics").fetchone() == before
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO FactSensor (UDI, SensorName, SensorValue, is_external)
                SELECT UDI, SensorName, SensorValue, 1 FROM FactSensor WHERE is_external = 1 LIMIT 1
            """)


def test_uci_rejects_duplicate_source_rows_before_replacing(snapshot, tmp_path):
    db = tmp_path / "warehouse.db"
    db.write_bytes((snapshot / "data" / "factorypulse.db").read_bytes())
    file = tmp_path / "invalid.csv"
    frame = pd.read_csv(load_external_ai4i.DEFAULT_AI4I, nrows=1)
    pd.concat([frame, frame]).to_csv(file, index=False)
    before = db.read_bytes()
    with pytest.raises(ValueError, match="unique positive UDI"):
        load_external_ai4i.load_ai4i(db, file)
    assert db.read_bytes() == before


@pytest.mark.parametrize(("table", "column", "report_metric"), [
    ("FactProduction", "MachineKey", "ProducedUnits"),
    ("FactProduction", "MachineKey", "GoodUnits"),
    ("FactDowntime", "ReasonKey", "DowntimeMinutes"),
    ("FactEnergy", "MachineKey", "EnergyKWh"),
])
def test_report_cli_exits_on_each_independent_reconciliation_failure(snapshot, tmp_path, table, column, report_metric):
    db = tmp_path / "broken.db"
    db.write_bytes((snapshot / "data" / "factorypulse.db").read_bytes())
    with closing(sqlite3.connect(db)) as conn:
        if report_metric == "DowntimeMinutes":
            # Make the missing observation smaller than the old report rounding threshold.
            conn.execute("UPDATE FactDowntime SET DowntimeMinutes = 0.00001 WHERE DowntimeKey = (SELECT MIN(DowntimeKey) FROM FactDowntime)")
            conn.commit()
        if report_metric == "ProducedUnits":
            # A zero-valued good count isolates the produced-unit gate.
            conn.execute("""
                UPDATE FactProduction SET ProducedUnits = 1, GoodUnits = 0, RejectedUnits = 1
                WHERE rowid = (SELECT MIN(rowid) FROM FactProduction)
            """)
            conn.commit()
        corruption(conn, table, column, -1)

    reports = tmp_path / "reports"
    result = subprocess.run(
        [sys.executable, "-m", "src.generate_reports", "--db-path", str(db), "--reports-dir", str(reports)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "UNBALANCED" in result.stdout
    report = pd.read_csv(reports / "reconciliation_report.csv").set_index("Metric")
    assert report.loc[report_metric, "Status"] == "UNBALANCED"
    if report_metric == "ProducedUnits":
        assert report.loc["GoodUnits", "Status"] == "BALANCED"
    if report_metric == "DowntimeMinutes":
        assert 0 < report.loc[report_metric, "Variance"] < 0.001


def test_pipeline_blocks_publish_on_failed_reconciliation(monkeypatch, tmp_path):
    run_pipeline.run_pipeline(days=1, output_dir=tmp_path)
    paths = [tmp_path / "data" / "factorypulse.db",
             tmp_path / "bi_handoff" / "facts" / "FactProduction.csv",
             tmp_path / "reports" / "analytics" / "reconciliation_report.csv"]
    before = {path: path.read_bytes() for path in paths}
    load = load_external_ai4i.load_ai4i

    def corrupt(db, ai4i_csv):
        rows = load(db, ai4i_csv)
        with closing(sqlite3.connect(db)) as conn:
            corruption(conn, "FactEnergy", "MachineKey", -1)
        return rows

    monkeypatch.setattr(load_external_ai4i, "load_ai4i", corrupt)
    assert run_pipeline.main(["--days", "2", "--output-dir", str(tmp_path)]) == 1
    assert {path: path.read_bytes() for path in paths} == before


def test_repeated_pipeline_updates_custom_exports(tmp_path):
    reports, bi = tmp_path / "reports", tmp_path / "exports"
    settings = dict(output_dir=tmp_path / "run", reports_dir=reports, bi_dir=bi)
    run_pipeline.run_pipeline(days=2, **settings)
    run_pipeline.run_pipeline(days=1, **settings)
    first = (bi / "kpi_reference.csv").read_bytes()
    run_pipeline.run_pipeline(days=1, **settings)
    assert (bi / "kpi_reference.csv").read_bytes() == first
    manifest = json.loads((bi / "export_manifest.json").read_text())
    assert manifest["DimDate"]["rows"] == 1
    assert manifest["FactSensor"]["rows"] < 50_200
    assert (bi / "reconciliation_report.csv").read_bytes() == (reports / "reconciliation_report.csv").read_bytes()
    assert (bi / "validation_summary.json").read_bytes() == (reports / "validation_summary.json").read_bytes()


def test_power_query_declares_every_exported_table_column(snapshot, repo_root):
    manifest = json.loads((snapshot / "bi_handoff" / "export_manifest.json").read_text())
    m = (repo_root / "bi_handoff" / "power_query" / "transformations.m").read_text()
    for table, obj in manifest.items():
        if "columns" in obj:
            section = next(fragment for fragment in m.split("in\n") if f"{table}.csv" in fragment)
            assert set(re.findall(r'\{"([A-Za-z_]+)", [^}]*\}', section)) == obj["columns"].keys()


@pytest.mark.parametrize("where", [
    "1=1", "LineKey = 2", "MachineKey = 13", "ShiftKey = 2",
    "DateKey = 20240102 AND LineKey = 3 AND ShiftKey = 1",
    "DateKey = 20240103 AND MachineKey = 5 AND ShiftKey = 2",
])
def test_filtered_kpis_against_direct_fact_calculations(snapshot, tmp_path, where):
    db = tmp_path / "mixed.db"
    db.write_bytes((snapshot / "data" / "factorypulse.db").read_bytes())
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("UPDATE DimShift SET ScheduledMinutes = 390 WHERE ShiftKey = 2")
        conn.execute("UPDATE DimProduct SET IdealCycleTimeMinutes = 2.5 WHERE ProductKey = 2")
        cols = [description[0] for description in conn.execute(
            f"SELECT {bi_handoff.KPI_TOTALS} FROM v_ManufacturingMetrics WHERE {where}"
        ).description]
        calculated = dict(zip(cols, conn.execute(
            f"SELECT {bi_handoff.KPI_TOTALS} FROM v_ManufacturingMetrics WHERE {where}"
        ).fetchone(), strict=True))
        dim = pd.read_sql_query("""
            SELECT d.DateKey, s.ShiftKey, m.MachineKey, m.LineKey, s.ScheduledMinutes
            FROM DimDate d CROSS JOIN DimShift s CROSS JOIN DimMachine m
        """, conn).query(where.replace("1=1", "LineKey > 0").replace(" = ", " == ").replace(" AND ", " and "))
        keys = ["DateKey", "ShiftKey", "MachineKey"]
        facts = {}
        for table in ("FactProduction", "FactDowntime", "FactEnergy"):
            fact = pd.read_sql_query(f"SELECT * FROM {table}", conn)
            facts[table] = fact.merge(dim[keys], on=keys, validate="many_to_one")
        cycles = pd.read_sql_query("SELECT ProductKey, IdealCycleTimeMinutes AS Cycle FROM DimProduct", conn)
    p = facts["FactProduction"].merge(cycles, on="ProductKey", validate="many_to_one")
    d = facts["FactDowntime"]
    e = facts["FactEnergy"]
    planned = dim["ScheduledMinutes"].sum() - d.loc[d["Planned"] == 1, "DowntimeMinutes"].sum()
    operated = planned - d.loc[d["Planned"] == 0, "DowntimeMinutes"].sum()
    assert calculated["AvailabilityPct"] == pytest.approx(100 * operated / planned)
    assert calculated["PerformancePct"] == pytest.approx(100 * (p["ProducedUnits"] * p["Cycle"]).sum() / operated)
    assert calculated["QualityPct"] == pytest.approx(100 * p["GoodUnits"].sum() / p["ProducedUnits"].sum())
    assert calculated["OEE_Pct"] == pytest.approx(100 * (p["GoodUnits"] * p["Cycle"]).sum() / planned)
    assert calculated["ScrapRatePct"] == pytest.approx(100 * p["RejectedUnits"].sum() / p["ProducedUnits"].sum())
    assert calculated["EnergyIntensity_kWhPerUnit"] == pytest.approx(e["EnergyKWh"].sum() / p["GoodUnits"].sum())
    assert calculated["TargetVariancePct"] == pytest.approx(100 * (p["ProducedUnits"].sum() / p["TargetUnits"].sum() - 1))


@pytest.mark.parametrize("settings", [{"seed": -1}, {"days": 0}, {"start_date": "2024-1-01"},
                                       {"start_date": "2099-12-31", "days": 2}])
def test_invalid_configuration_fails_before_output(tmp_path, settings):
    out = tmp_path / "out"
    with pytest.raises(ValueError):
        run_pipeline.run_pipeline(output_dir=out, **settings)
    assert not out.exists()



def test_canonical_publish_detects_drift_and_requires_reference_run(tmp_path, monkeypatch):
    from src import publish_baseline

    run = tmp_path / "run"
    run_pipeline.run_pipeline(output_dir=run)
    clone = tmp_path / "canonical"
    clone.mkdir()
    (clone / "README.md").write_text(f"# FactoryPulse\n{publish_baseline.START}\n{publish_baseline.END}\n")
    monkeypatch.setattr(publish_baseline, "BASE_DIR", clone)
    publish_baseline.publish(run, check=False)
    publish_baseline.publish(run, check=True)
    file = clone / "reports" / "analytics" / "production_summary.csv"
    file.write_text("changed\n")
    with pytest.raises(ValueError, match="production_summary.csv"):
        publish_baseline.publish(run, check=True)
    assert file.read_text() == "changed\n"
    manifest = run / "reports" / "analytics" / "run_manifest.json"
    values = json.loads(manifest.read_text())
    values["seed"] += 1
    manifest.write_text(json.dumps(values))
    with pytest.raises(ValueError, match="verified canonical run"):
        publish_baseline.publish(run, check=False)


def test_partial_publication_failure_restores_all_destinations(tmp_path, monkeypatch):
    from pathlib import Path

    source = tmp_path / "stage"
    source.mkdir()
    destination = tmp_path / "published"
    destination.mkdir()
    for name in ("a.csv", "b.csv"):
        (source / name).write_text("new")
        (destination / name).write_text("old")
    original_rename = Path.rename

    def reject_second_install(path, other):
        if path.name == "new" and other == destination / "b.csv":
            raise PermissionError("deliberate replacement failure")
        return original_rename(path, other)

    monkeypatch.setattr(Path, "rename", reject_second_install)
    with pytest.raises(PermissionError, match="deliberate"):
        run_pipeline._publish([(path, destination / path.name) for path in source.iterdir()])
    assert {path.name: path.read_text() for path in destination.iterdir()} == {"a.csv": "old", "b.csv": "old"}


def test_defect_count_compares_at_the_accepted_production_grain(snapshot, tmp_path):
    raw = tmp_path / "faulty"
    raw.mkdir()
    for table in [*validate.DIMENSIONS, "FactProduction", "FactQuality"]:
        path = snapshot / "data" / "raw" / f"{table}.csv"
        (raw / path.name).write_bytes(path.read_bytes())
    path = raw / "FactQuality.csv"
    quality = pd.read_csv(path)
    quality.loc[0, "DefectCount"] += 11
    quality.to_csv(path, index=False)
    curated = tmp_path / "curated"
    validate.run_validation(raw, curated)
    exceptions = pd.read_csv(curated / "FactDQExceptions.csv")
    assert exceptions["RuleViolated"].tolist() == ["DefectCountMismatch"]
    assert exceptions["RecordIdentifier"].tolist() == ["FactQuality:1"]

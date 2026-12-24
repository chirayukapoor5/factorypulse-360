"""Export a checked, typed CSV handoff from a single SQLite read snapshot."""

from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3

from src.validate import DIMENSIONS, FACTS

TABLES = {
    **dict.fromkeys(DIMENSIONS, "dimensions"), **dict.fromkeys(FACTS, "facts"),
    "FactDQExceptions": "exceptions",
}
KPI_TOTALS = """
    COUNT(*) AS ScheduledMachineShifts,
    COALESCE(SUM(HasProduction), 0) AS ProductionObservedShifts,
    COALESCE(SUM(HasDowntime), 0) AS DowntimeObservedShifts,
    COALESCE(SUM(HasEnergy), 0) AS EnergyObservedShifts,
    SUM(ScheduledProductionMinutes) AS ScheduledProductionMinutes,
    SUM(PlannedProductionMinutes) AS PlannedProductionMinutes,
    SUM(OperatingMinutes) AS OperatingMinutes,
    SUM(PlannedMaintenanceMinutes + UnplannedDowntimeMinutes) AS DowntimeMinutes,
    SUM(IdealProductionMinutes) AS IdealProductionMinutes,
    SUM(IdealGoodMinutes) AS IdealGoodMinutes,
    SUM(TargetUnits) AS TargetUnits, SUM(TotalUnits) AS TotalUnits,
    SUM(GoodUnits) AS GoodUnits, SUM(RejectedUnits) AS RejectedUnits,
    SUM(TotalEnergyKWh) AS TotalEnergyKWh,
    SUM(OperatingMinutes) * 100.0 / NULLIF(SUM(PlannedProductionMinutes), 0) AS AvailabilityPct,
    SUM(IdealProductionMinutes) * 100.0 / NULLIF(SUM(OperatingMinutes), 0) AS PerformancePct,
    SUM(GoodUnits) * 100.0 / NULLIF(SUM(TotalUnits), 0) AS QualityPct,
    SUM(RejectedUnits) * 100.0 / NULLIF(SUM(TotalUnits), 0) AS ScrapRatePct,
    SUM(IdealGoodMinutes) * 100.0 / NULLIF(SUM(PlannedProductionMinutes), 0) AS OEE_Pct,
    SUM(TotalEnergyKWh) * 1.0 / NULLIF(SUM(GoodUnits), 0) AS EnergyIntensity_kWhPerUnit,
    SUM(TotalUnits - TargetUnits) AS TargetVarianceUnits,
    SUM(TotalUnits - TargetUnits) * 100.0 / NULLIF(SUM(TargetUnits), 0) AS TargetVariancePct
"""


def _export(path, columns, rows, declarations=None):
    """Check that the CSV round-trips the SQLite rows, including header-only tables."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n", quoting=csv.QUOTE_ALL)
        writer.writerow(columns)
        writer.writerows(rows)
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader) != list(columns):
            raise ValueError(f"{path.name}: CSV columns differ from the database")
        for actual, expected in zip(reader, rows, strict=True):
            if actual != ["" if value is None else str(value) for value in expected]:
                raise ValueError(f"{path.name}: CSV row differs from the database")
            if declarations:
                for value, declaration in zip(expected, declarations, strict=True):
                    valid_types = {
                        "INTEGER": (int,), "BOOLEAN": (int,), "REAL": (int, float),
                        "TEXT": (str,), "DATE": (str,), "TIME": (str,),
                    }[declaration]
                    if value is not None and not isinstance(value, valid_types):
                        raise ValueError(f"{path.name}: invalid value for {declaration}")


def export_handoff(db_path, output_dir):
    """Export the dimension and fact tables, KPI reference and an export manifest."""
    output_dir = Path(output_dir)
    manifest = {}
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("BEGIN")
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Cannot export BI handoff with invalid foreign keys")
        for table, folder in TABLES.items():
            schema = conn.execute(f"PRAGMA table_info({table})").fetchall()
            key = next(col[1] for col in schema if col[5])
            columns = [col[1] for col in schema]
            rows = conn.execute(f"SELECT * FROM {table} ORDER BY {key}").fetchall()
            path = output_dir / folder / f"{table}.csv"
            types = [col[2] for col in schema]
            _export(path, columns, rows, types)
            manifest[table] = {"rows": len(rows), "columns": dict(zip(columns, types, strict=True))}

        reference = []
        for scope, entity, grouping in [
            ("Factory", "'All machines'", ""), ("Line", "LineName", " GROUP BY LineKey, LineName"),
            ("Shift", "ShiftName", " GROUP BY ShiftKey, ShiftName"),
            ("Machine", "MachineName", " GROUP BY MachineKey, MachineName"),
            ("Date", "Date", " GROUP BY Date"),
            ("Date/Line/Shift", "Date || ' / ' || LineName || ' / ' || ShiftName",
             " GROUP BY Date, LineKey, LineName, ShiftKey, ShiftName"),
        ]:
            cursor = conn.execute(
                f"SELECT ? AS Scope, {entity} AS Entity, {KPI_TOTALS} "
                f"FROM v_ManufacturingMetrics{grouping} ORDER BY Entity", (scope,),
            )
            reference.extend(cursor.fetchall())
        _export(output_dir / "kpi_reference.csv", [col[0] for col in cursor.description], reference)
        manifest["kpi_reference"] = {"rows": len(reference)}
    (output_dir / "export_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


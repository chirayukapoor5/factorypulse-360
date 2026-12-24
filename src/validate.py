"""Validate faulty source CSVs and write run-local curated data and audit evidence."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import BASE_DIR
from src.dq_audit import audit_validation, source_id, validation_markdown

EXCEPTION_COLUMNS = [
    "ExceptionKey", "ExecutionTimestamp", "SourceTable", "RecordIdentifier",
    "RuleViolated", "Severity", "Disposition", "Description", "RawPayload", "RuleField",
]

DIMENSIONS = {
    "DimDate": ("DateKey",),
    "DimShift": ("ShiftKey", "ScheduledMinutes"),
    "DimLine": ("LineKey",),
    "DimMachine": ("MachineKey", "LineKey"),
    "DimProduct": ("ProductKey", "IdealCycleTimeMinutes"),
    "DimReason": ("ReasonKey",),
}
FK_DIMENSIONS = {
    "DateKey": "DimDate", "ShiftKey": "DimShift", "MachineKey": "DimMachine",
    "ProductKey": "DimProduct", "ReasonKey": "DimReason", "DefectReasonKey": "DimReason",
}
MACHINE_SHIFT = ["DateKey", "ShiftKey", "MachineKey"]
PRODUCT_GRAIN = [*MACHINE_SHIFT, "ProductKey"]
QUANTITIES = ["ProducedUnits", "GoodUnits", "RejectedUnits", "TargetUnits"]
FACTS = {
    "FactProduction": ("ProductionKey", PRODUCT_GRAIN, QUANTITIES, []),
    "FactDowntime": ("DowntimeKey", [*MACHINE_SHIFT, "ReasonKey", "Planned"], [], ["DowntimeMinutes"]),
    "FactQuality": ("QualityKey", [*PRODUCT_GRAIN, "DefectReasonKey"], ["DefectCount"], []),
    "FactEnergy": ("EnergyKey", MACHINE_SHIFT, [], ["EnergyKWh"]),
    "FactSensor": ("SensorKey", ["DateKey", "MachineKey"], [], ["SensorValue"]),
}
VALID_SENSOR_NAMES = {"Temp", "Vibration", "Pressure", "Temperature", "Current", "Speed"}


def _require_columns(frame, table, columns):
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"{table}: missing required columns {sorted(missing)}")


def _dimension_path(raw_dir, dim):
    path = raw_dir / f"{dim}.csv"
    return path if path.exists() else raw_dir.parent / path.name


def _load_dimensions(raw_dir):
    dimensions = {}
    for table, columns in DIMENSIONS.items():
        path = _dimension_path(raw_dir, table)
        frame = pd.read_csv(path)
        _require_columns(frame, table, columns)
        key = frame[columns[0]]
        numeric = pd.to_numeric(key, errors="coerce")
        if (key.empty or key.duplicated().any()
                or not (np.isfinite(numeric) & (numeric > 0) & (numeric % 1 == 0)).all()):
            raise ValueError(f"{table}: expected nonempty, unique positive integer keys")
        for col in ("ScheduledMinutes", "IdealCycleTimeMinutes"):
            if col in frame:
                values = pd.to_numeric(frame[col], errors="coerce")
                if not (np.isfinite(values) & (values > 0)).all():
                    raise ValueError(f"{table}: invalid {col}")
        if table == "DimDate" and "Date" in frame:
            date = pd.to_datetime(frame["Date"], format="%Y-%m-%d", errors="coerce")
            if not date.dt.strftime("%Y%m%d").eq(key.astype(str)).all():
                raise ValueError("DimDate: Date does not match DateKey")
        if table == "DimProduct" and "IdealCycleTimeSeconds" in frame:
            seconds = pd.to_numeric(frame["IdealCycleTimeSeconds"], errors="coerce")
            if not np.isclose(seconds, frame["IdealCycleTimeMinutes"] * 60, rtol=0, atol=1e-8).all():
                raise ValueError("DimProduct: cycle time seconds and minutes disagree")
        dimensions[table] = frame
    if not dimensions["DimMachine"]["LineKey"].isin(dimensions["DimLine"]["LineKey"]).all():
        raise ValueError("DimMachine: LineKey references an unknown line")
    return dimensions


def _create_exception(df, idx, table, rule, field, description, timestamp):
    payload = {}
    for col, value in df.loc[idx].items():
        if pd.isna(value):
            payload[col] = None
        elif isinstance(value, float) and not np.isfinite(value):
            payload[col] = str(value)
        else:
            payload[col] = value
    return {
        "ExecutionTimestamp": timestamp, "SourceTable": table,
        "RecordIdentifier": source_id(table, idx), "RuleViolated": rule, "RuleField": field,
        "Severity": "ERROR", "Disposition": "QUARANTINED", "Description": description,
        "RawPayload": json.dumps(payload, default=str, allow_nan=False),
    }


def _validate_table(df, table_name, pk_col, fk_map, dim_tables, other_facts=None, exec_timestamp=None):
    """Return accepted records with original row indexes and one row per violation."""
    _, grain, integer_measures, real_measures = FACTS[table_name]
    categories = [name for name in ("Planned", "SensorName")
                  if name in grain or table_name == "FactSensor" and name == "SensorName"]
    _require_columns(df, table_name, [pk_col, *grain, *integer_measures, *real_measures, *categories])
    timestamp = exec_timestamp or "2024-01-01T00:00:00Z"
    exceptions = []
    accepted = pd.Series(True, index=df.index)
    values = df.copy()

    def flag(mask, rule, message, field=""):
        for idx in df.index[mask]:
            exceptions.append(_create_exception(df, idx, table_name, rule, field, message, timestamp))
        accepted.loc[mask] = False

    for column in (pk_col, *fk_map, *integer_measures, *real_measures):
        series = pd.to_numeric(df[column], errors="coerce")
        values[column] = series
        null = df[column].isna()
        integer = column not in real_measures
        invalid = ~np.isfinite(series) | ((series % 1 != 0) if integer else False)
        null_rule = {"EnergyKWh": "NullEnergyReading", pk_col: "NullPrimaryKey"}.get(column, "NullRequired")
        flag(null, null_rule, f"{column} is required.", column)
        flag(~null & invalid, "InvalidDataType", f"{column} must be finite and have the expected type.", column)

    key = values[pk_col]
    flag(key.notna() & (key <= 0), "InvalidPrimaryKey", f"{pk_col} must be positive.", pk_col)
    flag(key.notna() & key.duplicated(keep=False),
         "DuplicatePrimaryKey", f"All copies of the repeated {pk_col} are quarantined.", pk_col)
    for col, (dimension, dim_key) in fk_map.items():
        series = values[col]
        flag(series.notna() & ~series.isin(dim_tables[dimension][dim_key]),
             "InvalidTimestamp" if col == "DateKey" else "OrphanForeignKey",
             f"{col} is absent from {dimension}.", col)

    for col in [*integer_measures, *[c for c in real_measures if c != "SensorValue"]]:
        flag(values[col] < 0, "NegativeDowntime" if col == "DowntimeMinutes" else "NegativeValue",
             f"{col} must be nonnegative.", col)

    if table_name == "FactProduction":
        p, g, r = (values[c] for c in QUANTITIES[:3])
        flag((p >= 0) & (g > p), "InvalidKPIRange", "GoodUnits exceeds ProducedUnits.")
        flag((p >= 0) & (g >= 0) & (r >= 0) & (g <= p) & (g + r != p),
             "UnitSumMismatch", "GoodUnits plus RejectedUnits differs from ProducedUnits.")
    elif table_name == "FactDowntime":
        shifts = dim_tables["DimShift"].set_index("ShiftKey")["ScheduledMinutes"]
        limit = values["ShiftKey"].map(shifts)
        flag(values["DowntimeMinutes"] > limit, "DowntimeInconsistency",
             "Downtime exceeds the scheduled shift duration.", "DowntimeMinutes")
        values["Planned"] = df["Planned"].replace({"True": 1, "False": 0, "1": 1, "0": 0})
        flag(~values["Planned"].isin([0, 1]), "InvalidCategory", "Planned must be 0 or 1.", "Planned")
    elif table_name == "FactSensor":
        flag(~df["SensorName"].isin(VALID_SENSOR_NAMES), "InvalidCategory",
             "Unrecognized simulated sensor category.", "SensorName")
        if "is_external" in df:
            flag(~df["is_external"].isin([0]), "InvalidCategory",
                 "External rows must be loaded through the AI4I loader.", "is_external")

    if table_name in ("FactDowntime", "FactQuality") and "ReasonCategory" in dim_tables["DimReason"]:
        col = "ReasonKey" if table_name == "FactDowntime" else "DefectReasonKey"
        category = dim_tables["DimReason"].set_index("ReasonKey")["ReasonCategory"]
        matched = values[col].map(category)
        flag(matched.notna() & matched.ne("Downtime" if col == "ReasonKey" else "Defect"),
             "InvalidCategory", "Reason category does not match the fact.", col)
        if table_name == "FactDowntime":
            codes = dim_tables["DimReason"].set_index("ReasonKey")["ReasonCode"]
            planned = values["ReasonKey"].map(codes).eq("Planned_Maintenance")
            flag(values["Planned"].isin([0, 1]) & matched.eq("Downtime") & planned.ne(values["Planned"]),
                 "InconsistentDowntimeReason", "Planned flag disagrees with the reason.", "Planned")

    if table_name != "FactSensor":
        candidates = values.loc[accepted]
        duplicated = candidates.duplicated(grain, keep=False)
        flag(pd.Series(df.index.isin(candidates.index[duplicated]), index=df.index),
             "DuplicateNaturalKey", "Accepted candidates share the same fact grain.")

    if table_name == "FactDowntime":
        candidates = values.loc[accepted]
        total = candidates.groupby(MACHINE_SHIFT)["DowntimeMinutes"].transform("sum")
        idx = candidates.index[total > limit.loc[candidates.index] + 1e-8]
        flag(pd.Series(df.index.isin(idx), index=df.index), "DowntimeShiftTotal",
             "Combined machine downtime exceeds scheduled shift minutes.")

    if table_name == "FactQuality" and other_facts is not None and "FactProduction" in other_facts:
        production = other_facts["FactProduction"].set_index(PRODUCT_GRAIN)["RejectedUnits"]
        candidates = values.loc[accepted]
        grouped = candidates.groupby(PRODUCT_GRAIN)["DefectCount"].sum()
        # A partial breakdown after quarantine cannot be evaluated against the production total.
        incomplete = pd.MultiIndex.from_frame(values.loc[~accepted, PRODUCT_GRAIN])
        expected = production.reindex(grouped.index)
        mismatch = expected.notna() & grouped.ne(expected) & ~grouped.index.isin(incomplete)
        labels = pd.MultiIndex.from_frame(values[PRODUCT_GRAIN])
        flag(accepted & labels.isin(grouped.index[mismatch]), "DefectCountMismatch",
             "Defects at the product/machine/shift grain differ from rejected units.")

    return values.loc[accepted].copy(), exceptions


def run_validation(raw_dir=None, curated_dir=None, injected_faults=None, exec_timestamp=None, *, strict=False):
    """Return (raw rows, rule violations). Write documentation only inside the run output.

    The legacy injected_faults argument remains accepted. Row-level scoring uses the event manifest.
    """
    raw_dir = Path(raw_dir or BASE_DIR / "data" / "raw" / "faulty")
    if raw_dir.name != "faulty" and (raw_dir / "faulty").exists():
        raw_dir = raw_dir / "faulty"
    curated_dir = Path(curated_dir or BASE_DIR / "data" / "curated")
    if raw_dir.resolve() == curated_dir.resolve():
        raise ValueError("The curated output must differ from the source directory")
    dims = _load_dimensions(raw_dir)
    dates = dims["DimDate"]
    timestamp = exec_timestamp or (f"{dates['Date'].max()}T00:00:00Z" if "Date" in dates else None)
    facts = {}
    for table in FACTS:
        path = raw_dir / f"{table}.csv"
        if strict or path.exists():
            facts[table] = pd.read_csv(path)
    if not facts:
        raise ValueError(f"No source fact CSVs found in {raw_dir}")

    accepted = {}
    exceptions = []
    for table, df in facts.items():
        pk, grain, _, _ = FACTS[table]
        fks = {col: (FK_DIMENSIONS[col], DIMENSIONS[FK_DIMENSIONS[col]][0])
               for col in grain if col in FK_DIMENSIONS}
        accepted[table], found = _validate_table(df, table, pk, fks, dims, accepted, timestamp)
        exceptions.extend(found)

    summary = audit_validation(raw_dir, facts, accepted, exceptions)
    curated_dir.mkdir(parents=True, exist_ok=True)
    for table, frame in accepted.items():
        frame.to_csv(curated_dir / f"{table}.csv", index=False)
    for table in dims:
        path = _dimension_path(raw_dir, table)
        (curated_dir / path.name).write_bytes(path.read_bytes())
    register = pd.DataFrame(exceptions, columns=EXCEPTION_COLUMNS)
    register["ExceptionKey"] = range(1, len(register) + 1)
    register.to_csv(curated_dir / "FactDQExceptions.csv", index=False)
    (curated_dir / "validation_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (curated_dir / "validation_report.md").write_text(validation_markdown(summary), encoding="utf-8")
    return summary["raw"], summary["violations"]


if __name__ == "__main__":
    run_validation()


"""Load the UCI AI4I benchmark (DOI 10.24432/C5HS5C, CC BY 4.0)."""

from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from src.config import BASE_DIR

AI4I_NUMERIC_SENSORS = [
    "Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]",
    "Torque [Nm]", "Tool wear [min]",
]
DEFAULT_AI4I = BASE_DIR / "data" / "external" / "ai4i" / "ai4i2020.csv"


def load_ai4i(db_path, csv_path=None):
    """Replace the benchmark snapshot in one transaction, keyed by UDI and sensor."""
    frame = pd.read_csv(csv_path or DEFAULT_AI4I)
    missing = {"UDI", "Product ID", "Type", *AI4I_NUMERIC_SENSORS} - set(frame.columns)
    if missing:
        raise ValueError(f"AI4I: missing required columns {sorted(missing)}")
    ids = pd.to_numeric(frame["UDI"], errors="coerce")
    if (frame.empty or ids.duplicated().any()
            or not (np.isfinite(ids) & (ids > 0) & (ids % 1 == 0)).all()
            or not frame["Type"].isin(["L", "M", "H"]).all()
            or frame["Product ID"].isna().any()):
        raise ValueError("AI4I: expected nonempty source, unique positive UDI and valid type and product IDs")
    sensors = frame[AI4I_NUMERIC_SENSORS].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(sensors).all().all():
        raise ValueError("AI4I: sensor values must be finite numbers")

    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(f"Warehouse not found at {db_path}")
    records = (
        (sensor, float(value), f"AI4I-{kind}-{udi:05d}", udi)
        for udi, kind, measurements in zip(ids.astype(int), frame["Type"], sensors.itertuples(index=False, name=None), strict=True)
        for sensor, value in zip(AI4I_NUMERIC_SENSORS, measurements, strict=True)
    )
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM FactSensor WHERE is_external = 1")
        conn.executemany("""
            INSERT INTO FactSensor (SensorName, SensorValue, external_machine_id, UDI, is_external)
            VALUES (?, ?, ?, ?, 1)
        """, records)
    return len(frame) * len(AI4I_NUMERIC_SENSORS)


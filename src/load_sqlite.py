"""Build a warehouse snapshot transactionally and replace it only after verification."""

from contextlib import closing
import logging
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import pandas as pd

from src.config import BASE_DIR
from src.validate import DIMENSIONS, FACTS

DB_PATH = BASE_DIR / "data" / "factorypulse.db"
LOGGER = logging.getLogger(__name__)

LEGACY_DEFAULTS = {
    "DimShift": {"ScheduledMinutes": 480.0},
    "DimProduct": {"IdealCycleTimeSeconds": 270.0, "IdealCycleTimeMinutes": 4.5},
}


def _load_csv_to_table(conn, table, csv_path):
    frame = pd.read_csv(csv_path, keep_default_na=False, na_values=[""])
    for column, default in LEGACY_DEFAULTS.get(table, {}).items():
        if column not in frame:
            counterpart = "IdealCycleTimeMinutes" if column.endswith("Seconds") else "IdealCycleTimeSeconds"
            if table == "DimProduct" and counterpart in frame:
                scale = 60 if column.endswith("Seconds") else 1 / 60
                frame[column] = pd.to_numeric(frame[counterpart]) * scale
            else:
                frame[column] = default

    schema = conn.execute(f"PRAGMA table_info({table})").fetchall()
    required = {col for _, col, _, notnull, default, pk in schema if pk or notnull and default is None}
    missing = required - set(frame.columns)
    unexpected = set(frame.columns) - {col[1] for col in schema}
    if missing or unexpected:
        raise ValueError(f"{table}: missing columns {sorted(missing)}, unexpected columns {sorted(unexpected)}")
    if frame[list(required)].isna().any().any():
        raise ValueError(f"{table}: a required value is missing")

    cols = list(frame.columns)
    parameters = ", ".join("?" for _ in cols)
    query = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({parameters})"
    records = frame.astype(object).where(frame.notna(), None).itertuples(index=False, name=None)
    try:
        conn.executemany(query, records)
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"{table}: {exc}") from exc
    for _, col, declared, *_ in schema:
        allowed = {"INTEGER": ("integer",), "REAL": ("real", "integer"), "BOOLEAN": ("integer",),
                   "TEXT": ("text",), "DATE": ("text",), "TIME": ("text",)}[declared]
        placeholders = ", ".join("?" for _ in allowed)
        invalid = conn.execute(
            f"SELECT 1 FROM {table} WHERE {col} IS NOT NULL AND typeof({col}) NOT IN ({placeholders}) LIMIT 1",
            allowed,
        ).fetchone()
        if invalid:
            raise ValueError(f"{table}.{col}: values do not match {declared}")
    LOGGER.info("stage=load table=%s rows=%d", table, len(frame))


def _create_schema(conn):
    conn.executescript((BASE_DIR / "sql" / "schema.sql").read_text(encoding="utf-8"))


def load_sqlite(db_path=None, curated_dir=None, raw_dir=None):
    """Load verified CSVs into a temporary database on the destination filesystem."""
    db_path = Path(db_path or DB_PATH)
    curated_dir = Path(curated_dir or BASE_DIR / "data" / "curated")
    raw_dir = Path(raw_dir or BASE_DIR / "data" / "raw" / "faulty")
    dim_dir = raw_dir / "faulty" if (raw_dir / "faulty").exists() else raw_dir
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".warehouse-", dir=db_path.parent) as tmp:
        staged = Path(tmp) / db_path.name
        with closing(sqlite3.connect(staged)) as conn:
            _create_schema(conn)
            with conn:
                for dim in DIMENSIONS:
                    path = dim_dir / f"{dim}.csv"
                    if not path.exists():
                        path = dim_dir.parent / path.name
                    _load_csv_to_table(conn, dim, path)
                for fact in (*FACTS, "FactDQExceptions"):
                    _load_csv_to_table(conn, fact, curated_dir / f"{fact}.csv")
                if conn.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Warehouse contains invalid foreign keys")
        staged.replace(db_path)


if __name__ == "__main__":
    load_sqlite()


"""Run a deterministic full refresh and publish only verified outputs."""

import argparse
from contextlib import ExitStack
from datetime import date, datetime, timedelta
import json
import logging
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src import bi_handoff, generate_reports, inject_faults, load_external_ai4i, load_sqlite, simulate, validate
from src.config import BASE_DIR, DEFAULT_DAYS, DEFAULT_SEED, DEFAULT_START_DATE

LOGGER = logging.getLogger(__name__)
DEFAULT_OUTPUT = "build/factorypulse"


def _publish(entries):
    """Stage on each destination filesystem and roll back if a replacement fails."""
    with ExitStack() as stack:
        prepared = []
        for source, dest in sorted(entries, key=lambda pair: str(pair[1])):
            dest.parent.mkdir(parents=True, exist_ok=True)
            lock = dest.with_name(f".{dest.name}.factorypulse-lock")
            try:
                lock.touch(exist_ok=False)
            except FileExistsError as exc:
                raise ValueError(f"Pipeline output is locked: {dest}") from exc
            stack.callback(lock.unlink)
            temp = Path(stack.enter_context(TemporaryDirectory(prefix=".publish-", dir=dest.parent)))
            staged = temp / "new"
            if source.is_dir():
                shutil.copytree(source, staged)
            else:
                shutil.copyfile(source, staged)
            prepared.append((staged, dest, temp / "previous"))

        published = []
        try:
            for staged, dest, backup in prepared:
                if dest.exists():
                    dest.rename(backup)
                published.append((dest, backup))
                staged.rename(dest)
        except OSError:
            for dest, backup in reversed(published):
                if dest.exists():
                    dest.rename(backup.with_name("discarded"))
                if backup.exists():
                    backup.rename(dest)
            raise


def _output_path(path):
    return (BASE_DIR / path).resolve()


def _validate_targets(targets):
    protected = [BASE_DIR / name for name in (".git", "data", "docs", "reports", "bi_handoff", "src", "tests", "sql")]
    for pos, target in enumerate(targets):
        if any(target.is_relative_to(path) or path.is_relative_to(target) for path in protected):
            raise ValueError(f"Use a run directory outside tracked source and baseline paths: {target}")
        if any(target.is_relative_to(other) or other.is_relative_to(target) for other in targets[:pos]):
            raise ValueError(f"Output paths overlap: {target}")


def run_pipeline(*, seed=DEFAULT_SEED, days=DEFAULT_DAYS, start_date=DEFAULT_START_DATE,
                 output_dir=DEFAULT_OUTPUT, reports_dir=None, bi_dir=None, ai4i_csv=None):
    if not isinstance(seed, int) or seed < 0:
        raise ValueError("--seed must be a nonnegative integer")
    if not isinstance(days, int) or days <= 0:
        raise ValueError("--days must be a positive integer")
    try:
        start = date.fromisoformat(start_date)
        if start.isoformat() != start_date:
            raise ValueError
        end = start + timedelta(days=days - 1)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid --start-date '{start_date}' or date range. Use YYYY-MM-DD.") from exc
    if start.year < 2000 or end.year > 2099:
        raise ValueError("Simulation dates must be between 2000 and 2099")

    target = _output_path(output_dir)
    root = target.parent if target.name == "data" else target
    data = root / "data"
    reports = _output_path(reports_dir) if reports_dir else root / "reports" / "analytics"
    bi = _output_path(bi_dir) if bi_dir else root / "bi_handoff"
    _validate_targets([data, reports, bi])

    if ai4i_csv:
        ai4i_csv = _output_path(ai4i_csv)
        if not ai4i_csv.is_file():
            raise FileNotFoundError(f"AI4I source CSV not found at {ai4i_csv}")

    with TemporaryDirectory(prefix="factorypulse-") as directory:
        stage = Path(directory)
        staged_data = stage / "data"
        raw = staged_data / "raw"
        faulty = raw / "faulty"
        curated = staged_data / "curated"
        db = staged_data / "factorypulse.db"
        staged_reports = stage / "reports"
        staged_bi = stage / "bi_handoff"

        LOGGER.info("stage=simulate seed=%d days=%d start_date=%s", seed, days, start_date)
        simulate.simulate_production(datetime.combine(start, datetime.min.time()), days, seed, staged_data)
        inject_faults.inject_faults(raw, faulty, seed)
        raw_count, violations = validate.run_validation(faulty, curated, strict=True)
        LOGGER.info("stage=validate raw=%d violations=%d", raw_count, violations)
        load_sqlite.load_sqlite(db, curated, curated)
        external = load_external_ai4i.load_ai4i(db, ai4i_csv)
        LOGGER.info("stage=benchmark sensor_rows=%d", external)

        reconciliation = generate_reports.generate_reports(db, staged_reports)
        if reconciliation["status"] != "BALANCED":
            failed = [name for name, row in reconciliation["metrics"].items() if row["Status"] != "BALANCED"]
            raise ValueError(f"Reconciliation UNBALANCED: {', '.join(failed)}")
        exported = bi_handoff.export_handoff(db, staged_bi)
        if exported["FactDQExceptions"]["rows"] != violations:
            raise ValueError("Exception totals differ across validation, warehouse and BI handoff")
        for name in ("validation_summary.json", "validation_report.md"):
            shutil.copyfile(curated / name, staged_reports / name)
        shutil.copyfile(staged_reports / "reconciliation_report.csv", staged_bi / "reconciliation_report.csv")
        shutil.copyfile(curated / "validation_summary.json", staged_bi / "validation_summary.json")
        (staged_reports / "run_manifest.json").write_text(json.dumps({
            "seed": seed, "days": days, "start_date": start_date, "end_date": end.isoformat(),
            "external_sensor_rows": external, "reconciliation": reconciliation["status"],
        }, indent=2) + "\n", encoding="utf-8")

        _publish([
            (raw, data / "raw"), (curated, data / "curated"), (db, data / db.name),
            *((path, reports / path.name) for path in staged_reports.iterdir()),
            *((path, bi / path.name) for path in staged_bi.iterdir()),
        ])
    LOGGER.info("stage=complete database=%s reports=%s bi=%s reconciliation=BALANCED", data / db.name, reports, bi)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the full FactoryPulse 360 data pipeline")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--start-date", default=DEFAULT_START_DATE)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT)
    parser.add_argument("--reports-dir")
    parser.add_argument("--bi-dir")
    parser.add_argument("--ai4i-csv")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        run_pipeline(**vars(args))
    except (ValueError, OSError, sqlite3.Error) as exc:
        LOGGER.error("stage=failed error=%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


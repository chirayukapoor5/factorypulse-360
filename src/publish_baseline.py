"""Check or publish the canonical 30-day portfolio baseline from a successful run."""

import argparse
import csv
import json
from io import StringIO
import math
from pathlib import Path

from src.config import BASE_DIR, DEFAULT_DAYS, DEFAULT_SEED, DEFAULT_START_DATE
from src.bi_handoff import TABLES

START = "<!-- baseline:begin -->"
END = "<!-- baseline:end -->"


def _csv_equal(source_text, target_text):
    def equal(left, right):
        if left == right:
            return True
        # CPU and SQLite builds can differ in the final bits of floating point sums.
        if not any(mark in left + right for mark in ".eE"):
            return False
        try:
            return math.isclose(float(left), float(right), abs_tol=1e-8, rel_tol=0)
        except ValueError:
            return False

    readers = [csv.reader(StringIO(value, newline="")) for value in (source_text, target_text)]
    try:
        return all(
            all(equal(a, b) for a, b in zip(left, right, strict=True))
            for left, right in zip(*readers, strict=True)
        )
    except ValueError:
        return False


def _readme_metrics(dq, kpi):
    return "\n".join([
        START, "",
        "| Verified 30-day baseline | Result |",
        "| --- | ---: |",
        f"| Machine production / good units | {int(kpi['TotalUnits']):,} / {int(kpi['GoodUnits']):,} |",
        f"| OEE / availability / performance / unit yield | {float(kpi['OEE_Pct']):.2f}% / "
        f"{float(kpi['AvailabilityPct']):.2f}% / {float(kpi['PerformancePct']):.2f}% / "
        f"{float(kpi['QualityPct']):.2f}% |",
        f"| Downtime / energy | {float(kpi['DowntimeMinutes']):,.2f} min / "
        f"{float(kpi['TotalEnergyKWh']):,.2f} kWh |",
        f"| Target variance / rejected-unit rate | {int(kpi['TargetVarianceUnits']):+,} / "
        f"{float(kpi['ScrapRatePct']):.2f}% |",
        f"| Fault events / affected source rows | {dq['injected_events']:,} / {dq['affected_records']:,} |",
        f"| Validation violations / unique quarantined rows | {dq['violations']:,} / {dq['quarantined']:,} |",
        f"| Record conservation | {dq['raw']:,} raw = {dq['accepted']:,} accepted + "
        f"{dq['quarantined']:,} quarantined |",
        "| Reconciliation | 4 independent checks balanced |",
        "", END,
    ])


def publish(run, *, check):
    analytics = run / "reports" / "analytics"
    handoff = run / "bi_handoff"
    manifest = json.loads((analytics / "run_manifest.json").read_text(encoding="utf-8"))
    required = {"days": DEFAULT_DAYS, "seed": DEFAULT_SEED, "start_date": DEFAULT_START_DATE,
                "reconciliation": "BALANCED"}
    if any(manifest.get(key) != value for key, value in required.items()):
        raise ValueError(f"Expected a verified canonical run with parameters {required}")
    with (analytics / "reconciliation_report.csv").open(newline="", encoding="utf-8") as stream:
        recon = list(csv.DictReader(stream))
    if (len(recon) != 4 or {r["Metric"] for r in recon} != {"ProducedUnits", "GoodUnits", "DowntimeMinutes", "EnergyKWh"}
            or any(r["Status"] != "BALANCED" or float(r["Variance"]) > float(r["AbsoluteTolerance"]) for r in recon)):
        raise ValueError("Canonical reconciliation did not pass all four checks")
    dq = json.loads((analytics / "validation_summary.json").read_text(encoding="utf-8"))
    with (handoff / "kpi_reference.csv").open(newline="", encoding="utf-8") as stream:
        kpi = next(row for row in csv.DictReader(stream) if row["Scope"] == "Factory")
    sources = {}
    paths = [
        *(Path("data/raw") / f"{table}.csv" for table in TABLES if table != "FactDQExceptions"),
        *(Path("data/raw/faulty") / f"{table}.csv" for table in TABLES if table != "FactDQExceptions"),
        *(Path("data/raw/faulty") / name for name in ("fault_counts.json", "fault_events.json")),
        *(Path("data/curated") / f"{table}.csv" for table in TABLES if table.startswith("Fact")),
        *(Path("bi_handoff") / folder / f"{table}.csv" for table, folder in TABLES.items()),
        *(Path("bi_handoff") / name for name in (
            "kpi_reference.csv", "export_manifest.json", "reconciliation_report.csv", "validation_summary.json"
        )),
        *(Path("reports/analytics") / name for name in (
            "production_summary.csv", "oee_by_line_shift.csv", "downtime_pareto.csv", "energy_intensity.csv",
            "quality_summary.csv", "data_quality_summary.csv", "reconciliation_report.csv",
            "validation_summary.json", "run_manifest.json",
        )),
    ]
    for relative in paths:
        sources[relative] = (run / relative).read_text(encoding="utf-8")
    sources[Path("docs/validation_report.md")] = (analytics / "validation_report.md").read_text(encoding="utf-8")
    readme = (BASE_DIR / "README.md").read_text(encoding="utf-8")
    before, _, remaining = readme.partition(START)
    _, end, after = remaining.partition(END)
    if not end:
        raise ValueError("README baseline markers are missing")
    sources[Path("README.md")] = before + _readme_metrics(dq, kpi) + after

    drift = []
    for relative, expected in sources.items():
        path = BASE_DIR / relative
        if check:
            actual = path.read_text(encoding="utf-8") if path.is_file() else ""
            if actual != expected and (path.suffix != ".csv" or not _csv_equal(actual, expected)):
                drift.append(relative.as_posix())
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8", newline="\n")
    if drift:
        raise ValueError("Canonical artifacts differ: " + ", ".join(drift))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    try:
        publish(args.run, check=args.check)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print("Canonical baseline verified" if args.check else "Canonical baseline published")


if __name__ == "__main__":
    main()


"""Audit definitions shared by validation and canonical baseline publication."""

from collections import Counter
import json


def source_id(table, index):
    """Identify a physical row by its one-based ordinal in the faulty source file."""
    return f"{table}:{index + 1}"


def _match_key(row):
    return row["RecordIdentifier"], row["RuleViolated"], row["RuleField"]


def _scores(expected, detected):
    tp = len(expected & detected)
    fp = len(detected - expected)
    fn = len(expected - detected)

    def ratio(n, d):
        return n / d if d else None

    return {
        "matched": tp, "unlabelled_detections": fp, "missed": fn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
    }


def audit_validation(raw_dir, facts, accepted, exceptions):
    """Check record conservation and score labeled record/rule/field outcomes."""
    manifest = raw_dir / "fault_events.json"
    events = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else None
    detected = {_match_key(row) for row in exceptions}
    if len(detected) != len(exceptions):
        raise ValueError("Duplicate record/rule/field violation in exception register")
    quarantined = {key[0] for key in detected}
    counts = Counter(row["SourceTable"] for row in exceptions)
    tables = {}
    raw_ids = set()
    for table, frame in facts.items():
        ids = {source_id(table, idx) for idx in frame.index}
        raw_ids.update(ids)
        rejected = ids & quarantined
        kept = {source_id(table, idx) for idx in accepted[table].index}
        if kept & rejected or kept | rejected != ids:
            raise ValueError(f"{table}: accepted and quarantined records do not partition source")
        tables[table] = {
            "raw": len(ids), "accepted": len(kept),
            "quarantined": len(rejected), "violations": counts[table],
        }
    if quarantined - raw_ids:
        raise ValueError("Exception register references unknown source records")
    summary = {
        "tables": tables,
        **{col: sum(t[col] for t in tables.values())
           for col in ("raw", "accepted", "quarantined", "violations")},
        "injected_events": None, "affected_records": None,
        "expected_labels": None, "events_with_all_labels_matched": None,
        "scores": None, "by_rule": {},
    }
    if events is None:
        return summary
    event_labels = [{_match_key(label) for label in event["labels"]} for event in events]
    expected = set().union(*event_labels)
    if (len({event["event_id"] for event in events}) != len(events)
            or any(not labels for labels in event_labels)
            or {key[0] for key in expected} - raw_ids):
        raise ValueError("Fault manifest contains duplicate event IDs, empty labels, or unknown records")
    summary.update(
        injected_events=len(events),
        affected_records=len({key[0] for key in expected}),
        expected_labels=len(expected),
        events_with_all_labels_matched=sum(labels <= detected for labels in event_labels),
        scores=_scores(expected, detected),
    )
    for rule in sorted({key[1] for key in expected | detected}):
        target = {key for key in expected if key[1] == rule}
        actual = {key for key in detected if key[1] == rule}
        summary["by_rule"][rule] = {
            "expected": len(target), "detected": len(actual), **_scores(target, actual),
        }
    return summary


def validation_markdown(summary):
    def number(value):
        return "N/A" if value is None else f"{value:,}"

    def percent(value):
        return "N/A" if value is None else f"{value:.2%}"

    scores = summary["scores"] or {}
    lines = [
        "# Validation report", "",
        "| Measure | Count |", "| --- | ---: |",
    ]
    for label, key in [
        ("Injected fault events", "injected_events"),
        ("Source records affected by injections", "affected_records"),
        ("Expected record/rule/field labels", "expected_labels"),
        ("Events with every label matched", "events_with_all_labels_matched"),
        ("Detected rule violations", "violations"),
        ("Unique quarantined records", "quarantined"),
        ("Raw fact records after injection", "raw"),
        ("Accepted fact records", "accepted"),
    ]:
        lines.append(f"| {label} | {number(summary[key])} |")
    lines += [
        "", "Raw fact records equal accepted plus unique quarantined records for every source table.",
        "The external AI4I benchmark enters through a separate loader.",
        "", "| Fact | Raw | Accepted | Quarantined | Violations |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for table, row in summary["tables"].items():
        lines.append(f"| {table} | {row['raw']} | {row['accepted']} | {row['quarantined']} | {row['violations']} |")
    lines += [
        "", "## Injection-label agreement", "",
        f"Precision **{percent(scores.get('precision'))}**, recall **{percent(scores.get('recall'))}**, "
        f"F1 **{percent(scores.get('f1'))}**.", "",
        "Labels match on physical source record, rule and field. A duplicate-key event labels the copy "
        "and original because both violate uniqueness. Matched, unlabelled and missed detections are "
        "relative to the injection manifest. A valid secondary finding can be unlabelled, so this is "
        "a measure of agreement with injected labels. N/A denotes an undefined ratio.", "",
        "| Rule | Expected | Detected | Matched | Unlabelled | Missed | Precision | Recall | F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for rule, row in summary["by_rule"].items():
        counts = " | ".join(str(row[key]) for key in
                            ("expected", "detected", "matched", "unlabelled_detections", "missed"))
        ratios = " | ".join(percent(row[key]) for key in ("precision", "recall", "f1"))
        lines.append(f"| {rule} | {counts} | {ratios} |")
    return "\n".join(lines) + "\n"


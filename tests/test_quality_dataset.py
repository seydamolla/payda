"""Small synthetic regression set. No teacher or model data."""
import json
from collections import Counter
from pathlib import Path

from backend.quality.validator import validate


def evaluate(with_breakdown=False):
    records = json.loads((Path(__file__).parents[1] / "examples/quality_dataset.json").read_text("utf8"))
    stats = Counter(false_blocks=0, missed=0, wrong_severity=0)
    by_subject = {}
    by_kind = {}
    by_field = {}

    def bucket(table, key):
        return table.setdefault(key, Counter(clean=0, mutations=0, false_blocks=0, missed=0, wrong_severity=0))

    for row in records:
        en = row["subject"] == "İngilizce"
        semantic = row["kind"] == "negation"
        target = "REVIEW" if semantic else "BLOCKED"
        source = row["text"]
        for supported in [False, True]:
            ctx = dict(sources={"p1": source}, language="en" if en else "tr",
                       protected=[] if semantic else [row["before"]], goal="Bilgiyi bulma",
                       supports=["wide_spacing", "steps"] if supported else [])
            question = dict(id="q1", source_id="p1", prompt=row["prompt"], skill=ctx["goal"])
            if supported:
                question["hint"] = "Read again." if en else "Metne tekrar bak."
            activity = dict(title=row["subject"], subject=row["subject"],
                            instruction=("1. Oku. 2. Yanıtla." if supported else "Soruyu yanıtla."),
                            adapted_text=source, questions=[question], answers={"q1": row["answer"]})
            clean = validate(activity, ctx)
            false_block = clean.status == "BLOCKED"
            bad = validate(activity | {"adapted_text": source.replace(row["before"], row["after"])}, ctx)
            findings = [i for i in bad.issues if i not in clean.issues]
            missed = not findings
            wrong_sev = bad.status != target
            stats["clean"] += 1
            stats["false_blocks"] += false_block
            stats[row["kind"]] += 1
            stats["missed"] += missed
            stats["wrong_severity"] += wrong_sev
            for b in (bucket(by_subject, row["subject"]), bucket(by_kind, row["kind"]), bucket(by_field, "adapted_text")):
                b["clean"] += 1
                b["mutations"] += 1
                b["false_blocks"] += false_block
                b["missed"] += missed
                b["wrong_severity"] += wrong_sev
    if with_breakdown:
        return {
            "summary": dict(stats),
            "by_subject": {k: dict(v) for k, v in sorted(by_subject.items())},
            "by_kind": {k: dict(v) for k, v in sorted(by_kind.items())},
            "by_field": {k: dict(v) for k, v in sorted(by_field.items())},
        }
    return dict(stats)


def test_mutations():
    report = evaluate(with_breakdown=True)
    result = report["summary"]
    assert result["clean"] == 36
    assert result["missed"] == result["false_blocks"] == result["wrong_severity"] == 0, result
    assert sum(b["mutations"] for b in report["by_subject"].values()) == 36
    assert sum(b["mutations"] for b in report["by_kind"].values()) == 36
    assert report["by_field"]["adapted_text"]["mutations"] == 36


if __name__ == "__main__":
    report = evaluate(with_breakdown=True)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    result = report["summary"]
    for metric in ("false_blocks", "missed"):
        print(metric, f"{result[metric] / result['clean']:.1%}")

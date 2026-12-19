"""Small synthetic regression set. No teacher or model data."""
import json
from collections import Counter
from pathlib import Path

from backend.quality.validator import validate


def evaluate():
    records = json.loads((Path(__file__).parents[1] / "examples/quality_dataset.json").read_text("utf8"))
    stats = Counter(false_blocks=0, missed=0, wrong_severity=0)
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
            stats["clean"] += 1
            stats["false_blocks"] += clean.status == "BLOCKED"
            bad = validate(activity | {"adapted_text": source.replace(row["before"], row["after"])}, ctx)
            findings = [i for i in bad.issues if i not in clean.issues]
            stats[row["kind"]] += 1
            stats["missed"] += not findings
            stats["wrong_severity"] += bad.status != target
    return dict(stats)


def test_mutations():
    result = evaluate()
    assert result["clean"] == 36
    assert result["missed"] == result["false_blocks"] == result["wrong_severity"] == 0, result


if __name__ == "__main__":
    result = evaluate()
    print(result)
    for metric in ("false_blocks", "missed"):
        print(metric, f"{result[metric] / result['clean']:.1%}")

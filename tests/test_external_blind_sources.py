"""External CC BY-SA 4.0 blind-subject sources completing the 20x2 = 40 corpus."""
from __future__ import annotations

import json
import re
from copy import deepcopy
from pathlib import Path

from backend.output.board_generator import board_pdf, board_slides
from backend.output.layout import Layout
from backend.output.v4 import package_summary, student_package, teacher_key_pdf
from backend.quality.adapter import validate_variants
from backend.quality.validator import validate

ROOT = Path(__file__).parents[1]
EVAL_V2 = ROOT / "examples" / "eval_v2.json"
EXTERNAL = ROOT / "examples" / "external_blind_sources.json"


def _load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _apply_mutation(activity: dict, mut: dict) -> dict:
    item = deepcopy(activity)
    field = mut["field"]
    if field in ("title", "instruction", "adapted_text"):
        item[field] = item[field].replace(mut["before"], mut["after"])
    elif field in ("prompt", "hint"):
        for q in item["questions"]:
            if q["id"] == mut.get("target", "q1"):
                q[field] = (q.get(field) or "").replace(mut["before"], mut["after"])
    elif field == "answer":
        qid = mut.get("target", "q1")
        item["answers"][qid] = item["answers"][qid].replace(mut["before"], mut["after"])
    else:
        raise AssertionError(f"Unknown mutation field: {field}")
    return item


def _to_v4_job(row: dict) -> tuple[dict, dict, dict]:
    ctx = {
        "sources": row["sources"],
        "goal": row["goal"],
        "concepts": row.get("concepts", []),
        "protected": row.get("protected", []),
        "language": row["language"],
    }
    std = row["variants"]["standard"]
    gui = row["variants"]["guided"]
    job = {
        "job_id": f"j_{row['id']}",
        "rev": 1,
        "status": "REVIEW",
        "findings": [],
        "variants": [
            {
                "id": "standard",
                "title": std["title"],
                "subject": std["subject"],
                "instruction": std["instruction"],
                "adapted_text": std["adapted_text"],
                "items": [
                    {
                        "family_id": q["id"],
                        "source_refs": [q["source_id"]],
                        "prompt": q["prompt"],
                        "skill": q["skill"],
                        "hint": q.get("hint"),
                        "kind": q.get("kind", "short"),
                    }
                    for q in std["questions"]
                ],
            },
            {
                "id": "guided",
                "title": gui["title"],
                "subject": gui["subject"],
                "instruction": gui["instruction"],
                "adapted_text": gui["adapted_text"],
                "items": [
                    {
                        "family_id": q["id"],
                        "source_refs": [q["source_id"]],
                        "prompt": q["prompt"],
                        "skill": q["skill"],
                        "hint": q.get("hint"),
                        "kind": q.get("kind", "short"),
                    }
                    for q in gui["questions"]
                ],
            },
        ],
        "teacher_keys": {q["id"]: std["answers"][q["id"]] for q in std["questions"]},
    }
    header = {"title": std["title"], "subject": std["subject"], "instruction": std["instruction"],
              "adapted_text": std["adapted_text"]}
    return job, ctx, header


def test_combined_corpus_is_20_sources_40_activities_8_subjects():
    base = _load(EVAL_V2)
    ext = _load(EXTERNAL)
    assert len(base) == 18
    assert len(ext) == 2
    combined = base + ext
    assert len(combined) == 20
    total_activities = sum(len(row["variants"]) for row in combined)
    assert total_activities == 40
    subjects = {row["subject"] for row in combined}
    assert len(subjects) == 8
    assert {"Fen Bilimleri", "Coğrafya"}.issubset(subjects)


def test_external_sources_have_license_metadata_and_no_pii():
    ext = _load(EXTERNAL)
    for row in ext:
        assert row["license"] == "CC BY-SA 4.0"
        assert row["source_url"].startswith("https://tr.wikipedia.org/wiki/")
        assert row["attribution"]
        text = " ".join(row["sources"].values())
        assert not re.search(r"[1-9]\d{10}", text)
        assert not re.search(r"0?5\d{2}[\s-]?\d{3}", text)
        assert "@" not in text


def test_external_sources_clean_and_mutations():
    ext = _load(EXTERNAL)
    for row in ext:
        ctx = {
            "sources": row["sources"],
            "goal": row["goal"],
            "concepts": row.get("concepts", []),
            "protected": row.get("protected", []),
            "language": row["language"],
        }
        for vname, act in row["variants"].items():
            rep = validate(act, ctx)
            assert rep.status != "BLOCKED", (row["id"], vname, rep.issues)
        assert len(row["mutations"]) >= 4
        for mut in row["mutations"]:
            vname = mut["variant"]
            base_act = row["variants"][vname]
            mut_act = _apply_mutation(base_act, mut)
            rep = validate(mut_act, ctx)
            assert rep.status == mut["expected"], (row["id"], vname, mut["kind"], rep.issues)


def test_external_sources_full_v4_pipeline():
    ext = _load(EXTERNAL)
    for row in ext:
        job, ctx, header = _to_v4_job(row)
        result = validate_variants(job, ctx)
        assert result["status"] == "REVIEW", (row["id"], result["findings"])
        assert not any(f["severity"] == "BLOCKED" for f in result["findings"])

        plan = [{"variant_id": "standard", "copies": 1}, {"variant_id": "guided", "copies": 1}]
        layouts = {"standard": Layout(), "guided": Layout.from_supports(["wide_spacing"])}
        summary = package_summary(job, plan, header=header, layouts=layouts, duplex=False)
        assert summary["total_pages"] >= 2
        student_bytes = student_package(job, plan, header=header, layouts=layouts, preview=False)
        assert student_bytes.startswith(b"%PDF")

        key_job = deepcopy(job)
        key_job["teacher_keys"] = {"q1": row["v4_rubric"]}
        key_bytes = teacher_key_pdf(key_job, header=header, preview=False)
        assert key_bytes.startswith(b"%PDF")

        slides = board_slides(job, variant_id="standard", header=header)
        assert slides
        board_bytes = board_pdf(slides, preview=False)
        assert board_bytes.startswith(b"%PDF")

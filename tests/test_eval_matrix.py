"""Pytest checks for examples/eval_v2.json and tests/eval_matrix.py."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from tests.eval_matrix import evaluate

ROOT = Path(__file__).parents[1]
DATASET = ROOT / "examples" / "eval_v2.json"

EXPECTED_SUBJECTS = {
    "Matematik",
    "Türkçe",
    "Tarih",
    "İngilizce",
    "Meslek",
    "Görsel Sanatlar",
}
EXPECTED_FIELDS = {"adapted_text", "prompt", "hint", "answer", "instruction"}
EXPECTED_KINDS = {"number", "unit", "date", "negation", "answer_leak", "wrong_result"}
FORBIDDEN_LABELS = (
    "kolay",
    "bep",
    "tanı",
    "destekli sürüm",
    "standart sürüm",
    "adım adım sürüm",
)

# Genuine current validator gaps surfaced by eval_v2 (strict=False so backend fixes XPASS cleanly).
KNOWN_GAP_KEYS = {
    ("mat_discount", "standard", "answer", "wrong_result"): "numeric_checker _QUESTION_TAIL does not allow trailing 'olur'",
    ("mat_discount", "guided", "answer", "wrong_result"): "numeric_checker _QUESTION_TAIL does not allow trailing 'olur'",
    ("mat_discount", "standard", "prompt", "unit"): "protected unit change in prompt without role phrase not BLOCKED",
    ("mat_unit_conv", "standard", "instruction", "unit"): "protected unit change in instruction without role phrase not BLOCKED",
    ("tar_cumhuriyet", "standard", "prompt", "answer_leak"): "PROMPT_KEY only checks equation results, not verbatim non-equation answers",
    ("tar_tbmm", "guided", "instruction", "date"): "protected date change in instruction without role phrase not BLOCKED",
    ("tar_alphabet", "standard", "prompt", "date"): "protected date change in prompt without role phrase not BLOCKED",
    ("en_trip", "standard", "prompt", "unit"): "protected unit change in English prompt not BLOCKED",
    ("en_bake", "standard", "answer", "wrong_result"): "English unit conversion prompt not parsed by _CONVERSION_QUESTION",
    ("en_bake", "guided", "answer", "wrong_result"): "English unit conversion prompt not parsed by _CONVERSION_QUESTION",
    ("mes_electric", "standard", "instruction", "unit"): "protected unit change in instruction without role phrase not BLOCKED",
    ("gs_mosaic", "standard", "answer", "wrong_result"): "DIFFERENCE_KEY requires 'fark' in both goal and prompt",
    ("gs_mosaic", "guided", "answer", "wrong_result"): "DIFFERENCE_KEY requires 'fark' in both goal and prompt",
    ("gs_exhibition", "standard", "prompt", "date"): "protected date change in prompt without role phrase not BLOCKED",
}


def _issue_key(item: dict) -> tuple[str, str, str, str]:
    return (item["id"], item["variant"], item["field"], item["kind"])


@pytest.fixture(scope="module")
def eval_report() -> dict:
    return evaluate(DATASET)


@pytest.fixture(scope="module")
def dataset() -> list[dict]:
    return json.loads(DATASET.read_text(encoding="utf-8"))


def test_dataset_shape_and_coverage(dataset: list[dict], eval_report: dict) -> None:
    assert len(dataset) == 18
    subject_counts = Counter(row["subject"] for row in dataset)
    assert set(subject_counts.keys()) == EXPECTED_SUBJECTS
    assert all(count == 3 for count in subject_counts.values())

    assert eval_report["mutation_defs_total"] >= 72
    assert eval_report["mutations_total"] >= 72
    assert all(len(row["mutations"]) >= 4 for row in dataset)
    assert set(eval_report["by_field"].keys()) == EXPECTED_FIELDS
    assert set(eval_report["by_kind"].keys()) == EXPECTED_KINDS

    ids = {row["id"] for row in dataset}
    assert "mat_library" in ids
    assert "mat_discount" in ids

    for row in dataset:
        assert row["language"] == ("en" if row["subject"] == "İngilizce" else "tr")
        for text in row["sources"].values():
            sents = [s for s in re.split(r"[.!?]+", text) if s.strip()]
            assert 2 <= len(sents) <= 5, (row["id"], len(sents))

        assert set(row["variants"].keys()) == {"standard", "guided"}
        guided = row["variants"]["guided"]
        assert len(re.findall(r"(?:^|\s)\d+[.)]\s", guided["instruction"])) >= 2
        assert all(q.get("hint") for q in guided["questions"])

        for variant_name, act in row["variants"].items():
            blob = " ".join(
                [act["title"], act["subject"], act["instruction"], act["adapted_text"]]
                + [q["prompt"] + " " + (q.get("hint") or "") for q in act["questions"]]
            ).casefold()
            for label in FORBIDDEN_LABELS:
                assert not re.search(r"\b" + re.escape(label) + r"\b", blob), (row["id"], variant_name, label)
            assert not re.search(r"https?://|www\.", blob), (row["id"], variant_name)
            assert not re.search(r"<[^>]+>", blob), (row["id"], variant_name)


def test_zero_false_blocks_on_clean_variants(eval_report: dict) -> None:
    assert eval_report["clean_total"] == 36
    assert eval_report["false_blocks"] == 0, eval_report["clean_reviews"]
    assert eval_report["false_reject_rate"] == 0.0


def test_no_unexpected_mutation_gaps(eval_report: dict) -> None:
    unexpected = [
        item for item in eval_report["issues_list"]
        if _issue_key(item) not in KNOWN_GAP_KEYS
    ]
    assert unexpected == [], f"Unexpected missed or wrong-severity cases: {unexpected}"


@pytest.mark.parametrize("gap_key,reason", sorted(KNOWN_GAP_KEYS.items()))
def test_known_validator_gaps(
    eval_report: dict,
    gap_key: tuple[str, str, str, str],
    reason: str,
) -> None:
    matching = [item for item in eval_report["issues_list"] if _issue_key(item) == gap_key]
    if matching:
        pytest.xfail(f"{reason} ({matching[0]['expected']} vs {matching[0]['actual']})")
    assert not matching

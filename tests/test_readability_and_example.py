"""Tests for readability.reading_ease() and examples/percentage_misconceptions.json."""
from __future__ import annotations

import json
import re
from fractions import Fraction
from pathlib import Path

from tests.lesson_fixture import example
from backend import tutor
from backend.quality.models import Activity, Context
from backend.quality.readability import analyze, reading_ease
from backend.quality.safety_checker import safety_issues

ROOT = Path(__file__).parents[1]
EXAMPLE_PATH = ROOT / "examples" / "percentage_misconceptions.json"


def test_reading_ease_matches_analyze_on_normal_prose():
    text = (
        "Ali her sabah okula gider. Sınıfta arkadaşlarıyla kitap okur. "
        "Öğretmen yeni konuyu kısa cümlelerle anlatır."
    )
    info = analyze(text)
    assert info["score"] is not None
    assert reading_ease(text) == float(info["score"])
    assert isinstance(reading_ease(text), float)


def test_reading_ease_on_short_single_sentence_and_plain_vs_initial():
    # Single sentence: analyze() sets score=None (< 10 words), while reading_ease()
    # still returns a numeric score computed from analyze() (note: volatile on short text).
    short = "Ali eve gider."
    assert analyze(short)["score"] is None
    short_score = reading_ease(short)
    assert isinstance(short_score, float)
    assert short_score == 110.64

    very_short = "Kısa cümle."
    very_short_score = reading_ease(very_short)
    assert isinstance(very_short_score, float)
    assert very_short_score != short_score  # volatile on short inputs

    assert reading_ease("") == 0.0

    # Plain twin should score as easier to read than initial prompt.
    data = json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))
    lesson = data["lesson"]
    assert reading_ease(lesson["plain"]["prompt"]) > reading_ease(lesson["initial"]["prompt"])


def test_percentage_misconceptions_math_and_contract():
    data = json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))
    lesson = data["lesson"]
    misconceptions = lesson["misconceptions"]

    assert set(misconceptions) == {"Y1", "Y2", "Y3"}
    for tag, entry in misconceptions.items():
        assert set(entry) == {"ad", "note"}, tag
        assert 1 <= len(entry["ad"]) <= 180
        assert 4 <= len(entry["note"]) <= 520

    # Hand-verified Fraction math for every question.
    def seq_price(base: int, pct: int) -> Fraction:
        after_raise = Fraction(base) * (1 + Fraction(pct, 100))
        return after_raise * (1 - Fraction(pct, 100))

    assert seq_price(100, 20) == 96
    assert seq_price(40, 50) == 30
    assert seq_price(200, 10) == 198
    # Probe distractor derivations on current main (40 TL +/- %50):
    assert Fraction(40) * (1 - Fraction(50, 100)) == 20  # Y2: skipped raise
    assert Fraction(40) * Fraction(150, 100) * Fraction(50, 100) * Fraction(50, 100) == 15  # Y3: halved twice

    # Check wrong_tags on every question.
    for qname in ("initial", "plain", "probe", "transfer"):
        q = lesson[qname]
        assert len(q["wrong"]) == 2
        assert len(q["wrong_tags"]) == 2
        assert len(set(q["wrong_tags"])) == 2
        for tag in q["wrong_tags"]:
            assert tag in misconceptions

    assert lesson["initial"]["wrong"] == ["100 TL", "80 TL"]
    assert lesson["initial"]["wrong_tags"] == ["Y1", "Y2"]
    assert lesson["plain"] == example().plain.model_dump()
    assert lesson["plain"]["correct"] == lesson["initial"]["correct"] == "96 TL"
    assert lesson["plain"]["wrong"] == lesson["initial"]["wrong"]
    assert lesson["plain"]["wrong_tags"] == ["Y1", "Y2"]
    assert lesson["probe"]["correct"] == "30 TL"
    assert lesson["probe"]["wrong"] == ["20 TL", "15 TL"]
    assert lesson["probe"]["wrong_tags"] == ["Y2", "Y3"]

    # Reading support must not leak any question's answer.
    reading = lesson["reading"]
    for forbidden in ("198", "96", "45", "30", "220", "120", "90"):
        assert not re.search(r"(?<!\d)" + forbidden + r"(?!\d)", reading), forbidden

    # Safety check on reading support and misconceptions.
    ctx = Context(sources={"s": "Ders etkinliği"}, goal="Öğrenme")
    for text in [reading, *[v["ad"] + " " + v["note"] for v in misconceptions.values()]]:
        act = Activity(
            title="PAYDA", subject="Matematik", instruction="İncele", adapted_text=text,
            questions=[{"id": "q", "prompt": "Ne öğrendin?", "source_id": "s", "skill": "Yüzde"}],
            answers={},
        )
        assert not any(i.severity == "BLOCKED" for i in safety_issues(act, ctx)), text

    # Backward compatibility: stripping optional new fields passes current tutor.Lesson & check_lesson.
    legacy = {
        "skill": lesson["skill"],
        "foundation": lesson["foundation"],
        "strategy": lesson["strategy"],
    }
    for qname in ("initial", "probe", "transfer"):
        q = lesson[qname]
        legacy[qname] = {k: q[k] for k in ("prompt", "correct", "wrong", "explanation")}
    parsed = tutor.Lesson.model_validate(legacy)
    tutor.check_lesson(parsed)

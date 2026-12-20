"""Regression checks for the findings visible on PAYDA PR 4."""
import traceback
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from tests.lesson_fixture import example
from backend import learning, tutor
from backend.ai.content_generator import _excerpt, _unsupported_blocks
from backend.tests.test_ai_engine import _mock_cloud_client
from backend.ai.cloud_client import CloudResponseError
from backend.ai.schemas import SourceBlockInput
from backend.ai.source_tools import select_blocks, split_source


def block(text, key="src"):
    return SourceBlockInput(id=key, source_id="lesson", text=text, teacher_confirmed=True)


def test_long_document_with_blank_block_keeps_actual_id(monkeypatch):
    client = Mock()
    selected = select_blocks(client, [block("   ", "empty"),
        block("Yağmur başladı. " * 420 + "Son kıyı bilgisi.")], "kıyı")
    assert [b.id for b in selected] == ["src"]
    assert "Son kıyı bilgisi." in selected[0].text
    assert not client.mock_calls
    with pytest.raises(ValueError, match="dolu"):
        select_blocks(client, [block(" ")], "kıyı")


@pytest.mark.parametrize("raw", ['{"prompt":123,"private-material":"private-material"}',
                                 '{"prompt": "private-material"'])
def test_response_errors_do_not_carry_private_input(raw):
    with _mock_cloud_client([raw]) as client:
        with pytest.raises(CloudResponseError) as error:
            client.generate_structured(model="mock-groq", response_model=tutor._PlainPrompt, prompt="test")
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert "private-material" not in "".join(traceback.format_exception(error.value))
    assert not hasattr(error.value, "invalid_object")


def test_excerpt_is_contiguous_and_has_word_boundaries():
    text = "Başlangıç " * 56 + "Dinamometre kuvvet ölçer " + "devamındaki " * 65
    item = SimpleNamespace(prompt="Kuvvet nasıl ölçülür?", teacher_answer="Dinamometre")
    quote = _excerpt(item, text)
    assert "Dinamometre kuvvet" in quote and 0 < len(quote) <= 280
    assert f" {quote} " in f" {text} "


@pytest.mark.parametrize("formula,accepted", [
    ("12 × 3 = 36", True), ("12*3=36.", True), ("12 + 3 = 15", False),
    ("12 × 3 = 35", False), ("12 km ileride 3 durak var.", False),
    ("12" + " " * 280 + "× 3 = 36", False), ("412 × 3 = 36", False), ("12 × 3 = 360", False),
])
def test_numbers_alone_do_not_prove_a_source(formula, accepted):
    item = SimpleNamespace(prompt="Hesaplayınız: 12 × 3 = ?", teacher_answer="36",
                           source_block_ids=["src"])
    assert (not _unsupported_blocks(item, {"src": block(formula)})) is accepted
    if accepted:
        assert _excerpt(item, formula) == formula


@pytest.mark.parametrize("length", [180, 181, 200])
def test_goal_and_published_skill_have_same_limit(length):
    draft = learning.Draft(source="Kaynak", goal="a" * length)
    lesson = example().model_dump()
    lesson["skill"] = draft.goal
    assert tutor.Lesson.model_validate(lesson).skill == draft.goal
    with pytest.raises(ValidationError):
        tutor.Lesson.model_validate(dict(lesson, skill="a" * 201))


def test_ambiguous_quotes_require_an_explicit_block():
    sentence = "Kuvvet dinamometreyle ölçülür."
    source = f"Metinde {sentence} {sentence} {sentence}"
    blocks = split_source(source)
    question = tutor._EvidenceQuestion(prompt="Kuvvet hangi araçla ölçülür?", correct="Dinamometre",
        wrong=["Termometre", "Kronometre"], explanation=sentence, evidence=sentence)
    with pytest.raises(ValueError, match="evidence"):
        tutor._ground(question, blocks, source)
    assert tutor._ground(question, blocks[:2], source).source_refs[0].block_id == "B2"
    question.evidence = "B3"
    assert tutor._ground(question, blocks, source).source_refs[0].block_id == "B3"

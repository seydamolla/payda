"""Regression tests for source use, repetition, and option-specific guidance."""

from collections import deque
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select

from backend import tutor, learning
from backend.ai.model_manager import generation_model
from backend.ai.ollama_client import OllamaError, OllamaClient
from backend.ai.prompt_engine import PromptEngine, format_source_blocks
from backend.ai.schemas import SourceBlockInput
from backend.ai.source_tools import source_context
from backend.database import Base


def _raw():
    lesson = tutor.example()
    data = lesson.model_dump(exclude={"reading", "plain", "misconceptions"})
    for name, evidence in zip(
        ("initial", "probe", "transfer"), ("100 TL", "40 TL", "200 TL")
    ):
        data[name].pop("wrong_tags")
        data[name]["evidence"] = evidence
    return tutor._SourcedDraft.model_validate(data)


def test_changed_source_invalidates_the_previous_draft(monkeypatch):
    monkeypatch.setattr(tutor, "_recent_sets", deque())
    raw = _raw()
    tutor._validate_generation(raw, "100 TL, 40 TL, 200 TL")
    with pytest.raises(ValueError, match="evidence"):
        tutor._validate_generation(raw, "100 TL, 40 TL, 310 TL")


def test_empty_source_cannot_call_model_or_example(monkeypatch):
    for name in ("OllamaClient", "example"):
        monkeypatch.setattr(tutor, name, lambda: pytest.fail("unexpected fallback"))
    with pytest.raises(HTTPException) as error:
        tutor.generate("   ", "Okuduğunu yorumla")
    assert error.value.status_code == 422


def test_repeating_or_reordering_an_accepted_set_requires_new_questions(monkeypatch):
    raw = _raw()
    monkeypatch.setattr(tutor, "_recent_sets", deque([tutor._signature(raw)]))
    raw.probe, raw.transfer = raw.transfer, raw.probe
    with pytest.raises(ValueError, match="tekrarlama"):
        tutor._validate_generation(raw, "100 TL, 40 TL, 200 TL")


def test_identical_source_text_does_not_select_canned_material(monkeypatch):
    monkeypatch.setattr(tutor, "_recent_sets", deque())
    raw = _raw()
    with pytest.raises(ValueError, match="kopyalama"):
        tutor._validate_generation(raw, raw.initial.prompt + " 100 TL, 40 TL, 200 TL")


def test_roles_have_one_model_policy(monkeypatch):
    monkeypatch.delenv("PAYDA_MODEL", raising=False)
    with pytest.raises(OllamaError):
        generation_model(["qwen3-embedding:0.6b", "qwen2.5-coder:7b"])
    assert (
        generation_model(["llama3.2:latest", "qwen3:4b-instruct"])
        == "qwen3:4b-instruct"
    )
    monkeypatch.setenv("PAYDA_MODEL", "llama3.2:latest")
    assert tutor._local_model(Mock()) == generation_model([]) == "llama3.2:latest"


def test_rank_preserves_source_on_success_and_failure(monkeypatch):
    client = Mock()
    monkeypatch.setenv("PAYDA_EMBED_MODEL", "embedding")
    client.list_model_names.return_value = ["embedding"]
    source = "Kuşlar göç eder. Buz erir."
    client.embed.return_value = [[0, 1], [1, 0], [0, 1]]
    context = source_context(client, source, "ısı")
    assert context["kaynak"] == source
    assert context["ilgili_bölümler"][0] == "Buz erir."
    client.embed.side_effect = OllamaError("offline")
    assert source_context(client, source, "ısı")["kaynak"] == source


def test_no_prompt_schema_duplication_or_silent_source_cut():
    text = "Kısa metin. " * 180 + "Son bilgi."
    block = SourceBlockInput(id="a", source_id="s", text=text)
    prompt = PromptEngine().build_concept_extraction_prompt(
        subject="Fen", grade_level=6, output_language="tr", blocks=[block]
    )
    assert text in prompt and "$defs" not in prompt and "JSON Şeması" not in prompt
    with pytest.raises(ValueError):
        format_source_blocks([block], max_total_chars=100)


def test_local_context_and_truncated_response(monkeypatch):
    with OllamaClient() as client:
        call = Mock(return_value={"response": "{}", "done_reason": "length"})
        monkeypatch.setattr(client, "_request", call)
        with pytest.raises(OllamaError):
            client.generate(model="test", prompt="a" * 5500)
        assert call.call_args.kwargs["json_body"]["options"]["num_ctx"] == 8192


def test_two_misconceptions_select_different_hints_without_teacher_notes():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    lesson = tutor.example()
    expected = ["İkinci işlemin tabanına bak.", "İlk işlemde neyin değiştiğini bul."]
    for tag, hint in zip(lesson.initial.wrong_tags, expected):
        lesson.misconceptions[tag].hint = hint
    tutor.check_lesson(lesson)
    with engine.begin() as conn:
        for i in (0, 1):
            result = learning.begin(conn, lesson)
            state = conn.scalar(
                select(learning.attempts.c.state).where(
                    learning.attempts.c.id == learning.digest(result["id"])
                )
            )
            for step, answer in (
                ("initial", lesson.initial.wrong[i]),
                ("plain", lesson.plain.correct),
            ):
                options = state["questions"][step]["public"]["options"]
                feedback = learning.advance(
                    state,
                    learning.Reply(
                        step=step, choice=options.index(answer), confidence="sure"
                    ),
                )
            assert feedback["route"] == "reading"
            assert feedback["support"] == expected[i] + " " + lesson.reading
            assert all(
                m.note not in feedback["support"]
                for m in lesson.misconceptions.values()
            )


def test_option_hint_must_not_leak_transfer_key():
    lesson = tutor.example()
    lesson.misconceptions["Y1"].hint = "İşlemde 198 TL kullan."
    with pytest.raises(HTTPException, match="İpucu"):
        tutor.check_lesson(lesson)
    tutor.check_lesson(lesson, discard_unsafe_hints=True)
    assert lesson.misconceptions["Y1"].hint is None


def test_model_without_source_cannot_assign_first_block_to_a_concept():
    from backend.ai.concept_extractor import ConceptExtractor
    from backend.ai.schemas import ConceptExtractionResult
    from backend.tests.test_ai_engine import _sample_concept_json

    data = ConceptExtractionResult.model_validate_json(_sample_concept_json("a"))
    data.concepts[0].source_block_ids = []
    retry = Mock()
    retry.run_with_repair.return_value = (data, None, ["eksik kaynak"])
    extractor = ConceptExtractor(client=Mock(), retry_manager=retry)
    assert extractor._validate_extraction(data, {"a"})
    result, _, _ = extractor.extract(
        model="test",
        subject="Fen",
        grade_level=6,
        source_blocks=[
            SourceBlockInput(id="a", source_id="s", text="Kuşlar göç eder.")
        ],
    )
    assert result is None or all(c.source_block_ids for c in result.concepts)
    assert not data.concepts[0].source_block_ids


def test_new_question_needs_its_own_context():
    raw = _raw()
    raw.initial.prompt = "Aşağıdaki olaya ne ad verilir?"
    with pytest.raises(ValueError, match="durumu anlat"):
        tutor._validate_generation(raw, "100 TL, 40 TL, 200 TL")


def test_web_pair_does_not_allow_prefix_or_duplicate():
    from backend.generation import validate_pairs, GuidanceError
    from tests.test_jobs import PAIR

    with pytest.raises(GuidanceError):
        validate_pairs({"pairs": [PAIR, PAIR]})
    with pytest.raises(GuidanceError):
        validate_pairs(
            {"pairs": [dict(PAIR, supported="Önce düşün. " + PAIR["standard"])]}
        )


@pytest.mark.parametrize("numbered", ["1. ", "Soru 1: ", "1) ", ""])
def test_one_number_cannot_justify_a_reference(numbered):
    from backend.ai.content_generator import _has_source_evidence

    item = Mock(
        source_block_ids=["s"],
        prompt=numbered + "Yolun uzunluğu kaç metredir?",
        teacher_answer="38",
    )
    block = SourceBlockInput(id="s", source_id="a", text="Kütüphanede 38 kitap var.")
    assert not _has_source_evidence(item, {"s": block})


def test_simplification_rejects_contextless_candidate():
    initial = tutor.example().initial
    initial.prompt = "Sıvı su ısı alınca gaz hâline geçiyor. Bu değişimin adı nedir?"
    with pytest.raises(ValueError):
        tutor._check_plain(initial, tutor._PlainPrompt(prompt="Ne olur?"))

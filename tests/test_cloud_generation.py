"""Offline acceptance cases for the required independent question review."""

import asyncio
import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.ai import content_generator
from backend.ai.cloud_client import CloudConnectionError, CloudError
from backend import generation
from backend.ai.retry_manager import RetryExhaustedError, RetryManager
from backend.ai.schemas import GenerationRequest, LLMVariantDraft, SourceBlockInput, VariantSupportConfig
from backend.ai.source_tools import select_blocks


def test_outage_is_not_sent_back_to_model_as_schema_feedback():
    call = Mock(side_effect=CloudConnectionError("provider unavailable"))
    with pytest.raises(CloudConnectionError):
        RetryManager(sleep_fn=lambda _: None).run_with_repair(
            model="test", operation_name="generate", call_fn=call,
        )
    call.assert_called_once_with(1, None)


def _request():
    return GenerationRequest(
        subject="Fen", grade_level=5, learning_goal="Suyun hallerini tanıma",
        question_count=1,
        source_blocks=[SourceBlockInput(id="b1", source_id="s1", teacher_confirmed=True,
                                        text="Su normal koşullarda sıfır derecede donar.")],
        support_preferences={"standard": VariantSupportConfig()},
    )


def _draft(answer):
    return LLMVariantDraft.model_validate({
        "items": [{"prompt": "Su kaç derecede donar?", "question_type": "open_ended",
                   "source_block_ids": ["b1"], "teacher_answer": answer,
                   "explanation": "Verilen metinde donma derecesi açıklanır.",
                   "total_points": 1, "rubric": [{"criterion": "Derece", "points": 1,
                                                    "expected_evidence": "Donma derecesi"}]}],
        "material_intro": "Su ve sıcaklık", "second_language_note": None,
    })


def _generator(answers):
    client = Mock()
    meta = SimpleNamespace(model="test", duration_ms=10, eval_tokens=10, prompt_tokens=10)
    client.generate_structured.side_effect = [(_draft(answer), meta) for answer in answers]
    generator = content_generator.ContentGenerator(
        client=client, retry_manager=RetryManager(max_attempts=len(answers), sleep_fn=lambda _: None),
    )
    return generator, client


def test_v4_rejected_questions_regenerate_with_feedback(monkeypatch):
    generator, client = _generator(["10", "0"])

    def review(client, questions, source=""):
        assert "normal koşullarda" in source
        if questions[0]["teacher_answer"] == "10":
            raise ValueError("Donma sıcaklığını düzelt.")

    monkeypatch.setattr(content_generator, "review_questions", review, raising=False)
    result = generator.generate(_request(), model="test", run_concept_analysis=False)
    assert result.teacher_answer_keys["standard"][0].answer == "0"
    assert "Donma sıcaklığını düzelt." in client.generate_structured.call_args.kwargs["prompt"]
    assert client.generate_structured.call_args.kwargs["purpose"] == "generation"


def test_v4_cannot_return_last_rejected_candidate(monkeypatch):
    generator, _ = _generator(["10", "20"])

    def reject(*args, **kwargs):
        raise ValueError("Yanlış cevap.")

    monkeypatch.setattr(content_generator, "review_questions", reject, raising=False)
    with pytest.raises(RetryExhaustedError):
        generator.generate(_request(), model="test", run_concept_analysis=False)


def test_v4_provider_failure_during_independent_review_aborts(monkeypatch):
    generator, client = _generator(["0", "0"])

    def unavailable(*args, **kwargs):
        raise CloudError("Review unavailable")

    monkeypatch.setattr(content_generator, "review_questions", unavailable, raising=False)
    with pytest.raises(CloudError, match="Review unavailable"):
        generator.generate(_request(), model="test", run_concept_analysis=False)
    assert client.generate_structured.call_count == 1


def test_web_rejected_pair_is_not_returned_to_job(monkeypatch):
    source = "Su normal koşullarda sıfır derecede donar."
    pair = {"block": 1, "evidence": source, "standard": "Su kaç derecede donar?",
            "supported": "Donma sıcaklığı kaç derecedir?", "answer": "10"}
    task = {"blocks": [{"block": 1, "text": source}], "question_count": 1,
            "output_language": "tr", "grade_level": 5, "subject": "Fen",
            "pedagogical_plan": {"learning_goal": "Suyun hallerini tanıma", "protected_facts": []}}
    client = Mock()
    client.generate.return_value = SimpleNamespace(content=json.dumps({"pairs": [pair]}))
    monkeypatch.setattr(generation, "CloudClient", lambda **kwargs: nullcontext(client), raising=False)
    monkeypatch.setattr(generation, "select_model", lambda client, **kw: "test", raising=False)

    def review(client, questions, source=""):
        assert questions[0]["answer"] == "10"
        raise ValueError("Donma sıcaklığı yanlış.")

    monkeypatch.setattr(generation, "review_questions", review, raising=False)
    with pytest.raises(generation.GuidanceError, match="Donma sıcaklığı yanlış"):
        asyncio.run(generation.generate(task, ""))
    assert client.generate.call_args.kwargs["purpose"] == "generation"


def test_concept_source_selection_can_use_source_order_without_keyword_match():
    source = SourceBlockInput(id="b1", source_id="s1", text=" ".join(
        f"Su donma sırasında katı hale geçer. Bölüm {number}." for number in range(180)
    ))
    client = Mock()
    with pytest.raises(ValueError, match="hedefle örtüşen"):
        select_blocks(client, [source], "Fen")
    selected = select_blocks(client, [source], "Fen", allow_unmatched=True)
    assert [block.id for block in selected] == ["b1"]
    assert selected[0].text.startswith("Su donma sırasında katı hale geçer.")
    assert len(selected[0].text) <= 5900
    assert not client.mock_calls

"""Regression cases for Talha's generation and approval boundaries."""
import json
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from tests.lesson_fixture import example
from backend import tutor
from backend.ai.content_generator import ContentGenerator
from backend.ai.retry_manager import RetryManager
from backend.ai.schemas import (
    AnswerKeyEntry, GeneratedItem, GenerationRequest, VariantSupportConfig,
)
from backend.tests.test_ai_engine import _make_source_blocks, _mock_ollama_client, _sample_variant_json


@pytest.mark.parametrize("target,key", [
    ("Son fiyat kaç TL?", "96"),
    ("İndirim tutarı kaç TL?", "24"),
    ("Net azalma kaç TL?", "4"),
])
def test_successive_price_target_and_wrong_keys(target, key):
    lesson = example()
    q = lesson.initial
    q.prompt = "100 TL önce %20 zamlanıyor, sonra %20 indirim uygulanıyor. " + target
    lesson.plain = lesson.reading = None  # This case changes the requested quantity.
    q.correct = key + " TL"
    assert tutor._successive(q) == Decimal(key)
    tutor.check_lesson(lesson)
    q.correct = "24 TL" if key == "96" else "96 TL"
    with pytest.raises(HTTPException) as err:
        tutor.check_lesson(lesson)
    assert err.value.status_code == 422
    with pytest.raises(HTTPException):
        tutor._verify_answers(Mock(), "test", lesson, "", "")


@pytest.mark.parametrize("prompt", [
    "100 TL önce %20 zamlanıp sonra %20 indiriliyor. Ne olur?",
    "100 TL ve 200 TL için %20 zam ve %20 indirim. Son fiyat kaç TL?",
    "İki ürün 100 TL. Biri %20 zamlanır, diğeri %20 ucuzlar. Son fiyat kaç TL?",
])
def test_unknown_target_not_computed(prompt):
    q = example().initial
    q.prompt = prompt
    assert tutor._successive(q) is None


def test_original_base_and_decimal_rates():
    q = example().initial
    q.prompt = "100 TL’ye önce %20 zam, sonra ilk fiyatın %20’si kadar indirim. Son fiyat kaç TL?"
    q.correct, q.wrong = "100 TL", ["96 TL", "80 TL"]
    assert tutor._successive(q) == 100
    q.prompt = "100 TL’ye %10,5 zam, sonra %10.5 indirim. Son fiyat kaç TL?"
    q.correct = "98,8975 TL"
    assert tutor._successive(q) == Decimal("98.8975")


@pytest.mark.parametrize("all_same", [False, True])
def test_draft_keys_must_differ(all_same):
    lesson = example()
    lesson.probe.correct = "96,00 TL"
    if all_same:
        lesson.transfer.correct = "96 TL"
    with pytest.raises(ValueError, match="farklı"):
        tutor._verify_answers(Mock(), "test", lesson, "", "")


def request_for_generation(**kwargs):
    block = _make_source_blocks()[0]
    other = block.model_copy(update={"id": "wrong", "text": "Güneş tutulması ve gezegenler."})
    return GenerationRequest(subject="Matematik", grade_level=5, learning_goal="Kesirleri toplama",
                             source_blocks=[other, block], support_preferences={"standard": VariantSupportConfig()},
                             question_count=kwargs.pop("question_count", 1), **kwargs)


def generator_with_refs(refs):
    data = json.loads(_sample_variant_json(count=1, with_supports=False))
    data["items"][0]["source_block_ids"] = refs
    return ContentGenerator(client=_mock_ollama_client([json.dumps(data)] * 2),
                            retry_manager=RetryManager(max_attempts=2, sleep_fn=lambda _: None))


@pytest.mark.parametrize("refs", [[], ["unknown"], ["wrong"], ["unknown", "blk-1"]])
def test_unlinked_items_block_after_repair(refs):
    out = generator_with_refs(refs).generate(request_for_generation(), model="test", run_concept_analysis=False)
    assert not out.variants[0].items[0].source_refs
    assert any(f.severity == "blocking" for f in out.findings)


def test_second_source_only():
    out = generator_with_refs(["blk-1"]).generate(request_for_generation(), model="test", run_concept_analysis=False)
    assert [r.block_id for r in out.variants[0].items[0].source_refs] == ["blk-1"]


@pytest.mark.parametrize("partial", [False, True])
def test_original_rubric_survives_without_synthetic_questions(partial):
    locked = GeneratedItem(id="keep", order=1, prompt="İlk soru", teacher_answer="25", is_locked=True)
    key = AnswerKeyEntry(item_id="keep", answer="25", explanation="Korunan açıklama", total_points=25,
                         rubric=[dict(criterion="İşlem", points=25, expected_evidence="Gerekçe")])
    items = [locked]
    if partial:
        items.append(GeneratedItem(id="replace", order=2, prompt="Diğer soru"))
    req = request_for_generation(question_count=len(items), locked_items={"standard": items},
                                 existing_answer_keys={"standard": [key]},
                                 regenerate_item_id="replace" if partial else None)
    gen = generator_with_refs(["blk-1"])
    gen.client.generate_structured = Mock(wraps=gen.client.generate_structured)
    out = gen.generate(req, model="test")
    assert gen.client.generate_structured.call_count == int(partial)
    assert len(out.variants[0].items) == len(items)
    assert out.variants[0].items[0] == locked
    assert out.teacher_answer_keys["standard"][0] == key
    assert len(out.teacher_answer_keys["standard"]) == len(items)


SOURCE = "100 TL ürün %20 zam ve %20 indirim. 40 TL ürün %50 zam ve %50 indirim. 200 TL çanta %10 zam ve %10 indirim."


def _draft_inputs():
    lesson = example()
    base = tutor._Questions(**{
        name: dict(evidence=f"B{i}", **getattr(lesson, name).model_dump(exclude={"wrong_tags"}))
        for i, name in enumerate(tutor._STEPS, 1)
    })
    supports = tutor._Guidance(
        reading=lesson.reading, foundation=lesson.foundation, strategy=lesson.strategy,
        **{name: [dict(ad="İşlem sırası", note="Ara tutarı inceleyin.",
                       hint=f"{name} için {word} işlemde hangi tutarı seçtin?",
                       follow_up="Değişim hangi tutar üzerinden yapılıyor?")
                  for word in ("ilk", "son")]
           for name in tutor._STEPS},
    )
    return base, tutor._PlainPrompt(prompt=lesson.plain.prompt), supports


def test_teacher_draft_includes_reviewable_supports(monkeypatch):
    base, plain, supports = _draft_inputs()
    client = Mock()
    client.generate_structured.side_effect = [(base, None), (plain, None), (supports, None)]
    monkeypatch.setenv("PAYDA_MODEL", "test")
    client.list_model_names.return_value = ["test"]
    with_context = Mock()
    with_context.__enter__ = Mock(return_value=client)
    with_context.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(tutor, "OllamaClient", lambda **kwargs: with_context)
    monkeypatch.setattr(tutor, "_recent_sets", [])
    lesson = tutor.generate(SOURCE, "Yüzde değişimini hesapla")
    assert lesson.initial.correct == lesson.plain.correct == "96 TL"
    assert lesson.initial.wrong == lesson.plain.wrong
    assert lesson.initial.wrong_tags == lesson.plain.wrong_tags
    assert lesson.reading == supports.reading
    assert lesson.misconceptions["Y1"].hint == supports.initial[0].hint
    assert all(t in lesson.misconceptions for q in (lesson.initial, lesson.probe, lesson.transfer)
               for t in q.wrong_tags)
    assert client.generate_structured.call_count == 3
    tutor.check_lesson(lesson)


@pytest.mark.parametrize("change", ["%10", "yön", "aynı"])
def test_reject_changed_or_not_simplified_twin(change):
    draft, plain, _ = _draft_inputs()
    if change == "yön":
        plain.prompt = plain.prompt.replace("zam", "indirim")
    elif change == "aynı":
        plain.prompt = draft.initial.prompt
    else:
        plain.prompt = plain.prompt.replace("%20", change)
    client = Mock()
    client.generate_structured.return_value = (plain, None)
    with pytest.raises(ValueError):
        tutor._simplify(client, "test", draft.initial)


def test_verifier_also_checks_verbal_plain():
    lesson = example()
    lesson.plain = tutor.Question(prompt="Başkent hangisi?", correct="Ankara",
                                  wrong=["İzmir", "Bursa"], explanation="Başkent Ankara.")
    client = Mock()
    client.generate_structured.side_effect = lambda **kw: (kw["response_model"](plain="Bursa"), None)
    with pytest.raises(ValueError, match="doğrulanamadı"):
        tutor._verify_answers(client, "test", lesson, "", "")


def test_model_reading_support_cannot_disclose_transfer_solution():
    lesson = example()
    lesson.reading = f"Doğru sonuç {lesson.transfer.correct} olmalı."
    with pytest.raises(HTTPException):
        tutor.check_lesson(lesson)


@pytest.mark.parametrize("field", ["hint", "note", "ad", "follow_up"])
def test_model_must_supply_every_support_field(field):
    _, _, support = _draft_inputs()
    data = support.model_dump()
    del data["probe"][0][field]
    with pytest.raises(ValidationError):
        tutor._Guidance.model_validate(data)


@pytest.mark.parametrize("content,confirmed", [
    ("Gezegenlerin 3/8 oranı gözlendi.", True),
    ("Güneş tutulması ve gezegenler.", True),
    ("Tepsinin satılan kesri 3/8 olur.", False),
])
def test_each_block_requires_evidence_and_confirmation(content, confirmed):
    req = request_for_generation()
    req.source_blocks[0].text = content
    req.source_blocks[0].teacher_confirmed = confirmed
    result = generator_with_refs(["blk-1", "wrong"]).generate(req, model="test", run_concept_analysis=False)
    assert not result.variants[0].items[0].source_refs
    assert any("wrong" in issue.message and issue.severity == "blocking" for issue in result.findings)


def test_shared_local_selection(monkeypatch):
    from backend.ai.model_manager import ModelManager, ModelUnavailable, select_local_model
    from backend import tutor
    from unittest.mock import Mock

    monkeypatch.delenv("PAYDA_MODEL", raising=False)
    coder = "qwen2.5-coder:7b"
    assistant = "qwen3:4b-instruct"
    client = Mock()
    for available, expected in [([coder], coder), ([coder, assistant], assistant)]:
        client.list_model_names.return_value = available
        assert tutor._local_model(client) == ModelManager(client).select_best_available_model() == expected
    for unavailable in ([], ["nomic-embed-text:latest"], ["qwen3:cloud"]):
        with pytest.raises(ModelUnavailable):
            select_local_model(unavailable)
    monkeypatch.setenv("PAYDA_MODEL", coder)
    assert select_local_model([coder, assistant]) == coder
    with pytest.raises(ModelUnavailable):
        select_local_model([assistant])


def test_price_verifier_preserves_model_text_and_rejects_wrong_amount():
    question = example().initial
    question.prompt = "300 TL’nin %20 kadarı kaç TL?"
    question.correct = "60 TL"
    assert tutor._percentage(question) == (300, 20, "60")
    assert question.prompt == "300 TL’nin %20 kadarı kaç TL?"
    question.correct = "240 TL"
    with pytest.raises(HTTPException):
        tutor._percentage(question)


def test_stage_repairs_do_not_repeat_a_valid_draft(monkeypatch):
    base, plain, supports = _draft_inputs()
    client = Mock()
    client.list_model_names.return_value = ["test"]
    client.generate_structured.side_effect = [(base, None), (tutor._PlainPrompt(prompt="Yanlış soru?"), None),
                                               (plain, None), (supports, None)]
    from contextlib import nullcontext
    monkeypatch.setattr(tutor, "OllamaClient", lambda **kw: nullcontext(client))
    monkeypatch.setattr(tutor, "_recent_sets", [])
    lesson = tutor.generate(SOURCE, "Yüzde değişimini hesapla")
    assert lesson.plain.prompt == plain.prompt
    calls = client.generate_structured.call_args_list
    assert len(calls) == 4
    assert calls[1].kwargs["system"] != calls[2].kwargs["system"]


def test_concept_question_keeps_model_wording_without_disclosing_answer():
    source = "Gazın sıvı hale gelmesine yoğuşma denir."
    blocks = tutor.split_source(source)
    item = tutor._EvidenceQuestion(
        evidence="B1", prompt="Gazın sıvı hale geçmesi hangi olaydır?", correct="Yoğuşma",
        wrong=["Buharlaşma", "Donma"], explanation=source,
    )
    assert tutor._ground(item, blocks, source).prompt == item.prompt
    item.prompt = "Gazın sıvı hale geçmesi yoğuşma mı?"
    with pytest.raises(ValueError, match="doğru seçeneği"):
        tutor._ground(item, blocks, source)

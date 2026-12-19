"""Regression cases for Talha's generation and approval boundaries."""
import json
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend import tutor
from backend.ai.content_generator import ContentGenerator
from backend.ai.retry_manager import RetryManager
from backend.ai.schemas import (
    AnswerKeyEntry, GeneratedItem, GenerationRequest, VariantSupportConfig,
)
from backend.tests.test_ai_engine import _make_source_blocks, _mock_ollama_client, _sample_variant_json
from backend.quality.grounding import relevant


PRICE_EVIDENCE = (
    "100 TL'lik bir ürün önce %20 zamlanır ve yeni fiyatı üzerinden %20 indirim uygulanır.",
    "40 TL'lik bir ürün önce %50 zamlanır ve yeni fiyatı üzerinden %50 indirim uygulanır.",
    "200 TL'lik bir çanta önce %10 zamlanır ve yeni fiyatı üzerinden %10 indirim uygulanır.",
)


@pytest.mark.parametrize("target,key", [
    ("Son fiyat kaç TL?", "96"),
    ("İndirim tutarı kaç TL?", "24"),
    ("Net azalma kaç TL?", "4"),
])
def test_successive_price_target_and_wrong_keys(target, key):
    lesson = tutor.example()
    q = lesson.initial
    q.prompt = "100 TL önce %20 zamlanıyor, sonra %20 indirim uygulanıyor. " + target
    lesson.plain = lesson.reading = None  # This case changes the requested quantity.
    q.correct = key + " TL"
    q.explanation = {
        "96": "Zamlı fiyat 100 + 20 = 120 TL. İndirim 24 TL. 120 - 24 = 96 TL.",
        "24": "Zamlı fiyat 100 + 20 = 120 TL. 120 * 0,20 = 24 TL.",
        "4": "Zamlı fiyat 120 TL. Son fiyat 120 - 24 = 96 TL. Net azalma 100 - 96 = 4 TL.",
    }[key]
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
    q = tutor.example().initial
    q.prompt = prompt
    assert tutor._successive(q) is None


def test_original_base_and_decimal_rates():
    q = tutor.example().initial
    q.prompt = "100 TL’ye önce %20 zam, sonra ilk fiyatın %20’si kadar indirim. Son fiyat kaç TL?"
    q.correct, q.wrong = "100 TL", ["96 TL", "80 TL"]
    assert tutor._successive(q) == 100
    q.prompt = "100 TL’ye %10,5 zam, sonra %10.5 indirim. Son fiyat kaç TL?"
    q.correct = "98,8975 TL"
    assert tutor._successive(q) == Decimal("98.8975")


@pytest.mark.parametrize("all_same", [False, True])
def test_draft_keys_must_differ(all_same):
    lesson = tutor.example()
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


def _draft_inputs():
    lesson = tutor.example()
    data = lesson.model_dump(exclude={"misconceptions", "reading", "plain"}, exclude_none=True)
    for name in ("initial", "probe", "transfer"):
        data[name].pop("wrong_tags")
    base = tutor._DraftLesson.model_validate(data)
    supports = tutor._DraftSupports(
        reading=tutor._ReadingPlan(focus="Verilen sayıları ve birimleri işaretle.",
                                   action="Değişimleri metindeki sırayla işaretle."),
        **{name: [dict(reason=reason, follow_up="Hangi bilgileri birlikte kullandığını sorun.")
                  for reason in ("Başlangıç tutarı", "İşlem sırası")]
           for name in ("initial", "probe", "transfer")},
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
    lesson = tutor.generate(" ".join(PRICE_EVIDENCE), "Yüzde değişimini hesapla")
    assert lesson.initial.correct == lesson.plain.correct == "96 TL"
    assert lesson.initial.wrong == lesson.plain.wrong
    assert lesson.initial.wrong_tags == lesson.plain.wrong_tags
    assert lesson.reading == f"{supports.reading.focus} {supports.reading.action}"
    assert all(t in lesson.misconceptions for q in (lesson.initial, lesson.probe, lesson.transfer)
               for t in q.wrong_tags)
    assert client.generate_structured.call_count == 3
    assert all(relevant(q.prompt + " " + q.explanation, evidence)
               for q, evidence in zip((lesson.initial, lesson.probe, lesson.transfer), PRICE_EVIDENCE))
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
    lesson = tutor.example()
    lesson.plain = tutor.Question(prompt="Başkent hangisi?", correct="Ankara",
                                  wrong=["İzmir", "Bursa"], explanation="Başkent Ankara.")
    client = Mock()
    client.generate_structured.side_effect = lambda **kw: (kw["response_model"](plain="Bursa"), None)
    with pytest.raises(ValueError, match="doğrulanamadı"):
        tutor._verify_answers(client, "test", lesson, "", "")


def test_reading_plan_cannot_include_an_invented_solution():
    with pytest.raises(ValidationError):
        tutor._ReadingPlan(focus="Önce çıkar, sonuç 80 TL.", action="Metni kısa parçalara ayırıp tekrar oku.")


@pytest.mark.parametrize("domain,valid,invalid", [
    ("percent", "Oran seçimi", "Yakın anlam"),
    ("history", "Tarih eşleştirme", "Başlangıç tutarı"),
    ("word", "Sözcük çağrışımı", "Tarih eşleştirme"),
    ("other", "Kavram ayrımı", "Oran seçimi"),
])
def test_subject_limits_for_model_suggestions(domain, valid, invalid):
    schema = tutor._support_schema(domain)
    _, _, support = _draft_inputs()
    data = support.model_dump()
    data["reading"] = dict(focus="Soruda ne istendiğini bul.",
                           action="Metni kısa parçalara ayırıp tekrar oku.")
    for name in ("initial", "probe", "transfer"):
        for item in data[name]:
            item["reason"] = valid
    schema.model_validate(data)
    data["probe"][0]["reason"] = invalid
    with pytest.raises(ValidationError):
        schema.model_validate(data)


@pytest.mark.parametrize("reason", [
    "Oranları aynı tabana uygulama", "İki olayın zamanını karıştırma",
    "Mecazı gerçek anlam sanma", "Buharlaşma ile kaynamayı karıştırma",
])
def test_teacher_can_add_subject_specific_hints(reason):
    suggestion = tutor.Misconception(ad=reason, note="Hangi bilgileri karşılaştırdın?",
                                     hint="İki durumu ayrı incele.")
    assert tutor.Misconception.model_validate(suggestion.model_dump()).hint == "İki durumu ayrı incele."
    assert suggestion.ad == reason


def test_workshop_question_retains_reviewable_source_quote():
    data = tutor.example().initial.model_dump()
    data["source_refs"] = [dict(block_id="B1", excerpt=PRICE_EVIDENCE[0])]
    question = tutor.Question.model_validate(data)
    assert question.model_dump()["source_refs"] == data["source_refs"]
    assert relevant(question.prompt + " " + question.explanation, question.source_refs[0].excerpt)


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


def test_price_data_uses_discount_amount_not_final_price():
    source = "300 TL olan montta %20, 80 TL olan atkıda %25 ve 240 TL olan çantada %10 indirim."
    draft, plain = tutor._direct_prices(source, "Bir tutarın yüzdesini hesaplar.")
    assert [q.correct for q in (draft.initial, draft.probe, draft.transfer)] == ["60 TL", "20 TL", "24 TL"]
    assert tutor._direct_prices(source, "İndirimli fiyatı hesapla") is None
    assert tutor._direct_prices(source, "Ardışık yüzde değişimleri") is None
    assert tutor._direct_prices(source, "Paragrafın ana düşüncesini bul") is None
    assert tutor._reading_ease(plain.prompt) - tutor._reading_ease(draft.initial.prompt) >= 15


def test_stage_repairs_do_not_repeat_a_valid_draft(monkeypatch):
    base, plain, supports = _draft_inputs()
    client = Mock()
    client.list_model_names.return_value = ["test"]
    client.generate_structured.side_effect = [(base, None), (tutor._PlainPrompt(prompt="Yanlış soru?"), None),
                                               (plain, None), (supports, None)]
    from contextlib import nullcontext
    monkeypatch.setattr(tutor, "OllamaClient", lambda **kw: nullcontext(client))
    lesson = tutor.generate(" ".join(PRICE_EVIDENCE), "Yüzde değişimini hesapla")
    assert lesson.plain.prompt == plain.prompt
    calls = client.generate_structured.call_args_list
    assert len(calls) == 4
    assert calls[1].kwargs["system"] != calls[2].kwargs["system"]


def test_concept_inflections_and_no_answer_in_question():
    client = Mock()
    data = tutor._Concepts(items=[
        dict(term="Buharlaşma", description="Sıvının ısınarak gaz hâline geçmesi", short_description="Su gaz olur"),
        dict(term="Yoğuşma", description="Gazın sıvı hale gelmesi", short_description="Gaz sıvı olur"),
        dict(term="Donma", description="Sıvının katı hale gelmesi", short_description="Su buz olur"),
    ])
    client.generate_structured.return_value = data, None
    source = "Buharlaşma, yoğuşmadır ve donma"
    draft, _ = tutor._concept_lesson(client, "test", source, "Hâl değişimleri", "")
    assert draft.probe.correct == "Yoğuşma"
    data.items[0].description = "Buharlaşma olayının adı"
    with pytest.raises(ValueError, match="Tanım"):
        tutor._concept_lesson(client, "test", source, "Hâl değişimleri", "")

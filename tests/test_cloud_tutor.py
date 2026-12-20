"""Question generation must obtain independent review before returning content."""

from contextlib import nullcontext

import pytest
from fastapi import HTTPException

from backend import teacher_content, tutor
from backend.ai import CloudError
from tests.lesson_fixture import example


QUESTION = {
    "prompt": "240 TL'nin %25'i kaç TL?",
    "options": ["60 TL", "40 TL", "24 TL"],
    "correct_index": 0,
    "hint": "Önce oranı yüz eş parçaya göre düşün.",
}
REVISION = {
    "prompt": "360 TL'nin %25'i kaç TL?",
    "options": ["90 TL", "40 TL", "36 TL"],
    "correct_index": 0,
    "hint": "Önce oranı yüz eş parçaya göre düşün.",
}
CONTEXT = {
    "beceri": "Yüzde hesabı",
    "kaynak": ["Yüzde, bir bütünün yüz eş parçaya ayrılmasıyla hesaplanır."],
}


class GenerationClient:
    def __init__(self):
        self.calls = []
        self.responses = iter([QUESTION, REVISION])

    def generate_structured(self, **kwargs):
        self.calls.append(kwargs)
        return kwargs["response_model"].model_validate(next(self.responses)), None


@pytest.fixture
def generation(monkeypatch):
    client = GenerationClient()
    monkeypatch.setattr(tutor, "CloudClient", lambda **kw: nullcontext(client))
    monkeypatch.setattr(tutor, "_model", lambda _client, **kw: "test")
    return client


@pytest.mark.parametrize("personalized", [True, False])
def test_review_feedback_regenerates_and_returns_accepted_question(monkeypatch, generation, personalized):
    reviewed = []

    def review(client, questions, source=""):
        reviewed.append(questions)
        if len(reviewed) == 1:
            raise ValueError("Ölçme hedefiyle uyumu geliştir.")

    monkeypatch.setattr(tutor, "review_questions", review)
    if personalized:
        result = teacher_content.question(CONTEXT, focus="Oran", level="orta", avoid=[])
    else:
        result = tutor.assist("similar_question", context=CONTEXT, client=generation)["question"]
    assert result == REVISION
    assert len(reviewed) == 2
    assert "Ölçme hedefiyle uyumu geliştir." in generation.calls[1]["system"]
    assert all(call["purpose"] == "generation" for call in generation.calls)


@pytest.mark.parametrize("personalized", [True, False])
def test_review_rejects_both_attempts_without_delivering_question(monkeypatch, generation, personalized):
    def reject(client, questions, source=""):
        raise ValueError("Soru öğretim hedefini ölçmüyor.")

    monkeypatch.setattr(tutor, "review_questions", reject)
    with pytest.raises(HTTPException) as error:
        if personalized:
            teacher_content.question(CONTEXT, focus="Oran", level="orta", avoid=[])
        else:
            tutor.assist("similar_question", context=CONTEXT, client=generation)
    assert error.value.status_code == 422
    assert len(generation.calls) == 2


@pytest.mark.parametrize("personalized", [True, False])
def test_review_provider_failure_never_delivers_question(monkeypatch, generation, personalized):
    def unavailable(client, questions, source=""):
        raise CloudError("Provider unavailable")

    monkeypatch.setattr(tutor, "review_questions", unavailable)
    with pytest.raises(HTTPException) as error:
        if personalized:
            teacher_content.question(CONTEXT, focus="Oran", level="orta", avoid=[])
        else:
            tutor.assist("similar_question", context=CONTEXT, client=generation)
    assert error.value.status_code == 503
    assert len(generation.calls) == 1


def test_class_summary_uses_reasoning_provider(generation):
    generation.responses = iter([{"text": "Önce değişim tabanını tekrar edin."}])
    result = tutor.assist("class_summary", context={"beceri": "Yüzde hesabı"}, client=generation)
    assert result["text"] == "Önce değişim tabanını tekrar edin."
    assert generation.calls[0]["purpose"] == "analysis"


def test_rejected_lesson_is_regenerated_before_delivery(monkeypatch, generation):
    lesson = example()
    second_lesson = lesson.model_copy(deep=True)
    second_lesson.transfer.prompt = lesson.transfer.prompt.replace("çanta", "ceket")
    drafts = iter([lesson, second_lesson])
    feedback_seen = []

    def generate_draft(client, model, context, blocks, goal, repair):
        feedback_seen.append(context.get("düzeltme"))
        return next(drafts)

    reviewed = []

    def review(client, questions, source=""):
        reviewed.append(questions)
        if len(reviewed) == 1:
            raise ValueError("Yeni uygulama bağlamını değiştir.")

    source = "Her yeni yüzde, bir önceki işlemin sonunda hesaplanan tutardan alınır."
    monkeypatch.setattr(tutor, "_questions", generate_draft)
    monkeypatch.setattr(tutor, "_simplify", lambda *args: tutor._PlainPrompt(prompt=lesson.plain.prompt))
    monkeypatch.setattr(tutor, "_check_plain", lambda *args: None)
    monkeypatch.setattr(tutor, "_verify_answers", lambda *args: None)
    monkeypatch.setattr(tutor, "_guidance", lambda client, model, draft, plain, repair: draft)
    monkeypatch.setattr(tutor, "_check_memorization", lambda *args: None)
    monkeypatch.setattr(tutor, "source_context", lambda *args: {
        "kaynak": source, "seçilen": ["B1"], "hedef": lesson.skill,
    })
    monkeypatch.setattr(tutor, "similar_pairs", lambda *args: [])
    monkeypatch.setattr(tutor, "_recent_sets", [])
    monkeypatch.setattr(tutor, "review_questions", review)

    delivered = tutor.generate(source, lesson.skill)
    assert delivered.transfer.prompt == second_lesson.transfer.prompt
    assert [q["step"] for q in reviewed[-1]] == ["initial", "probe", "transfer", "plain"]
    assert feedback_seen == [None, "Yeni uygulama bağlamını değiştir."]

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend import tutor
from backend.ai import CloudError


CONTEXT = {
    "beceri": "Yüzde hesabı",
    "kaynak": ["Yüzde, bir bütünün yüz eş parçaya ayrılmasıyla hesaplanır."],
    "oncelikli_yanilgilar": [{"ad": "Yanlış taban", "count": 4}],
    "tamamlanan": 6,
}
GOOD_QUESTION = {
    "prompt": "240 TL'nin %25'i kaç TL?",
    "options": ["60 TL", "40 TL", "24 TL"],
    "correct_index": 0,
    "hint": "Önce oranı yüz eş parçaya göre düşün.",
}
GOOD_TEXT = {"yontem": "Bir bütünün yüzde birini bul, istenen oranla çarp.", "ornek": "Örnek: 360 × 10 / 100 = 36."}


@pytest.fixture
def stub(monkeypatch):
    def install(*replies):
        responses = iter(replies)
        requests = []

        class FakeCloudClient:
            def __init__(self, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def generate_structured(self, **kwargs):
                requests.append(kwargs)
                response = next(responses)
                if isinstance(response, Exception):
                    raise response
                return kwargs["response_model"].model_validate(response), SimpleNamespace()

        monkeypatch.setattr(tutor, "CloudClient", FakeCloudClient)
        monkeypatch.setattr(tutor, "_model", lambda client, **kw: "test")
        monkeypatch.setattr(tutor, "review_questions", lambda *args, **kwargs: None)
        return requests

    return install


def test_reteach_uses_approved_context(stub):
    from backend import teacher_content

    requests = stub(GOOD_TEXT)
    assert teacher_content.reteach(CONTEXT) == " ".join(GOOD_TEXT.values())
    assert len(requests) == 1
    schema = requests[0]["response_model"].model_json_schema()
    assert "pattern" in schema["properties"]["ornek"]
    assert json.loads(requests[0]["prompt"]) == CONTEXT


def test_question_returns_exact_contract_and_includes_requested_focus(stub):
    from backend import teacher_content

    requests = stub(GOOD_QUESTION)
    avoid = ["80 TL'nin %10'u kaç TL?"]
    assert teacher_content.question(CONTEXT, focus="Yanlış taban", level="kolay", avoid=avoid) == GOOD_QUESTION
    assert issubclass(requests[0]["response_model"], tutor._AssistQuestion)
    prompt = json.loads(requests[0]["prompt"])
    assert prompt["kaynak"] == CONTEXT["kaynak"]
    assert prompt["odak"] == "Yanlış taban"
    assert prompt["seviye"] == "kolay"
    assert prompt["kacinilacak_sorular"] == avoid
    assert "tamamlanan" not in prompt and "oncelikli_yanilgilar" not in prompt


@pytest.mark.parametrize("invalid", [
    {**GOOD_QUESTION, "correct_index": 1},
    {**GOOD_QUESTION, "hint": "Sonuç 60,00 TL."},
    {**GOOD_QUESTION, "hint": "A şıkkını seç."},
    {**GOOD_QUESTION, "options": ["60 TL", "60,0 TL", "24 TL"]},
    {**GOOD_QUESTION, "options": ["60 TL", "Ã¶rnek", "24 TL"]},
    {**GOOD_QUESTION, "hint": "<script>alert(1)</script>"},
    {**GOOD_QUESTION, "prompt": "Türkiye'nin başkenti hangi şehirdir?", "options": ["Ankara", "İstanbul", "İzmir"], "correct_index": 0, "hint": "İç Anadolu Bölgesini düşün."},
    {**GOOD_QUESTION, "correct_index": 3},
])
def test_invalid_question_gets_one_repair(stub, invalid):
    from backend import teacher_content

    requests = stub(invalid, GOOD_QUESTION)
    assert teacher_content.question(CONTEXT, focus="Yanlış taban", level="orta", avoid=[]) == GOOD_QUESTION
    assert len(requests) == 2
    assert "Önceki" in requests[1]["system"]


def test_exhausted_repair_rejects_repeated_question(stub):
    from backend import teacher_content

    requests = stub(GOOD_QUESTION, GOOD_QUESTION)
    with pytest.raises(HTTPException) as exc:
        teacher_content.question(CONTEXT, focus="Yanlış taban", level="zor", avoid=["1. " + GOOD_QUESTION["prompt"]])
    assert exc.value.status_code == 422
    assert len(requests) == 2


def test_question_cannot_copy_approved_source(stub):
    from backend import teacher_content

    requests = stub(GOOD_QUESTION, GOOD_QUESTION)
    with pytest.raises(HTTPException) as exc:
        teacher_content.question({**CONTEXT, "kaynak": [GOOD_QUESTION["prompt"]]}, focus="Yanlış taban", level="orta", avoid=[])
    assert exc.value.status_code == 422
    assert len(requests) == 2


def test_numeric_retry_receives_rejected_question_and_different_amount(stub):
    from backend import teacher_content

    other = {**GOOD_QUESTION, "prompt":"160 TL'nin %25'i kaç TL?", "correct_index":1}
    calls = stub(GOOD_QUESTION, other)
    teacher_content.question(CONTEXT, focus="Oran", level="orta", avoid=[GOOD_QUESTION["prompt"]])
    second = json.loads(calls[1]["prompt"])
    assert second["reddedilen_soru"] == GOOD_QUESTION["prompt"]
    assert second["yeni_tutar_tl"] != json.loads(calls[0]["prompt"])["yeni_tutar_tl"]


def test_reteach_repairs_wrong_worked_example(stub):
    from backend import teacher_content

    requests = stub({**GOOD_TEXT, "ornek": "Örnek: 360 × 10 / 100 = 45."}, GOOD_TEXT)
    assert teacher_content.reteach(CONTEXT) == " ".join(GOOD_TEXT.values())
    assert len(requests) == 2


def test_retry_supplies_independent_math_without_overwriting_model_answer(stub):
    from backend import teacher_content

    requests = stub({**GOOD_QUESTION, "correct_index": 1}, GOOD_QUESTION)
    assert teacher_content.question(CONTEXT, focus="Oran", level="orta", avoid=[]) == GOOD_QUESTION
    retry = json.loads(requests[1]["prompt"])
    assert retry["hesap_kontrolu"] == "60"
    assert retry["reddedilen_soru"] == GOOD_QUESTION["prompt"]


def test_reteach_repairs_long_story(stub):
    from backend import teacher_content

    requests = stub({**GOOD_TEXT, "ornek": "Örneğin her işlemde son değeri kullan. " * 14}, GOOD_TEXT)
    assert teacher_content.reteach(CONTEXT) == " ".join(GOOD_TEXT.values())
    assert len(requests) == 2


def test_reteach_rejects_truncated_method(stub):
    from backend import teacher_content
    requests = stub({**GOOD_TEXT, "yontem": "Bu durumda ikinci (."}, GOOD_TEXT)
    assert teacher_content.reteach(CONTEXT) == " ".join(GOOD_TEXT.values())
    assert len(requests) == 2


@pytest.mark.parametrize("bad", [
    "2100 TL’lik bir araca önce %10 zam yapıldıktan sonra, yeni fiyatı üzerinden %10 indirim uygulandı. Son fiyat kaç TL olur?",
    "2100 TL’lik bir araca önce %10 zam, sonra yeni fiyatı üzerinden %10 indirim uygulanıyor. Son fiyat kaç TL’dir?",
    "Bir araç 2100 TL. %10 zam ve %10 indirimden sonra araç kaç para eder?",
])
def test_successive_price_cannot_bypass_math_when_wording_changes(stub, bad):
    from backend import teacher_content

    value = {**GOOD_QUESTION, "prompt": bad, "options": ["2190 TL", "2199 TL", "2100 TL"]}
    stub(value, value)
    with pytest.raises(HTTPException) as exc:
        teacher_content.question(CONTEXT, focus="Yeni tutar", level="orta", avoid=[])
    assert exc.value.status_code == 422


def test_supported_price_linker_has_exact_verifiable_answer(stub):
    from backend import teacher_content

    value = {**GOOD_QUESTION,
             "prompt": "2100 TL’lik bir araca önce %10 zam yapıldıktan sonra, yeni fiyatı üzerinden %10 indirim uygulandı. Son fiyat kaç TL olur?",
             "options": ["2079 TL", "2199 TL", "2100 TL"]}
    stub(value)
    assert teacher_content.question(CONTEXT, focus="Yeni tutar", level="orta", avoid=[]) == value


def test_existing_verified_price_problem_supplies_calculator_context():
    from backend.teacher_content import _price_calculation

    source = "100 TL’lik bir ürün önce %20 zamlanıyor, sonra yeni fiyatı üzerinden %20 indirime giriyor. Son fiyat kaç TL?"
    data = _price_calculation([source], 700, "orta")
    assert data["son_tutar_tl"] == "672" and data["oranlar"] == ["20", "20"]
    assert _price_calculation(["Bu ürünün fiyatı nedir?"], 700, "orta") is None


def test_price_reteach_always_finishes_both_operations(stub, monkeypatch):
    from backend import teacher_content
    source = "100 TL’lik bir ürün önce %20 zamlanıyor, sonra yeni fiyatı üzerinden %20 indirime giriyor. Son fiyat kaç TL?"
    monkeypatch.setattr(teacher_content, "_fresh_amount", lambda data: 700)
    calls = stub({"yontem": "Zam ve indirim aynı oranda uygulandığında son fiyat orijinaline döner."},
                 {"yontem": "İkinci oranı yeni tutara uygula."})
    text = teacher_content.reteach({**CONTEXT, "kaynak": [source]})
    assert len(calls) == 2 and "döner" not in text
    assert "840" in text and "672" in text


def test_hint_may_not_end_mid_sentence(stub):
    from backend import teacher_content
    requests = stub({**GOOD_QUESTION, "hint":"Yeni fiyatının yüzde"}, GOOD_QUESTION)
    assert teacher_content.question(CONTEXT, focus="Pay", level="kolay", avoid=[]) == GOOD_QUESTION
    assert len(requests) == 2


def test_unavailable_model_is_503_without_repair(stub):
    from backend import teacher_content

    requests = stub(CloudError("Connection unavailable"))
    with pytest.raises(HTTPException) as exc:
        teacher_content.reteach(CONTEXT)
    assert exc.value.status_code == 503
    assert len(requests) == 1


def test_invalid_level_is_rejected_before_model_call(stub):
    from backend import teacher_content

    requests = stub()
    with pytest.raises(HTTPException) as exc:
        teacher_content.question(CONTEXT, focus="Yanlış taban", level="invalid", avoid=[])
    assert exc.value.status_code == 422
    assert requests == []


def test_private_source_is_rejected_before_model_call(stub):
    from backend import teacher_content

    requests = stub()
    with pytest.raises(HTTPException) as exc:
        teacher_content.reteach({**CONTEXT, "kaynak": ["student@example.com"]})
    assert exc.value.status_code == 422
    assert requests == []

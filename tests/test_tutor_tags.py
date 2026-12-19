"""Teacher-only fields and deterministic checks for workshop lessons."""

from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend import tutor


@pytest.fixture
def data():
    lesson = tutor.example().model_dump()
    lesson.update(misconceptions=None, plain=None, reading=None)
    for key in ("initial", "probe", "transfer"):
        lesson[key]["wrong_tags"] = None
    return lesson


@pytest.fixture
def simple(data):
    data["plain"] = dict(data["initial"], prompt=tutor.example().plain.prompt)
    data["reading"] = "Soruyu kısa bölümler halinde oku."
    return data


@pytest.mark.parametrize("tags", [[], ["x"], ["x", "y", "z"], ["x", "X"]])
def test_tag_count_and_distinctness(data, tags):
    with pytest.raises(ValidationError, match="iki farklı"):
        tutor.Question.model_validate({**data["initial"], "wrong_tags": tags})


@pytest.mark.parametrize("field", ["initial", "probe", "transfer", "plain"])
def test_all_tags_must_resolve(simple, field):
    simple[field]["wrong_tags"] = ["x", "y"]
    with pytest.raises(ValidationError, match="yanılgı"):
        tutor.Lesson.model_validate(simple)
    simple["misconceptions"] = {"x": {"ad": "X", "note": "Test notu"}}
    with pytest.raises(ValidationError, match="yanılgı"):
        tutor.Lesson.model_validate(simple)
    simple["misconceptions"]["y"] = {"ad": "Y", "note": "İkinci test notu"}
    tutor.Lesson.model_validate(simple)


@pytest.mark.parametrize("missing", ["reading", "plain"])
def test_pair_required(simple, missing):
    del simple[missing]
    with pytest.raises(ValidationError, match="birlikte"):
        tutor.Lesson.model_validate(simple)


@pytest.mark.parametrize("field", ["initial", "probe", "transfer"])
def test_plain_is_distinct(simple, field):
    simple["plain"]["prompt"] = simple[field]["prompt"].rstrip("?")
    with pytest.raises(ValidationError, match="diğer sorulardan"):
        tutor.Lesson.model_validate(simple)


@pytest.mark.parametrize("gain", [14.99, 15, 16])
def test_reading_threshold(simple, monkeypatch, gain):
    lesson = tutor.Lesson.model_validate(simple)
    scores = {lesson.initial.prompt: 40, lesson.plain.prompt: 40 + gain}
    monkeypatch.setattr(tutor.readability, "reading_ease", scores.__getitem__, raising=False)
    if gain >= 15:
        tutor.check_lesson(lesson)
    else:
        with pytest.raises(HTTPException) as exc:
            tutor.check_lesson(lesson)
        assert exc.value.status_code == 422
        assert exc.value.detail == "Sade soru yeterince sade değil."


@pytest.mark.parametrize("field", ["reading", "explanation"])
def test_plain_cannot_leak_answer(simple, field):
    target = simple if field == "reading" else simple["plain"]
    target[field] += " Sonuç 198 TL olur."
    with pytest.raises(HTTPException) as exc:
        tutor.check_lesson(tutor.Lesson.model_validate(simple))
    assert exc.value.status_code == 422
    assert "daha önce" in exc.value.detail


def test_extra_text_is_screened(simple, monkeypatch):
    simple["misconceptions"] = {"x": {"ad": "Test adı", "note": "Test açıklaması"}}
    screen = Mock()
    monkeypatch.setattr(tutor, "screen", screen)
    monkeypatch.setattr(tutor.readability, "reading_ease", Mock(side_effect=[80, 40]), raising=False)
    lesson = tutor.Lesson.model_validate(simple)
    tutor.check_lesson(lesson)
    assert {lesson.plain.prompt, lesson.plain.explanation, lesson.reading,
            "Test adı", "Test açıklaması"} <= set(screen.call_args.args[0])


@pytest.mark.parametrize("key", ["correct", "wrong"])
def test_successive_rejects_incorrect_key_or_equivalent_distractor(data, key):
    if key == "correct":
        data["initial"]["correct"] = "99 TL"
    else:
        data["initial"]["wrong"][0] = "96,00 TL"
    with pytest.raises(HTTPException) as exc:
        tutor.check_lesson(tutor.Lesson.model_validate(data))
    assert exc.value.status_code == 422
    assert exc.value.detail == "Cevap anahtarı hesapla uyuşmuyor."


def test_decimal_and_unrecognized_patterns():
    question = tutor.example().initial
    question.prompt = "300 TL için zam %15, ardından indirim %10. Son fiyat kaç TL?"
    question.correct = "310,50 TL"
    assert tutor._successive(question) == Decimal("310.50")
    question.prompt = "300 TL için %15 vergi ve %10 indirim. Son fiyat kaç TL?"
    assert tutor._successive(question) is None
    question.prompt = "300 TL için %15 zam %10 vergi. Son fiyat kaç TL?"
    assert tutor._successive(question) is None


def test_only_uncomputed_question_sent_for_review():
    lesson = tutor.example()
    lesson.probe = tutor.Question(
        prompt="Kırmızının eş anlamlısı nedir?", correct="Al",
        wrong=["Mavi", "Yeşil"], explanation="Al sözcüğü kırmızı anlamına gelir.",
    )
    client = Mock()
    client.generate_structured.side_effect = lambda **kw: (kw["response_model"](probe="Al"), None)
    tutor._verify_answers(client, "test", lesson, "test", lesson.skill)
    call = client.generate_structured.call_args.kwargs
    assert set(call["response_model"].model_fields) == {"probe"}
    assert lesson.initial.prompt not in call["prompt"]
    assert lesson.transfer.prompt not in call["prompt"]


@pytest.mark.parametrize("equation", [False, True])
def test_plain_math_checked(simple, equation):
    if equation:
        simple["plain"]["explanation"] = "İşlem 2 + 2 = 5."
    else:
        simple["plain"]["correct"] = "26 TL"
    with pytest.raises(HTTPException) as exc:
        tutor.check_lesson(tutor.Lesson.model_validate(simple))
    assert exc.value.status_code == 422


def test_draft_does_not_request_teacher_fields():
    schema = tutor._DraftLesson.model_json_schema()
    assert not {"plain", "reading", "misconceptions"} & schema["properties"].keys()
    assert "wrong_tags" not in schema["$defs"]["_DraftQuestion"]["properties"]


def test_example_valid_and_support_preserved():
    lesson = tutor.example()
    tutor.check_lesson(lesson)
    assert set(lesson.misconceptions) == {"Y1", "Y2", "Y3"}
    assert lesson.initial.wrong_tags == lesson.plain.wrong_tags == ["Y1", "Y2"]
    assert lesson.probe.wrong_tags == ["Y2", "Y3"]
    assert lesson.transfer.wrong_tags == ["Y1", "Y2"]
    assert lesson.plain.correct == lesson.initial.correct == "96 TL"
    assert lesson.plain.wrong == lesson.initial.wrong
    assert "100 TL" in lesson.plain.prompt and lesson.plain.prompt.count("%20") == 2
    assert tutor._reading_ease(lesson.plain.prompt) - tutor._reading_ease(
        lesson.initial.prompt
    ) >= tutor.MIN_READING_GAIN
    support = lesson.foundation, lesson.strategy
    client = Mock()
    tutor._verify_answers(client, "test", lesson, "test", lesson.skill)
    client.generate_structured.assert_not_called()
    assert (lesson.foundation, lesson.strategy) == support


@pytest.mark.parametrize("correct", ["96 TL", "96,00 TL", "96.0 tl", "96"])
def test_generated_keys_must_differ_but_legacy_lessons_still_open(correct):
    lesson = tutor.example()
    lesson.probe = tutor.Question(
        prompt="480 TL’nin %20’si kaç TL?", correct=correct,
        wrong=["80 TL", "100 TL"], explanation="480 × 20 / 100 = 96 TL.",
    )
    tutor.check_lesson(lesson)
    with pytest.raises(ValueError, match="farklı"):
        tutor._verify_answers(Mock(), "test", lesson, "test", lesson.skill)


def test_percent_placement_does_not_distinguish_generated_answers():
    assert tutor._answer_identity("%96") == tutor._answer_identity("96,00 %")
    assert tutor._answer_identity("%96") != tutor._answer_identity("96 TL")
    assert tutor._answer_identity("%96") != tutor._answer_identity("₺96")
    assert tutor._answer_identity("1.000 TL") == tutor._answer_identity("1000 TL")
    assert tutor._answer_identity("1.000 TL") == tutor._answer_identity("1.000,00 TL")
    assert tutor._answer_identity("96 TL") == tutor._answer_identity("₺96")
    assert tutor._answer_identity("%96 TL") != tutor._answer_identity("96 TL")


@pytest.mark.parametrize("left,right", [
    ("1.000 TL", "1000 TL"),
    ("96 TL", "₺96"),
    ("1.000 TL", "1.000,00 TL"),
])
def test_grouped_and_prefixed_currency_duplicates_rejected(left, right):
    lesson = tutor.example()
    lesson.initial.correct = left
    lesson.probe.correct = right
    with pytest.raises(ValueError, match="farklı"):
        tutor._verify_answers(Mock(), "test", lesson, "test", lesson.skill)


@pytest.mark.parametrize("prompt,correct,wrong", [
    ("1.000 TL'ye önce %20 zam, sonra ilk fiyatın %20'si kadar indirim yapılırsa son fiyat kaç TL?", "1.000 TL", ["960 TL", "800 TL"]),
    ("1.000,50 TL'ye önce %20 zam, sonra %20 indirim. Son fiyat kaç TL?", "960,48 TL", ["1.000,50 TL", "800 TL"]),
    ("100 TL'ye önce %20 zam, sonra %20 indirim. Son fiyat kaç TL?", "₺96", ["₺100", "₺80"]),
    ("100 TL'ye önce %20 zam, sonra %20 indirim. İndirim tutarı kaç TL?", "₺24", ["₺96", "₺20"]),
    ("1 TL'ye önce %20 zam, sonra ilk fiyatın %20'si kadar indirim. Son fiyat kaç TL?", "1 TL", ["1.000 TL", "0,96 TL"]),
])
def test_successive_accepts_grouped_and_prefixed_tl(prompt, correct, wrong):
    q = tutor.Question(prompt=prompt, correct=correct, wrong=wrong, explanation="Adım adım hesapla.")
    assert tutor._successive(q) is not None


@pytest.mark.parametrize("prompt,correct,wrong", [
    ("5000 TL'nin %20'si kaç TL?", "1.000 TL", ["500 TL", "2.000 TL"]),
    ("500 TL'nin %20'si kaç TL?", "₺100", ["₺50", "₺200"]),
])
def test_percentage_accepts_grouped_and_prefixed_tl(prompt, correct, wrong):
    q = tutor.Question(prompt=prompt, correct=correct, wrong=wrong, explanation="Adım adım hesapla.")
    assert tutor._percentage(q) is not None


def test_successive_rejects_grouped_thousand_as_one():
    q = tutor.Question(
        prompt="1 TL'ye önce %20 zam, sonra ilk fiyatın %20'si kadar indirim. Son fiyat kaç TL?",
        correct="1.000 TL",
        wrong=["0,96 TL", "1,20 TL"],
        explanation="Adım adım hesapla.",
    )
    with pytest.raises(HTTPException) as exc:
        tutor._successive(q)
    assert exc.value.status_code == 422


@pytest.mark.parametrize("transfer_correct,strategy_text,should_block", [
    ("₺198", "Sonuç 198 TL çıkar.", True),
    ("1.000 TL", "Sonuç 1000 TL çıkar.", True),
    ("1000 TL", "Sonuç 1.000 TL çıkar.", True),
    ("1.000 TL", "Sonuç 1000,5 TL çıkar.", False),
])
def test_check_lesson_transfer_leak_currency_variants(transfer_correct, strategy_text, should_block):
    lesson = tutor.example()
    lesson.plain = lesson.reading = None
    lesson.transfer = tutor.Question(
        prompt="Test transfer sorusu nedir?",
        correct=transfer_correct,
        wrong=["50 TL", "60 TL"],
        explanation="Açıklama.",
    )
    lesson.strategy = strategy_text
    if should_block:
        with pytest.raises(HTTPException) as exc:
            tutor.check_lesson(lesson)
        assert exc.value.status_code == 422
    else:
        tutor.check_lesson(lesson)


@pytest.mark.parametrize("correct,explanation,should_block", [
    ("1.000 TL", "800 + 200 = 1000 TL", False),
    ("₺96", "120 - 30 = 90 TL", True),
    ("1.000,50 TL", "800 + 100,50 = 900,50 TL", True),
])
def test_check_lesson_equation_currency_variants(correct, explanation, should_block):
    lesson = tutor.example()
    lesson.plain = lesson.reading = None
    lesson.transfer = tutor.Question(
        prompt="Özel toplama sorusu nedir?",
        correct=correct,
        wrong=["10 TL", "20 TL"],
        explanation=explanation,
    )
    if should_block:
        with pytest.raises(HTTPException) as exc:
            tutor.check_lesson(lesson)
        assert exc.value.status_code == 422
    else:
        tutor.check_lesson(lesson)


def test_check_lesson_distinguishes_discount_from_final_price():
    lesson = tutor.example()
    lesson.plain = lesson.reading = None
    lesson.initial.prompt = "100 TL ürüne %20 zam sonra %20 indirim yapılıyor. İndirim kaç TL?"
    lesson.initial.wrong = ["100 TL", "24 TL"]
    with pytest.raises(HTTPException, match="uyuşmuyor"):
        tutor.check_lesson(lesson)
    lesson.initial.correct = "24 TL"
    lesson.initial.wrong = ["100 TL", "96 TL"]
    tutor.check_lesson(lesson)


def test_ready_lesson_without_reading_module_extension(monkeypatch):
    lesson = tutor.example()
    expected = [tutor._reading_ease(q.prompt) for q in (lesson.initial, lesson.plain)]
    monkeypatch.delattr(tutor.readability, "reading_ease", raising=False)
    assert [tutor._reading_ease(q.prompt) for q in (lesson.initial, lesson.plain)] == expected
    tutor.check_lesson(lesson)


@pytest.mark.parametrize("prefix", ["1. ", "1) ", "Soru 1: ", ""])
def test_numbered_questions_preserve_quantities(prefix):
    initial = tutor.example().initial
    initial.prompt = prefix + "200 TL tutarındaki paranın %20 oranındaki kısmı kaç TL olur?"
    tutor._clean_question(initial)
    client = Mock()
    client.generate_structured.return_value = (tutor._PlainPrompt(prompt="200 TL’nin %20’si kaç TL?"), None)
    tutor._simplify(client, "test", initial)


@pytest.mark.parametrize("prompt", ["1. sınıf kaç öğrenci?", "2. gün ne oldu?", "1.25 TL ne kadar?", "3.12.2023 hangi gün?"])
def test_ordinals_and_decimals_are_not_numbering(prompt):
    q = tutor.example().initial
    q.prompt = prompt
    tutor._clean_question(q)
    assert q.prompt == prompt

"""Successive percentage arithmetic uses the requested amount and basis."""

from decimal import Decimal

import pytest

from tests.lesson_fixture import example
from backend.quality import numeric_checker


@pytest.mark.parametrize("prompt, correct, wrong", [
    ("100 TL’ye önce %20 zam, sonra %20 indirim. Son fiyat kaç TL?", "96", "24"),
    ("100 TL’ye önce %20 zam, sonra %20 indirim. İndirim tutarı kaç TL?", "24", "96"),
    ("100 TL ürüne %20 zam sonra %20 indirim yapılıyor. İndirim kaç TL?", "24", "96"),
    ("100 TL’ye önce %20 zam, sonra %20 indirim. Net azalma kaç TL?", "4", "96"),
    ("100 TL'lik bir ürün önce %20 zamlanıyor ve ardından %20 indirim yapılıyor. Fiyat kaç TL azalmıştır?", "4", "96"),
    ("100 TL’ye önce %20 zam, sonra ilk fiyatın %20’si kadar indirim yapılırsa son fiyat kaç TL?", "100", "96"),
    ("100 TL’ye önce %20 zam, sonra ilk fiyat üzerinden %20 indirim. İndirim miktarı nedir?", "20", "24"),
    ("100 TL'lik bir ürünün fiyatına önce %20 zam, ardından başlangıç fiyatının %20'si kadar indirim uygulanıyor. Son fiyat nedir?", "100", "96"),
    ("200 TL'lik bir ürüne önce %12,5 zam, sonra %10,5 indirim. Son fiyat kaç TL?", "201.375", "200"),
    ("200 TL'lik bir ürüne önce %12.5 zam, sonra %10.5 indirim. İndirim tutarı nedir?", "23.625", "96"),
    ("100,50 TL'ye önce %20 zam, sonra %20 indirim. Son fiyat kaç TL?", "96.48", "96"),
    ("100.50 TL'ye önce %20 zam, sonra %20 indirim. Son fiyat kaç TL?", "96.48", "96"),
    ("1.000,50 TL'ye önce %20 zam, sonra %20 indirim. Son fiyat kaç TL?", "960.48", "96"),
    ("100 TL’lik bir ürün önce %20 zamlanıyor, sonra yeni fiyatı üzerinden %20 indirime giriyor. Son fiyat kaç TL?", "96", "100"),
    ("40 TL’lik bir ürün önce %50 zamlanıyor. Yeni fiyat üzerinden %50 indirim yapılırsa son fiyat kaç TL olur?", "30", "20"),
    ("200 TL’lik bir çanta önce %10 zamlanıyor. Ardından yeni fiyatı üzerinden %10 indirim uygulanıyor. Kaç TL ödenir?", "198", "180"),
    ("60 TL. Önce %50 zam. Sonra %50 indirim. Son fiyat kaç TL?", "45", "60"),
    ("100 TL. Önce %20 zam. Yeni fiyata %20 indirim. Son fiyat kaç TL?", "96", "100"),
    ("300 TL için zam %15, ardından indirim %10. Son fiyat kaç TL?", "310.50", "300"),
    ("300 TL'ye %15 zam ve yeni fiyata %10 indirim yapılırsa fiyat kaç TL?", "310.50", "300"),
])
def test_explicit_targets_verify_exact_amounts(prompt, correct, wrong):
    # Use a decimal comma for fractional TL answers, consistent with Turkish numeric formatting.
    assert numeric_checker.arithmetic_issues(prompt, correct.replace(".", ",") + " TL", "answer") == []
    assert [issue.severity for issue in numeric_checker.arithmetic_issues(prompt, wrong + " TL", "answer")] == ["BLOCKED"]
    assert numeric_checker.successive_amount(prompt) == Decimal(correct)


@pytest.mark.parametrize("prompt", [
    "100 TL'ye önce %20 zam, sonra %20 indirim. Sonuç nedir?",
    "100 TL'ye önce %20 zam, sonra %20 indirim. Kaç TL?",
    "100 TL'ye önce %20 zam, sonra %20 indirim. Net değişim yüzde kaçtır?",
    "100 TL'ye önce %20 zam, sonra %20 indirim. İndirim tutarı kaç USD?",
    "100 TL'lik bir ürün %20 zamlanıyor, diğer bir ürün %20 indirime giriyor. Son fiyat kaç TL?",
    "100 TL'lik ürünler önce %20 zamlanıyor, sonra %20 indirime giriyor. Son fiyat kaç TL?",
    "100 TL'lik bir ürüne %20 zam ve 200 TL'lik başka ürüne %20 indirim. Son fiyat kaç TL?",
    "100 TL'ye %20 zam. Sonra 120 TL üzerinden %20 indirim. Son fiyat kaç TL?",
    "100 TL'ye önce %20 zam, sonra farklı bir fiyat üzerinden %20 indirim. Son fiyat kaç TL?",
    "100 TL'ye önce %20 zam, sonra %20 indirim yapılmıyor. Son fiyat kaç TL?",
    "100 TL'ye önce %12.3,4 zam, sonra %20 indirim. Son fiyat kaç TL?",
    "100 TL'ye önce %1,2,3 zam, sonra %20 indirim. İndirimli fiyat kaç TL?",
    "100 TL için %20 vergi ve %20 indirim. Son fiyat kaç TL?",
    "100 TL için %20 zam ve %20 vergi. Son fiyat kaç TL?",
    "100 TL'ye önce %20 zam, sonra %120 indirim. Son fiyat kaç TL?",
    "100 TL'ye önce %20 zam, sonra %10 indirim. Net azalma kaç TL?",
    "100 TL'ye önce %20 indirim, sonra %20 zam. İndirim sonrası fiyat kaç TL?",
    "100 TL'ye önce %20 indirim, sonra zamlı fiyat üzerinden %20 zam. Son fiyat kaç TL?",
    "100 TL'ye önce %1.000 zam, sonra %20 indirim. Son fiyat kaç TL?",
])
def test_unrecognized_or_ambiguous_targets_require_review(prompt):
    assert [issue.severity for issue in numeric_checker.arithmetic_issues(prompt, "96 TL", "answer")] == ["REVIEW"]
    assert numeric_checker.successive_amount(prompt) is None


def test_wrong_answer_unit_requires_review():
    prompt = "100 TL'ye önce %20 zam, sonra %20 indirim. Son fiyat kaç TL?"
    assert [issue.severity for issue in numeric_checker.arithmetic_issues(prompt, "96 USD", "answer")] == ["REVIEW"]


@pytest.mark.parametrize("key", ["201,375 TL", "201.375 TL"])
def test_fractional_price_agrees_with_workshop(key):
    from backend import tutor

    lesson = example()
    lesson.plain = lesson.reading = None
    lesson.initial.prompt = "200 TL'lik bir ürüne önce %12.5 zam, sonra %10.5 indirim. Son fiyat kaç TL?"
    lesson.initial.correct = key
    lesson.initial.explanation = "İki oranı sırayla uygula."
    tutor.check_lesson(lesson)
    issues = numeric_checker.arithmetic_issues(lesson.initial.prompt, key, "answer")
    assert [issue.severity for issue in issues] == (["REVIEW"] if "." in key else [])

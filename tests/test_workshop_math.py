from types import SimpleNamespace

import pytest

from backend.quality.numeric_checker import arithmetic_issues
from backend.quality.workshop_math import leaks_answer, math_issues, strip_question_number


def question(prompt, correct, wrong, explanation="Verilen işlemi adım adım uygula."):
    return SimpleNamespace(prompt=prompt, correct=correct, wrong=wrong, explanation=explanation)


@pytest.mark.parametrize("prompt, correct, wrong", [
    ("Soru 7: 1/2 + 1/4 kaçtır?", "3/4", ["2/4", "1/4"]),
    ("2) 1,2 × 3 kaçtır?", "3,6", ["3", "4"]),
    ("1. (2 + 3) × 4 kaçtır?", "20", ["14", "12"]),
    ("200 TL’nin %15’i kaç TL?", "30 TL", ["35 TL", "40 TL"]),
    ("200 TL'nin %15 oranındaki kısmı kaç TL?", "30 TL", ["35 TL", "40 TL"]),
    ("200 TL'lik bir ürüne önce %12.5 zam, sonra %10.5 indirim. Son fiyat kaç TL?",
     "201.375 TL", ["200 TL", "202 TL"]),
    ("100 USD önce %20 zam, sonra %20 indirim. Son fiyat kaç USD?", "96 USD", ["80 USD", "100 USD"]),
    ("5 kg kaç gram?", "5000", ["5", "500"]),
    ("5 kg kaç gram?", "5 kg", ["500 g", "500 kg"]),
    ("1 TL'ye önce %20 zam, sonra ilk fiyat üzerinden %20 indirim. Son fiyat kaç TL?",
     "1 TL", ["1.000 TL", "0,96 TL"]),
    ("2 / 3 kaçtır?", "0,67", ["0,2", "1"]),
    ("5-10 yaş grubunda kaç çocuk vardır?", "3", ["4", "5"]),
    ("Türkiye'nin başkenti hangi şehirdir?", "Ankara", ["İzmir", "Bursa"]),
])
def test_correct_or_uncertain_question_has_no_block(prompt, correct, wrong):
    assert math_issues(question(prompt, correct, wrong)) == []


@pytest.mark.parametrize("prompt, correct, wrong", [
    ("Soru 7: 1/2 + 1/4 kaçtır?", "1/2", ["3/4", "1/4"]),
    ("2) 1,2 × 3 kaçtır?", "4", ["3", "3,6"]),
    ("1. (2 + 3) × 4 kaçtır?", "14", ["20", "12"]),
    ("200 TL’nin %15’i kaç TL?", "30 USD", ["35 TL", "40 TL"]),
    ("200 TL'nin %15 oranındaki kısmı kaç TL?", "35 TL", ["30 TL", "40 TL"]),
    ("100 USD önce %20 zam, sonra %20 indirim. Son fiyat kaç USD?", "100 USD", ["80 USD", "96 USD"]),
    ("5 kg kaç gram?", "5 g", ["5000 g", "500 g"]),
    ("5 kg kaç gram?", "5000 TL", ["5000 g", "500 g"]),
    ("1/2 kaçtır?", "0,5", ["2/4", "1/3"]),
    ("1/2 kaçtır?", "%50", ["0,5", "1/3"]),
    ("5 kg kaç gram?", "5 kg", ["5000", "500 g"]),
    ("200 TL’nin %15’i kaç TL?", "30 TL", ["₺30", "40 TL"]),
    ("3 × 4 kaçtır?", "12", ["10,0", "10"]),
])
def test_incorrect_key_or_equivalent_options_block(prompt, correct, wrong):
    assert math_issues(question(prompt, correct, wrong))


@pytest.mark.parametrize("explanation, blocked", [
    ("2 + 3 = 5. Sonuç: 6.", True),
    ("2 + 3 = 5. Doğru cevap 6'dır.", True),
    ("1 + 2 = 3. Sonuç: 5.", False),
    ("İlk adım 1 + 2 = 3. Ardından kalan miktarı ekle.", False),
    ("2 + 4 = 6.", True),
    ("2 + 3 = 6. Sonuç: 5.", True),
])
def test_solution_conclusion_and_arithmetic(explanation, blocked):
    assert bool(math_issues(question("2 + 3 kaçtır?", "5", ["4", "6"], explanation))) == blocked


@pytest.mark.parametrize("text, answer, expected", [
    ("Sonuç 0,5 olur.", "1/2", True),
    ("Sonuç yüzde 50 olur.", "1/2", True),
    ("Sonuç 5000 g olur.", "5 kg", True),
    ("Sonuç ₺96,00 olur.", "96 TL", True),
    ("Sonuç 96 olur.", "96 TL", True),
    ("Sonuç 96 USD olur.", "96 TL", False),
    ("120,5 veya 12/30 kullan.", "5", False),
    ("12/3 kullan.", "3", False),
    ("Ankara başkenttir.", "Ankara", True),
    ("İstanbul'un anlamını araştır.", "İstanbul", True),
    ("Ankaralı öğrenciler.", "Ankara", False),
])
def test_transfer_answer_leaks(text, answer, expected):
    assert leaks_answer(text, answer) is expected


@pytest.mark.parametrize("text, expected", [
    ("Soru 12: 1/2 kaçtır?", "1/2 kaçtır?"),
    ("9) 1,5 × 2 kaçtır?", "1,5 × 2 kaçtır?"),
    ("4. 1.5 × 2 kaçtır?", "1.5 × 2 kaçtır?"),
    ("1.5 × 2 kaçtır?", "1.5 × 2 kaçtır?"),
    ("3. sınıfta kaç öğrenci var?", "3. sınıfta kaç öğrenci var?"),
])
def test_strip_question_prefix_preserves_decimal_and_ordinal(text, expected):
    assert strip_question_number(text) == expected


@pytest.mark.parametrize("equation, blocked", [
    ("1/2 = 50%", False),
    ("1/2 = %50", False),
    ("1/2 = 40%", True),
    ("1/2 = %40", True),
])
def test_legacy_equation_checker_preserves_percentage_unit(equation, blocked):
    assert any(issue.severity == "BLOCKED" for issue in arithmetic_issues("", equation, "explanation")) == blocked


def test_final_conversion_disagrees_with_key():
    assert math_issues(question("5 kg kaç gram?", "5000 g", ["500 g", "50 g"], "4 kg = 4000 g."))


def test_final_conversion_with_equivalent_unit_passes():
    assert math_issues(question("5 kg kaç gram?", "5 kg", ["500 g", "50 g"], "5 kg = 5000 g.")) == []


def test_three_place_decimal_solution_matches_independent_calculation():
    q = question("200 TL'lik bir ürüne önce %12.5 zam, sonra %10.5 indirim. Son fiyat kaç TL?",
                 "201.375 TL", ["200 TL", "202 TL"], "200 × 1,125 × 0,895 = 201.375 TL.")
    assert math_issues(q) == []


def test_undefined_fraction_cannot_be_the_answer():
    assert math_issues(question("1 + 2 kaçtır?", "1/0", ["3", "2"]))


@pytest.mark.parametrize("intro", ["Hadi birlikte çözelim: ", "Soru 9: Dikkat! ", "Bir sınıfta "])
def test_non_numeric_introduction_does_not_disable_checks(intro):
    assert math_issues(question(intro + "1/2 + 1/4 kaçtır?", "4/5", ["3/4", "1/4"]))
    assert math_issues(question(intro + "100 TL önce %20 zamlanıyor, sonra %20 indirim uygulanıyor. Son fiyat kaç TL?",
                                "88 TL", ["96 TL", "100 TL"]))

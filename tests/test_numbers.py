import unittest

from backend.quality.numeric_checker import arithmetic_issues, numeric_issues


class NumericTests(unittest.TestCase):
    def test_protected_amount_changes_block(self):
        cases = [
            ("Ücret 120 TL.", "Ücret 130 TL.", "120 TL"),
            ("Oran %25.", "Oran %20.", "%25"),
            ("Ağırlık 5 kg.", "Ağırlık 5 g.", "5 kg"),
            ("Tarih 15.12.2026.", "Tarih 16.12.2026.", "15.12.2026"),
            ("Tarih 15 Aralık 2026.", "Tarih 16 Aralık 2026.", "15 Aralık 2026"),
            ("Ücret 120 TL.", "Ücret henüz açıklanmadı.", "120 TL"),
            ("Ücret 120 TL.", "Ücret 1200 TL.", "120 TL"),
        ]
        for source, text, protected in cases:
            with self.subTest(protected=protected, text=text):
                findings = numeric_issues(source, text, [protected], "body")
                self.assertTrue(any(i.severity == "BLOCKED" and i.path == "body" for i in findings))

    def test_equivalent_turkish_formatting_is_accepted(self):
        cases = [
            ("Ücret 1.234,50 TL.", "Ücret 1234,5 ₺.", "1.234,50 TL"),
            ("Oran %25.", "Oran yüzde 25.", "%25"),
            ("Ağırlık 5 kg.", "Ağırlık 5000 g.", "5 kg"),
            ("Tarih 15.12.2026.", "Tarih 2026-12-15.", "15.12.2026"),
            ("Tarih 15 Aralık 2026.", "Tarih 15/12/2026.", "15 Aralık 2026"),
            ("Tarih 15 ARALIK 2026.", "Tarih 15/12/2026.", "15 ARALIK 2026"),
        ]
        for source, text, protected in cases:
            with self.subTest(protected=protected):
                self.assertEqual(numeric_issues(source, text, [protected], "body"), [])

    def test_unprotected_numeric_difference_requests_review(self):
        findings = numeric_issues("10 katılımcı vardı.", "11 katılımcı vardı.", [], "body")
        self.assertTrue(findings)
        self.assertTrue(all(i.severity == "REVIEW" for i in findings))

    def test_numeric_provenance_ignores_word_only_protection(self):
        self.assertEqual(numeric_issues("Kurul 10 kişi.", "Kurul 10 kişi.", ["Kurul"], "body"), [])

    def test_adapted_text_detects_wrong_equation_and_conversion(self):
        for text in ("2 + 3 = 6", "1 kg = 100 g"):
            with self.subTest(text=text):
                self.assertTrue(any(i.severity == "BLOCKED" for i in numeric_issues(text, text, [], "body")))


class ArithmeticTests(unittest.TestCase):
    def test_incorrect_inline_equations_block(self):
        for equation in ("2 + 3 = 6", "8 - 5 = 4", "2,5 × 4 = 11", "9 ÷ 3 = 2", "9 / 0 = 0"):
            with self.subTest(equation=equation):
                self.assertTrue(any(i.severity == "BLOCKED" for i in arithmetic_issues("", equation, "answer")))

    def test_correct_inline_equations_pass(self):
        for equation in ("2 + 3 = 5", "8 - 5 = 3", "2,5 × 4 = 10", "9 ÷ 3 = 3", "-6 / 3 = -2"):
            with self.subTest(equation=equation):
                self.assertEqual(arithmetic_issues("", equation, "answer"), [])

    def test_prompt_calculation_with_plain_answer(self):
        self.assertEqual(arithmetic_issues("12 * 3 kaçtır?", "36", "answer"), [])
        self.assertTrue(any(i.severity == "BLOCKED" for i in arithmetic_issues("12 * 3 kaçtır?", "35", "answer")))

    def test_unit_conversion(self):
        self.assertEqual(arithmetic_issues("5 kg kaç gram?", "5000 g", "answer"), [])
        self.assertTrue(any(i.severity == "BLOCKED" for i in arithmetic_issues("5 kg kaç gram?", "500 g", "answer")))
        self.assertTrue(any(i.severity == "BLOCKED" for i in arithmetic_issues("", "2 kg = 200 g", "answer")))
        self.assertEqual(arithmetic_issues("", "2 kg = 2000 g", "answer"), [])
        self.assertTrue(any(i.severity == "BLOCKED" for i in arithmetic_issues("5 kg kaç gram?", "4 kg = 4000 g", "answer")))

    def test_discount(self):
        prompt = "120 TL yüzde 25 indirim sonrası fiyat nedir?"
        self.assertEqual(arithmetic_issues(prompt, "90 TL", "answer"), [])
        self.assertTrue(any(i.severity == "BLOCKED" for i in arithmetic_issues(prompt, "95 TL", "answer")))
        self.assertEqual(arithmetic_issues("120 TL %25 indirim tutarı nedir?", "30 TL", "answer"), [])

    def test_parenthesized_calculations_use_exact_precedence(self):
        for prompt, answer in (
            ("(5 + 2) * 4 kaçtır?", "28"),
            ("(5 + 2) * 4 kaçtır?", "29"),
            ("12 / (2 + 4) kaçtır?", "2"),
            ("(2,5 + 1,5) × (-3) kaçtır?", "-12"),
            ("", "(2 + 3) * 4 = 21"),
            ("", "(5 - 2) × (3 + 1) = 12"),
        ):
            with self.subTest(prompt=prompt, answer=answer):
                findings = arithmetic_issues(prompt, answer, "answer")
                if answer in ("29", "(2 + 3) * 4 = 21"):
                    self.assertEqual([i.severity for i in findings], ["BLOCKED"])
                else:
                    self.assertEqual(findings, [])

    def test_ambiguous_and_bounded_expressions_require_review(self):
        for prompt in (
            "5 + 2 * 4 = ?", "(5 + 2 * 4 = ?", "(5 + 2) ** 4 = ?",
            "(5 + 2) / (4 - 4) = ?", "(" * 100 + "2 + 3" + ")" * 100 + " kaçtır?",
            "(2 + 3) * 4 ve (5 + 6) * 7 kaçtır?", "(2 + 3) x 4 kaçtır?", "(5 + ) kaçtır?",
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual([i.severity for i in arithmetic_issues(prompt, "5", "answer")], ["REVIEW"])
        self.assertEqual([i.severity for i in arithmetic_issues("", "1 + 2 * 3 = 7", "answer")], ["REVIEW"])
        self.assertEqual([i.severity for i in arithmetic_issues("", "(2 / 0) ** 2 = 0", "answer")], ["REVIEW"])
        self.assertEqual([i.severity for i in arithmetic_issues("", "(2 + 3) / (4 - 4) = 0", "answer")], ["BLOCKED"])

    def test_turkish_percentage_and_discount(self):
        for prompt, correct, wrong in (
            ("200 TL'nin %15'i kaç TL?", "30 TL", "40 TL"),
            ("200 TL’nin yüzde 15’i kaç TL?", "30 TL", "40 TL"),
            ("200'ün %15'i kaçtır?", "30", "40"),
            ("120 TL %25 indirimli fiyat nedir?", "90 TL", "30 TL"),
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual(arithmetic_issues(prompt, correct, "answer"), [])
                self.assertEqual([i.severity for i in arithmetic_issues(prompt, wrong, "answer")], ["BLOCKED"])
        for prompt in ("200 TL %15 indirim mi?", "200 TL'nin %15'i ve %20'si kaç TL?",
                       "120 TL %25 indirimli fiyat iken eski fiyat nedir?", "200 TL'nin %15'i kaç USD?"):
            with self.subTest(prompt=prompt):
                self.assertEqual([i.severity for i in arithmetic_issues(prompt, "30 TL", "answer")], ["REVIEW"])

    def test_dates_and_complex_expressions_are_not_false_blocks(self):
        for prompt, answer in (("Tarih: 15/12/2026", "15 Aralık 2026"), ("1 + 2 * 3 kaçtır?", "7"), ("", "1 + 2 * 3 = 7"), ("2020-2021 yılları arasında kaç yıl vardır?", "1"), ("5-10 aralığında kaç sayı vardır?", "6"), ("5-10 yaş grubunda kaç çocuk vardır?", "20")):
            with self.subTest(prompt=prompt, answer=answer):
                self.assertFalse(any(i.severity == "BLOCKED" for i in arithmetic_issues(prompt, answer, "answer")))

    def test_rounded_division_requires_review_instead_of_block(self):
        findings = arithmetic_issues("", "2 / 3 = 0,67", "answer")
        self.assertFalse(any(i.severity == "BLOCKED" for i in findings))
        self.assertTrue(findings)

import math
import random
import unittest
from fractions import Fraction as F

from backend.quality import math_engine as m


def call(op, *args):
    return m.execute_plan({"arac": op, "girdiler": list(map(str, args))})


class MotorTest(unittest.TestCase):
    def test_tools(self):
        for name, inputs, expected in [
            ("islem", ["(2,1+1/5)/3"], F(23, 30)),
            ("denklem", ["7x+3", "5x-5"], -4),
            ("turev", ["2x^3+4x-7", -2], 28),
            ("integral", ["2x-7", -3, 4], -42),
            ("deger", ["x^2+7x-9", -1], -15),
            ("log", [3, 243], 5),
            ("karekok", [729], 27),
            ("ebob", [54, 72], 18),
            ("ekok", [12, 18], 36),
            ("kombinasyon", [9, 2], 36),
            ("permutasyon", [7, 3], 210),
            ("ortalama", [5, 8, 9], F(22, 3)),
            ("aritmetik_dizi", [7, -2, 5], -1),
            ("geometrik_dizi", [3, "1/2", 4], F(3, 8)),
            ("dikdortgen_cevre", [8, 5], 26),
            ("olasilik", [7, 4], F(7, 11)),
            ("geri_koymadan_iki", [4, 6], F(2, 15)),
            ("cokgen", [19], 3060),
            ("pisagor", [9, 12], 15),
            ("mutlak", ["-4+1"], 3),
        ]:
            with self.subTest(op=name):
                self.assertEqual(call(name, *inputs), expected)

    def test_independent_numbers(self):
        rng = random.Random(61)
        for _ in range(100):
            a, b, x = rng.sample(range(2, 100), 3)
            self.assertEqual(m.solve(f"{a}x + {b} = {a * x + b} ise x kaçtır?").answer, x)
            self.assertEqual(m.solve(f"f(x)={a}x²+{b}x+1 ise f'({x}) kaçtır?").answer, 2 * a * x + b)
            self.assertEqual(
                m.solve(f"{b} ile {x} arasında {a}x+2 fonksiyonunun belirli integrali kaçtır?").answer,
                F((x - b) * (a * (x + b) + 4), 2),
            )
            self.assertEqual(
                m.solve(f"Dışbükey {a + 3} kenarlı çokgenin iç açı toplamı kaç derece?").answer, (a + 1) * 180
            )
            self.assertEqual(call("geri_koymadan_iki", a, b), F(math.comb(a, 2), math.comb(a + b, 2)))

    def test_no_execution(self):
        for s in (
            "abc",
            "open('dosya')",
            "2**4",
            "2^9999",
            "2//3",
            "1/0",
            "x",
            "1.234",
            "4²²",
            "0^0",
            "3" * 500,
            "1+" * 120,
        ):
            with self.subTest(expr=s), self.assertRaises(ValueError):
                call("islem", s)

    def test_unsupported(self):
        for s in (
            "",
            "Bir dikdörtgenin kısa kenarı 5. Çevresi kaç?",
            "Soru 3. 12+4 kaçtır? ayrıca 5 ekle",
            "Kenarları 2 cm ve 4 m olan dikdörtgenin alanı kaç m²?",
            "Bir üçgenin iki iç açısının her biri 95 derece. Kalan iç açı kaç derece?",
            "2x+1=2x+3 ise x kaçtır?",
            "√2 kaçtır?",
            "1 tabanında 3 sayısının logaritması kaçtır?",
        ):
            self.assertEqual(m.inspect_question(s)["durum"], "inceleme", s)

    def test_wrong_options(self):
        q = "Kenarları 25 ve 12 m olan dikdörtgenin çevresi kaç m?"
        for v, word in [(62, "Kısa"), (49, "Uzun"), (37, "komşu"), (300, "alan")]:
            result = m.inspect_question(q, "74", str(v))
            self.assertEqual(result["durum"], "eşleşti")
            self.assertIn(word, result["olasiliklar"][0]["olasilik"])
            self.assertEqual(m.calculate(result["olasiliklar"][0]["islem"]), v)
        self.assertEqual(m.inspect_question(q, "62", "44")["durum"], "çelişki")
        self.assertFalse(m.inspect_question(q, selected=44)["olasiliklar"])
        self.assertEqual(len(m.rectangle(3, 2).explain_choice("6")), 1)
        self.assertGreaterEqual(len(m.rectangle(4, 2).explain_choice("8")), 2)
        self.assertEqual(m.probability(3, 5).explain_choice("5/8")[0]["sonuc"], "5/8")

    def test_protect_plan(self):
        for op, args in [
            ("islem", ["1/0"]),
            ("turev", ["1/x", 2]),
            ("log", [2, 7]),
            ("ebob", [3, -2]),
            ("kombinasyon", [2, 3]),
            ("permutasyon", [1000, 800]),
            ("geometrik_dizi", [2, 2, 500]),
            ("inceleme", []),
            ("eval", ["1+1"]),
            ("denklem", ["x^2", "1"]),
        ]:
            with self.assertRaises(ValueError):
                call(op, *args)
        with self.assertRaises(ValueError):
            m.execute_plan({"arac": "islem", "girdiler": ["4"], "extra": True})

"""PAYDA • Kesin sayılar ve düşük dereceli polinomlar. Model kodu çalıştırılmaz."""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass
from fractions import Fraction as F


class Review(ValueError):
    """Çözüm hakkında kesin bir karar verilemedi."""


def need(ok, message="Bu biçim bağımsız doğrulanamıyor."):
    if not ok:
        raise Review(message)


def bounded(x):
    need(max(x.numerator.bit_length(), x.denominator.bit_length()) <= 1024, "Sayı sınırı aşıldı.")
    return x


def scalar(text):
    s = str(text).strip().replace("−", "-").replace(",", ".")
    need(
        len(s) <= 60 and re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|[0-9]+\s*/\s*[0-9]+)", s),
        "Tek bir kesin sayı bekleniyor.",
    )
    return F(re.sub(r"\s+", "", s))


def normalize(s):
    return " ".join(
        s.lower()
        .replace("\u0307", "")
        .replace("−", "-")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("·", "*")
        .replace("’", "'")
        .split()
    )


def poly(expr):
    """Katsayılar küçük dereceden büyüğe. Yalnız sabite bölüm tanımlıdır."""
    need(isinstance(expr, str) and 0 < len(expr) <= 180)
    need(not re.search(r"[²³][²³0-9]|[0-9][.][0-9]{3}(?![0-9])", expr), "Belirsiz üs veya binlik ayracı.")
    s = normalize(expr).replace("²", "^2").replace("³", "^3").replace(",", ".")
    need(re.fullmatch(r"[0-9x.+\s*/^()\-]+", s) and not re.search(r"\d{25}|//|\*\*|\(\)|\.\.", s))
    s = re.sub(r"(?<=[0-9)])(?=x|\()|(?<=x)(?=\()", "*", s.replace("^", "**"))
    try:
        tree = ast.parse(s, mode="eval")
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise Review("İfade çözümlenemedi.") from exc
    need(sum(1 for _ in ast.walk(tree)) <= 100)

    def trim(p):
        while len(p) > 1 and not p[-1]:
            p.pop()
        need(len(p) <= 10, "Polinom derecesi çok yüksek.")
        return [bounded(x) for x in p]

    def mul(a, b):
        r = [F(0)] * (len(a) + len(b) - 1)
        for i, x in enumerate(a):
            for j, y in enumerate(b):
                r[i + j] += x * y
        return trim(r)

    def visit(n):
        if isinstance(n, ast.Constant):
            return [scalar(ast.get_source_segment(s, n))]
        if isinstance(n, ast.Name) and n.id == "x":
            return [F(0), F(1)]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return [v * (-1 if isinstance(n.op, ast.USub) else 1) for v in visit(n.operand)]
        need(isinstance(n, ast.BinOp))
        a, b = visit(n.left), visit(n.right)
        if isinstance(n.op, (ast.Add, ast.Sub)):
            r = a + [F(0)] * max(0, len(b) - len(a))
            for i, v in enumerate(b):
                r[i] += v if isinstance(n.op, ast.Add) else -v
            return trim(r)
        if isinstance(n.op, ast.Mult):
            return mul(a, b)
        if isinstance(n.op, ast.Div):
            need(len(b) == 1 and b[0] != 0, "Sıfır veya değişken payda.")
            return trim([v / b[0] for v in a])
        if isinstance(n.op, ast.Pow):
            need(len(b) == 1 and b[0].denominator == 1 and 0 <= b[0] <= 32, "Üs aralık dışında.")
            need(b[0] or a != [0], "Sıfır üzeri sıfır inceleme gerektirir.")
            r = [F(1)]
            for _ in range(int(b[0])):
                r = mul(r, a)
            return r
        raise Review("Desteklenmeyen işlem.")

    return visit(tree.body)


def value(p, x):
    r = F(0)
    for a in reversed(p):
        r = bounded(r * x + a)
    return r


def calculate(expr):
    p = poly(expr)
    need(len(p) == 1 and "x" not in expr.lower(), "Sabit ifade gerekiyor.")
    return p[0]


def linear(lhs, rhs):
    p = poly(f"({lhs})-({rhs})")
    need(len(p) == 2, "Tek çözümlü doğrusal denklem gerekli.")
    x = bounded(-p[0] / p[1])
    need(value(poly(lhs), x) == value(poly(rhs), x))
    return x


def derivative(expr, x):
    p = poly(expr)
    return value([i * v for i, v in enumerate(p)][1:], x)


def integral(expr, start, end):
    prim = [F(0)] + [v / (i + 1) for i, v in enumerate(poly(expr))]
    return bounded(value(prim, end) - value(prim, start))


def intlog(b, n):
    need(b > 1 and n >= 1, "Logaritma aralığı desteklenmiyor.")
    k = 0
    while n > 1 and n % b == 0:
        k += 1
        n //= b
    need(n == 1, "Logaritma tam sayı değil.")
    return k


def root(n):
    need(n >= 0)
    t = math.isqrt(n)
    need(t * t == n, "Kök tam sayı değil.")
    return t


@dataclass(frozen=True)
class Proof:
    method: str
    expression: str
    answer: F
    # Her öğede olası işlem, açıklaması ve ayırt edici soru bulunur.
    alternatives: tuple = ()

    def explain_choice(self, choice):
        v = scalar(choice)
        if v == self.answer:
            return []
        return [
            {"islem": expr, "sonuc": str(v), "olasilik": why, "takip": question}
            for expr, why, question in self.alternatives
            if calculate(expr) == v
        ]


def arithmetic(name, expr, alternatives=()):
    return Proof(name, expr, calculate(expr), alternatives)


def rectangle(a, b):
    need(a > 0 and b > 0)
    a, b = sorted([a, b], reverse=True)
    alts = [
        (f"{a}+{b}", "Sadece komşu kenarlar toplanmış olabilir.", "Başlangıç noktasına geri döndün mü?"),
        (f"{a}*{b}", "Çevre yerine alan hesaplanmış olabilir.", "Sınırı mı ölçüyorsun, yüzeyi mi?"),
    ]
    if a != b:
        alts.extend(
            [
                (
                    f"{a}+{a}+{b}",
                    "Kısa kenarlardan biri atlanmış olabilir.",
                    "Dönüşte hangi kenarı henüz saymadın?",
                ),
                (
                    f"{b}+{b}+{a}",
                    "Uzun kenarlardan biri atlanmış olabilir.",
                    "İki uzun kenarı da hesaba kattın mı?",
                ),
                (
                    f"4*{a}",
                    "Tüm kenarlar uzun kenar kadar alınmış olabilir.",
                    "Karşılıklı kenarlarla komşu kenarlar aynı mı?",
                ),
                (
                    f"4*{b}",
                    "Tüm kenarlar kısa kenar kadar alınmış olabilir.",
                    "Uzun kenarları nasıl hesaba kattın?",
                ),
            ]
        )
    return arithmetic("Dikdörtgen çevresi", f"2*({a}+{b})", tuple(alts))


def probability(a, b):
    need(a > 0 and b > 0)
    return arithmetic(
        "Eş olasılıklı seçim",
        f"{a}/({a}+{b})",
        (
            (
                f"{b}/({a}+{b})",
                "Diğer grubun olasılığı hesaplanmış olabilir.",
                "Soruda hangi grup isteniyordu?",
            ),
            (
                f"{a}/{b}",
                "Tüm grup yerine diğer grup paydaya yazılmış olabilir.",
                "Payda bütün seçimleri içeriyor mu?",
            ),
        ),
    )


def solve(question):
    """Türkçe sınırlı dilbilgisi. Belirsiz metnin bir bölümünü eşleştirip kalanını atmaz."""
    need(isinstance(question, str) and 0 < len(question) <= 600)
    s = normalize(question).rstrip("?.").strip()
    s = re.sub(r"^soru [0-9]{1,3}[.):] ", "", s)
    need(not re.search(r"[0-9]{13,}", s))

    def match(pattern):
        return re.fullmatch(pattern, s)

    end = r"(?: kaçtır| kaç| nedir| kaç eder| işleminin sonucu kaçtır| değerini bul| işlemini hesapla)?"
    if m := match(r"([0-9 .,+*/^()²³\-]+?)" + end):
        expr = m[1].strip()
        need(re.search(r"[*/+^²³]|(?<=\d)\s*-", expr))
        return arithmetic("Aritmetik", expr)
    if m := match(
        r"([0-9x .,+*/^()²³\-]+)=([0-9x .,+*/^()²³\-]+?)\s*(?:ise |denkleminde )?x(?: kaçtır| kaç| nedir| değerini bul)"
    ):
        lhs, rhs = m[1].strip(), m[2].strip()
        return Proof("Doğrusal denklem", f"{lhs}={rhs}", linear(lhs, rhs))
    if m := match(r"([fpgh])\(x\)\s*=\s*([0-9x .,+*/^()²³\-]+?)\s*(?:ise |[.,] )?\1('?)\((-?[0-9]+)\)" + end):
        expr = m[2].strip()
        x = scalar(m[4])
        return Proof(
            "Türev" if m[3] else "Fonksiyon", s, derivative(expr, x) if m[3] else value(poly(expr), x)
        )
    if m := match(
        r"(-?\d+) ile (-?\d+) arasında ([0-9x .,+*/^()²³\-]+?) fonksiyonunun belirli integrali" + end
    ):
        return Proof("Belirli integral", s, integral(m[3], scalar(m[1]), scalar(m[2])))
    if m := match(
        r"(?:dışbükey )?(\d+) (?:kenarlı çokgenin|genin) iç açı(?:ları|larının)? toplamı kaç derece"
    ):
        n = int(m[1])
        need(n >= 3)
        return arithmetic("Çokgen iç açı toplamı", f"({n}-2)*180")
    if m := match(r"(\d+) tabanında (\d+) sayısının logaritması" + end):
        return Proof("Tam logaritma", s, F(intlog(int(m[1]), int(m[2]))))
    if m := match(r"(ebob|ekok)\((\d+)\s*[,;]\s*(\d+)\)" + end):
        a, b = int(m[2]), int(m[3])
        need(a > 0 and b > 0)
        return Proof(m[1].upper(), s, F((math.gcd if m[1] == "ebob" else math.lcm)(a, b)))
    if m := match(r"(\d+) sayısının (\d+) ile bölümünden kalan" + end):
        a, b = int(m[1]), int(m[2])
        need(b > 0)
        return Proof("Kalan", s, F(a % b))
    if m := match(r"√(\d+)" + end):
        return Proof("Karekök", s, F(root(int(m[1]))))
    if m := match(
        r"(?:kenar (?:uzunlukları )?|kenarları )?(\d+)(?: (?:cm|m))? ve (\d+) (cm|m) (?:(?:olan|kenarlı) )?(?:bir )?dikdörtgenin (çevresi|alanı) kaç (cm²|m²|cm|m|santimetredir|metredir)"
    ):
        a, b = int(m[1]), int(m[2])
        unit = m[3]
        need(
            a > 0
            and b > 0
            and (s.startswith(f"{a} ve") or not re.search(rf"{a} (?:cm|m) ve ", s) or f"{a} {unit} ve" in s)
        )
        if m[4] == "alanı":
            need(m[5] == unit + "²")
            return arithmetic("Dikdörtgen alanı", f"{a}*{b}")
        need(m[5] in (unit, "santimetredir" if unit == "cm" else "metredir"))
        return rectangle(a, b)
    if m := match(
        r"(?:dikdörtgen bir parkur|dikdörtgen) (\d+) m uzunluğunda ve (\d+) m genişliğindedir\. parkurun kenarlarını izleyerek bir tur koşan kişi kaç metre yol alır"
    ):
        return rectangle(int(m[1]), int(m[2]))
    if m := match(r"bir dikdörtgenin boyu (\d+) cm, eni (\d+) cm\. çevre uzunluğu kaç cm"):
        return rectangle(int(m[1]), int(m[2]))
    if m := match(
        r"bir torbada (\d+) (\w+) ve (\d+) (\w+) top var\. tüm topların seçilme şansı eşitse rastgele çekilen topun (\w+) gelme olasılığı"
        + end
    ):
        need(m[2] != m[4] and m[5] in (m[2], m[4]))
        a, b = int(m[1]), int(m[3])
        return probability(a, b) if m[5] == m[2] else probability(b, a)
    if m := match(r"(\d+) saat (\d+) dakika kaç dakikadır"):
        return arithmetic("Dakika", f"{m[1]}*60+{m[2]}")
    if m := match(r"(\d+(?:, \d+)+) sayılarının aritmetik ortalaması" + end):
        vals = m[1].split(", ")
        return arithmetic("Ortalama", "(" + "+".join(vals) + f")/{len(vals)}")
    if m := match(
        r"(yarıçapı|çapı) (\d+) cm olan (çemberin çevresi kaç cm|dairenin alanı kaç cm²)\? π\s*=\s*(\d+(?:[,.]\d+)?) al"
    ):
        r = F(int(m[2]), 2 if m[1] == "çapı" else 1)
        pi = scalar(m[4])
        need(r > 0 and pi > 0)
        return arithmetic(
            "Çember" if m[3].startswith("çember") else "Daire",
            f"2*{pi}*({r})" if m[3].startswith("çember") else f"{pi}*({r})^2",
        )
    if m := match(r"(\d+) sayısının %(\d+) kadarı" + end):
        return arithmetic("Yüzde", f"{m[1]}*{m[2]}/100")
    if m := match(r"(\d+) kişiden iki kişilik ekip kaç yolla oluşturulur"):
        n = int(m[1])
        need(n >= 2)
        return arithmetic("Sırasız seçim", f"{n}*({n}-1)/2")
    if m := match(r"(\d+) aday arasından farklı bir başkan ve yardımcı kaç şekilde seçilir"):
        n = int(m[1])
        need(n >= 2)
        return arithmetic("Sıralı seçim", f"{n}*({n}-1)")
    if m := match(
        r"ilk terimi (-?\d+), ortak (farkı|oranı) (-?\d+) olan (aritmetik|geometrik) dizinin (\d+)\. terimi"
        + end
    ):
        need((m[2], m[4]) in (("farkı", "aritmetik"), ("oranı", "geometrik")))
        return Proof("Dizi", s, execute_plan({"arac": m[4] + "_dizi", "girdiler": [m[1], m[3], m[5]]}))
    if m := match(
        r"([fpgh])\(x\)\s*=\s*([0-9x .,+*/^()²³\-]+?)\s*(?:ve |[,.] )([fpgh])\(x\)\s*=\s*([0-9x .,+*/^()²³\-]+?)\.\s*([fpgh])\(([fpgh])\((-?\d+)\)\)"
        + end
    ):
        funcs = {m[1]: poly(m[2]), m[3]: poly(m[4])}
        need(len(funcs) == 2 and m[5] in funcs and m[6] in funcs)
        return Proof("Bileşke", s, value(funcs[m[5]], value(funcs[m[6]], scalar(m[7]))))
    if m := match(r"([fpgh])\(x\)\s*=\s*([0-9x .,+*/^()²³\-]+?)\.\s*\1(?:⁻¹|\^\(-1\))\((-?\d+)\)" + end):
        return Proof("Ters fonksiyon", s, linear(m[2], m[3]))
    if m := match(
        r"p\(x\)\s*=\s*([0-9x .,+*/^()²³\-]+?) polinomunun x\s*([+-])\s*(\d+) ile bölümünden kalan" + end
    ):
        p = poly(m[1])
        x = int(m[3]) * (-1 if m[2] == "+" else 1)
        return Proof("Polinom kalanı", f"P({x})", value(p, F(x)))
    if m := match(
        r"(?:bir )?üçgenin iki iç açısının her biri (\d+) derece\. (?:kalan iç|üçüncü) açı kaç derece(?:dir)?"
    ):
        a = int(m[1])
        need(0 < a < 90)
        return arithmetic("Üçgende açı", f"180-2*{a}")
    if m := match(r"tabanı (\d+) (cm|m), o tabana yüksekliği (\d+) \2 olan üçgenin alanı kaç \2²"):
        a, b = int(m[1]), int(m[3])
        need(a * b > 0)
        return arithmetic("Üçgen alanı", f"{a}*{b}/2")
    if m := match(r"dik kenarları (\d+) ve (\d+) (cm|m) olan (?:dik )?üçgenin hipotenüsü kaç \3"):
        a, b = int(m[1]), int(m[2])
        need(a * b > 0)
        return Proof("Pisagor", f"√({a}²+{b}²)", F(root(a * a + b * b)))
    if m := match(
        r"dik üçgende bir dar açının karşı kenarı (\d+), hipotenüs(?:ü)? (\d+)\. açının sinüsü" + end
    ):
        a, b = int(m[1]), int(m[2])
        need(0 < a < b)
        return arithmetic("Sinüs", f"{a}/{b}")
    if m := match(
        r"dik silindirin yarıçapı (\d+), yüksekliği (\d+) (cm|m)\. hacim kaç \3³\? π\s*=\s*(\d+(?:[,.]\d+)?) al"
    ):
        r, h, pi = int(m[1]), int(m[2]), scalar(m[4])
        need(r * h * pi > 0)
        return arithmetic("Silindir hacmi", f"{pi}*{r}^2*{h}")
    if m := match(
        r"\((-?\d+),\s*(-?\d+)\) ve \((-?\d+),\s*(-?\d+)\) noktalarından geçen doğrunun eğimi" + end
    ):
        a, b, c, d = map(int, m.groups())
        need(c != a)
        return arithmetic("Eğim", f"({d}-({b}))/({c}-({a}))")
    if m := match(r"(\d+) eş verimli işçi bir işi (\d+) günde yapıyor\. (\d+) işçi aynı işi kaç günde yapar"):
        a, b, c = map(int, m.groups())
        need(a * b * c > 0)
        return arithmetic("Ters orantı", f"{a}*{b}/{c}")
    if m := match(r"(\d+) ([a-zçğıöşü]+) (\d+) tl ise (\d+) \2 kaç tl\? birim fiyat sabit"):
        a, b, c = int(m[1]), int(m[3]), int(m[4])
        need(a > 0)
        return arithmetic("Doğru orantı", f"{b}*{c}/{a}")
    if m := match(
        r"(\d+) (?:gömlek|tişört), (\d+) pantolon ve (\d+) çift ayakkabıdan birer seçim kaç şekilde yapılır"
    ):
        a, b, c = map(int, m.groups())
        return arithmetic("Çarpma yoluyla sayma", f"{a}*{b}*{c}")
    if m := match(
        r"her litresinde (\d+) g tuz bulunan (\d+) litre çözeltiye (\d+) litre su eklenirse litre başına kaç gram tuz olur\? hacimler toplanıyor"
    ):
        a, b, c = map(int, m.groups())
        need(b > 0)
        return arithmetic("Karışım", f"{a}*{b}/({b}+{c})")
    if m := match(r"(\d+) sayısında (birler|onlar|yüzler|binler) basamağının basamak değeri" + end):
        place = {"birler": 1, "onlar": 10, "yüzler": 100, "binler": 1000}[m[2]]
        n = int(m[1])
        need(n >= place or place == 1)
        return Proof("Basamak değeri", s, F(n // place % 10 * place))
    if m := match(r"(\d+)! ?/ ?(\d+)!" + end):
        a, b = map(int, m.groups())
        need(max(a, b) <= 150)
        return Proof("Faktöriyel", s, F(math.factorial(a), math.factorial(b)))
    if m := match(r"\|([0-9 .,+*/^()²³\-]+)\|(?:\s*([+-])\s*\|([0-9 .,+*/^()²³\-]+)\|)?" + end):
        a = calculate(m[1])
        if m[2]:
            b = calculate(m[3])
            sign = 1 if m[2] == "+" else -1
            return Proof(
                "Mutlak değer",
                s,
                abs(a) + sign * abs(b),
                (
                    (
                        f"({a}){m[2]}({abs(b)})",
                        "İlk işaret aynen kullanılmış olabilir.",
                        "İlk terim bir yön mü uzaklık mı?",
                    ),
                ),
            )
        return Proof(
            "Mutlak değer",
            s,
            abs(a),
            (
                (f"({a})", "İşaret aynen korunmuş olabilir.", "Uzaklık negatif olabilir mi?"),
                (
                    f"2*({abs(a)})",
                    "Karşıt iki nokta arası ölçülmüş olabilir.",
                    "Mesafeyi hangi noktadan ölçtün?",
                ),
            ),
        )
    if m := match(
        r"kısa kenarı (\d+) m ve uzun kenarı (\d+) m olan dikdörtgen bir bahçenin etrafına tek sıra tel çekiliyor\. kaç metre tel gerekir"
    ):
        need(0 < int(m[1]) < int(m[2]))
        return rectangle(int(m[1]), int(m[2]))
    if m := match(
        r"([0-9x .,+*/^()²³\-]+?)\s*=\s*0 denkleminin (büyük kökü|küçük kökü|negatif kökü|pozitif kökü|kökleri çarpımı|kökleri toplamı)"
        + end
    ):
        p = poly(m[1])
        need(len(p) == 3)
        c, b, a = p
        disc = b * b - 4 * a * c
        need(disc >= 0)
        if m[2] == "kökleri çarpımı":
            return Proof("Kök çarpımı", s, c / a)
        if m[2] == "kökleri toplamı":
            return Proof("Kök toplamı", s, -b / a)
        d = F(root(disc.numerator), root(disc.denominator))
        lo, hi = sorted([(-b - d) / (2 * a), (-b + d) / (2 * a)])
        need(lo < hi)
        if m[2] == "negatif kökü":
            need(lo < 0 <= hi)
        if m[2] == "pozitif kökü":
            need(lo <= 0 < hi)
        answer, other = (lo, hi) if m[2] in ("küçük kökü", "negatif kökü") else (hi, lo)
        return Proof(
            "Kök seçimi",
            s,
            answer,
            ((str(other), "Diğer kök seçilmiş olabilir.", "Soru hangi özelliğe sahip kökü istiyor?"),),
        )

    raise Review("Soru otomatik doğrulama kapsamı dışında.")


def inspect_question(question, answer=None, selected=None):
    try:
        proof = solve(question)
    except (ValueError, ArithmeticError, TypeError) as exc:
        return {"durum": "inceleme", "neden": str(exc)}
    result = {
        "durum": "hesaplandı",
        "yontem": proof.method,
        "islem": proof.expression,
        "sonuc": str(proof.answer),
    }
    if answer is not None:
        try:
            result["durum"] = "eşleşti" if scalar(answer) == proof.answer else "çelişki"
        except (ValueError, ArithmeticError):
            result["durum"] = "inceleme"
    if selected is not None:
        try:
            result["olasiliklar"] = proof.explain_choice(selected)
        except (ValueError, ArithmeticError):
            result["olasiliklar"] = []
        if not result["olasiliklar"]:
            result["takip"] = "Sonuca ulaşırken hangi işlemi yaptın?"
    return result


# Kullanıcı metni ve model çıktısı bu sınırlı işlemlerin dışına çıkamaz.
TOOLS = {
    "islem": ["ifade"],
    "denklem": ["sol", "sag"],
    "turev": ["polinom", "nokta"],
    "integral": ["polinom", "alt", "ust"],
    "deger": ["polinom", "nokta"],
    "ebob": ["a", "b"],
    "ekok": ["a", "b"],
    "log": ["taban", "sayi"],
    "karekok": ["sayi"],
    "kombinasyon": ["n", "k"],
    "permutasyon": ["n", "k"],
    "ortalama": ["sayi1", "sayi2", "..."],
    "aritmetik_dizi": ["ilk", "fark", "sira"],
    "geometrik_dizi": ["ilk", "oran", "sira"],
    "dikdortgen_cevre": ["kenar1", "kenar2"],
    "olasilik": ["istenen", "diger"],
    "geri_koymadan_iki": ["istenen", "diger"],
    "cokgen": ["kenar_sayisi"],
    "pisagor": ["dik_kenar1", "dik_kenar2"],
    "mutlak": ["ifade"],
    "inceleme": [],
}


def execute_plan(plan):
    """Hesabın kesin olması modelin seçtiği formülün doğru olduğunu göstermez."""
    need(type(plan) is dict and set(plan) == {"arac", "girdiler"}, "Plan şeması hatalı.")
    op, values = plan["arac"], plan["girdiler"]
    need(isinstance(op, str) and op in TOOLS and op != "inceleme", "Geçerli işlem planı yok.")
    need(isinstance(values, list) and all(isinstance(v, str) and 0 < len(v) <= 150 for v in values))
    need(
        1 <= len(values) <= 30 if op == "ortalama" else len(values) == len(TOOLS[op]),
        "Parametre sayısı hatalı.",
    )
    if op == "islem":
        return calculate(values[0])
    if op == "mutlak":
        return abs(calculate(values[0]))
    if op == "denklem":
        return linear(*values)
    if op in ("turev", "deger", "integral"):
        p = values[0]
        x = scalar(values[1])
        if op == "integral":
            return integral(p, x, scalar(values[2]))
        return derivative(p, x) if op == "turev" else value(poly(p), x)
    args = list(map(scalar, values))
    if op == "ortalama":
        return bounded(sum(args) / len(args))
    if op == "dikdortgen_cevre":
        return rectangle(*args).answer
    if op in ("geometrik_dizi", "aritmetik_dizi"):
        a, d, n = args
        need(n.denominator == 1 and 1 <= n <= 100)
        return bounded(a + (n - 1) * d if op == "aritmetik_dizi" else a * d ** (int(n) - 1))
    need(all(x.denominator == 1 and 0 <= x <= 10**12 for x in args))
    nums = list(map(int, args))
    a = nums[0]
    if op == "karekok":
        return F(root(a))
    if op == "cokgen":
        need(a >= 3)
        return F((a - 2) * 180)
    b = nums[1]
    if op == "olasilik":
        need(a + b > 0)
        return F(a, a + b)
    if op == "geri_koymadan_iki":
        need(a + b >= 2)
        return F(a * (a - 1), (a + b) * (a + b - 1))
    if op in ("kombinasyon", "permutasyon"):
        need(0 <= b <= a <= 150)
        return F(math.comb(a, b) if op == "kombinasyon" else math.perm(a, b))
    need(a > 0 and b > 0)
    if op == "pisagor":
        return F(root(a * a + b * b))
    if op == "log":
        return F(intlog(a, b))
    if op == "ebob":
        return F(math.gcd(a, b))
    if op == "ekok":
        return F(math.lcm(a, b))
    raise Review("Tanımsız araç.")

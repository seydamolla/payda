"""Eğitim ve doğrulama kaydını denetle. İnternet veya GPU gerekmez."""

import hashlib
import json
import random
import re
import unicodedata
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from pairs import make_pairs

HOME = Path(__file__).resolve().parent
COUNTS = {"solve": 300, "repair": 350, "workshop": 200, "audit": 100, "special": 50}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def norm(text):
    s = unicodedata.normalize("NFKC", text.casefold()).replace("\u0307", "").replace("−", "-")
    return re.sub(r"\s+", "", s).strip("?.!")


def number(text):
    s = str(text).strip().replace("−", "-").replace(",", ".")
    s = re.sub(r"\s*/\s*", "/", s)
    check(
        len(s) <= 128 and re.fullmatch(r"[+-]?(?:[0-9]+/[0-9]+|[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", s),
        "sayı biçimi",
    )
    return Fraction(s)


def support(y, x):
    check(isinstance(y, dict) and set(y) == {"ad", "note", "hint", "follow_up"}, "destek şeması")
    check(all(isinstance(v, str) and v.strip() for v in y.values()), "destek metni")
    check(len(y["ad"]) <= 180 and 4 <= len(y["note"]) <= 520, "uzunluk")
    opts = [x[k] for k in ("seçilen_yanlış", "doğru", "diğer_yanlış") if k in x]
    check(norm(y["ad"]) not in map(norm, opts), "şık adı")
    for field in ("hint", "follow_up"):
        s = y[field].strip()
        check(re.fullmatch(r'[^0-9%.!?？":;]{8,105}[?]', s), "soru biçimi")
        check(
            not any(
                re.search(r"(?<!\w)" + re.escape(s0.casefold()) + r"(?!\w)", s.casefold()) for s0 in opts
            ),
            "şık sızıntısı",
        )
    check(len(y["hint"].split()) <= 9, "uzun ipucu")
    check(norm(y["hint"]) not in {norm(t) for t in [*x["önceki_sorular"], y["follow_up"]]}, "tekrar")


def valid_math(y):
    check(isinstance(y, dict) and set(y) == {"durum", "cevap", "aciklama"}, "çözüm şeması")
    check(all(isinstance(v, str) for v in y.values()) and y["aciklama"].strip(), "alan türü")
    check(y["durum"] in {"cozuldu", "eksik", "tanimsiz", "celiskili"}, "durum")
    if y["durum"] == "cozuldu":
        number(y["cevap"])
    else:
        check(y["cevap"] == "", "çözümsüz cevap")


def question(r):
    text = r["messages"][1]["content"]
    return text if r["task"] in ("solve", "special") else json.loads(text)["soru"]


def validate(row):
    m = row["messages"]
    check(row["task"] in COUNTS and row["id"] and row["group"] and row["approved"] is False, "kimlik")
    check([s["role"] for s in m] == ["system", "user", "assistant"], "roller")
    for v in m:
        t = v["content"]
        check(t.strip() and not re.search(r"<\||</?think>", t), "kontrol dizisi")
    y = json.loads(m[2]["content"])
    if row["task"] in ("repair", "workshop"):
        x = json.loads(m[1]["content"])
        support(y, x)
        if row["task"] == "repair":
            check(
                len({norm(x[k]) for k in ("seçilen_yanlış", "doğru", "diğer_yanlış")}) == 3,
                "seçenek tekrarı",
            )
        else:
            check(
                set(x)
                == {
                    "önceki_sorular",
                    "kanıt",
                    "hedef",
                    "soru",
                    "seçilen_yanlış",
                    "istenen",
                    "önceki",
                    "alan",
                    "hata",
                },
                "atölye girdi şeması",
            )
    else:
        valid_math(y)
        check((row["task"] == "special") == (y["durum"] != "cozuldu"), "durum eşleşmesi")
        if row["task"] == "audit":
            proposal = json.loads(m[1]["content"])["öneri"]
            expected = "Öneri doğru." if number(proposal) == number(y["cevap"]) else "Öneri yanlış."
            check(y["aciklama"].startswith(expected), "öneri değerlendirmesi")


def digest(rows):
    return hashlib.sha256(
        json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def load():
    def read(name):
        return [json.loads(s) for s in (HOME / name).read_text("utf-8-sig").splitlines() if s.strip()]

    train = read("seed.jsonl")
    valid = read("valid.jsonl")
    prompt = next(r for r in train if r["task"] == "repair")["messages"][0]["content"]
    train.extend(make_pairs(prompt))
    random.Random(8421).shuffle(train)
    check(Counter(r["task"] for r in train) == COUNTS, "eğitim dağılımı")
    check(Counter(r["task"] for r in valid) == {"solve": 64, "repair": 12}, "doğrulama dağılımı")
    all_rows = train + valid
    check(len({r["id"] for r in all_rows}) == len(all_rows), "tekrar eden kimlik")
    groups = defaultdict(list)
    seen = set()
    for r in all_rows:
        try:
            validate(r)
        except Exception as e:
            raise ValueError(f"{r['id']} • {e}") from e
        q = norm(question(r))
        choice = (
            json.loads(r["messages"][1]["content"])["seçilen_yanlış"]
            if r["task"] in ("repair", "workshop")
            else ""
        )
        check((q, norm(choice)) not in seen, "tekrar eden soru ve seçim")
        seen.add((q, norm(choice)))
        groups[q].append(r["group"])
    for key in (lambda r: r["group"], lambda r: norm(question(r))):
        check({key(r) for r in train}.isdisjoint(key(r) for r in valid), "doğrulama sızıntısı")
    check(all(len(set(v)) == 1 for v in groups.values()), "aynı soru birden fazla grupta")
    print(f"Eğitim {len(train)} kayıt, {len(groups) - len(valid)} ayrı soru. Doğrulama {len(valid)} kayıt.")
    print("Dağılım", dict(Counter(r["task"] for r in train)))
    return train, valid


if __name__ == "__main__":
    for rows in load():
        print("SHA256", digest(rows))

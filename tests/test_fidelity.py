from backend.quality.validator import validate

SOURCE = "Okul kütüphanesinde ilk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi."
GOAL = "İki miktarı karşılaştır ve farkı açıkla."
CTX = dict(sources={"B1": SOURCE}, protected=["32", "45"], goal=GOAL)
Q = dict(id="q1", source_id="B1", skill=GOAL,
         prompt="İlk hafta 32, ikinci hafta 45 kitap verildi. Hangi hafta daha fazla? Farkı açıkla.")
DATA = dict(subject="Matematik", title="Kütüphanede iki hafta", instruction="İki sayıyı karşılaştır.",
            adapted_text=SOURCE, questions=[Q], answers={"q1":"İkinci hafta, 13 kitap fazla."})


def test_library_mutations():
    assert validate(DATA, CTX).status == "READY"
    for change in [dict(adapted_text=SOURCE.replace("45","54")),
                   dict(questions=[Q | {"prompt": Q["prompt"].replace("45","54")}]),
                   dict(answers={"q1":"İkinci hafta, 14 kitap fazla."})]:
        result = validate(DATA | change, CTX)
        errors = [i for i in result.issues if i.severity == "BLOCKED"]
        assert errors and errors[0].source_id == "B1" and errors[0].source_line == 1
        assert errors[0].question_id == "q1" and errors[0].expected in ("45", "13")
    assert validate(DATA | dict(instruction="32 ve 54 sayısını karşılaştır."), CTX).status != "READY"


def test_conflicting_explanation_and_direct_hint():
    wrong = DATA | dict(answers={"q1":"14 kitap fazla. 45 − 32 = 13."})
    assert validate(wrong, CTX).status == "BLOCKED"
    leaked = DATA | dict(questions=[Q | {"hint":"Fark 13 kitaptır."}])
    assert validate(leaked, CTX).status == "BLOCKED"
    vague = DATA | dict(answers={"q1":"Farkı bulmak için çıkar."})
    assert validate(vague, CTX).status == "REVIEW"


def test_references_and_omissions():
    context = CTX | {"sources": {"B1": SOURCE, "B2": "Diğer sınıfta 54 kitap var."}}
    wrong = Q | {"prompt": Q["prompt"].replace("45","54")}
    assert validate(DATA | dict(questions=[wrong]),context).status == "BLOCKED"
    short = Q | {"prompt": "Hangi hafta daha fazla? Farkı açıkla."}
    assert validate(DATA | dict(questions=[short]),CTX).status == "READY"
    assert validate(DATA | dict(instruction="1. Oku. 2. Farkı açıkla."),CTX).status == "READY"
    assert validate(DATA | dict(questions=[Q | {"hint":"İkinci hafta 54 kitap verildi."}]),CTX).status == "BLOCKED"


def test_swapped_values_and_ambiguous_change():
    swap = SOURCE.replace("32", "XX").replace("45", "32").replace("XX", "45")
    assert validate(DATA | dict(adapted_text=swap), CTX).status == "BLOCKED"
    assert validate(DATA | dict(instruction="32 ve 54 sayısını karşılaştır.",
                                questions=[Q, Q | {"id":"q2"}], answers={"q1":"13","q2":"13"}),
                    CTX).status == "REVIEW"
    for answer in ["45 − 32 = 14", "İkinci hafta 14 kitap fazla. Çünkü 45 daha büyük."]:
        assert validate(DATA | dict(answers={"q1":answer}), CTX).status != "READY"


def test_source_unit_date_prompt_key_and_compare_diff():
    # SOURCE_UNIT positive & negative
    u_ctx = dict(sources={"B1": "Çanta 120 TL fiyatla satılıyor."}, protected=["120 TL"],
                 goal="Yüzde hesapla.")
    u_ok = dict(subject="Matematik", title="Fiyat", instruction="Soruyu çöz.",
                adapted_text=u_ctx["sources"]["B1"],
                questions=[dict(id="q1", source_id="B1", skill="Fiyat",
                                prompt="120 TL fiyat üzerinden %25 indirimli fiyat kaç TL olur?")],
                answers={"q1": "90 TL"})
    assert validate(u_ok, u_ctx).status == "READY"
    u_bad = u_ok | {"questions": [u_ok["questions"][0] | {
        "prompt": "120 USD fiyat üzerinden %25 indirimli fiyat kaç TL olur?"}]}
    res_u = validate(u_bad, u_ctx)
    assert res_u.status == "BLOCKED"
    assert any(i.code == "SOURCE_UNIT" and i.expected == "120 TL" for i in res_u.issues)

    # Conversion question must NOT trigger SOURCE_UNIT
    c_ctx = dict(sources={"B1": "Parkur 3 km uzunluğundadır."}, protected=["3 km"],
                 goal="Birim dönüştür.")
    c_ok = dict(subject="Matematik", title="Parkur", instruction="Parkuru incele.",
                adapted_text=c_ctx["sources"]["B1"],
                questions=[dict(id="q1", source_id="B1", skill="Dönüşüm", prompt="3 km kaç m eder?")],
                answers={"q1": "3000 m"})
    assert not any(i.code == "SOURCE_UNIT" for i in validate(c_ok, c_ctx).issues)

    # SOURCE_DATE positive & negative
    d_ctx = dict(sources={"B1": "Cumhuriyet 29 Ekim 1923 tarihinde ilan edildi."},
                 protected=["29 Ekim 1923"], goal="Tarihi belirle.")
    d_ok = dict(subject="Tarih", title="Cumhuriyet", instruction="Tarihi incele.",
                adapted_text=d_ctx["sources"]["B1"],
                questions=[dict(id="q1", source_id="B1", skill="Tarih",
                                prompt="Cumhuriyet hangi tarihte ilan edildi?")],
                answers={"q1": "29 Ekim 1923"})
    assert validate(d_ok, d_ctx).status == "READY"
    d_bad_date = d_ok | {"instruction": "29 Ekim 1924 tarihini temel al."}
    res_d = validate(d_bad_date, d_ctx)
    assert res_d.status == "BLOCKED"
    assert any(i.code == "SOURCE_DATE" and i.expected == "29 Ekim 1923" for i in res_d.issues)

    # PROMPT_KEY non-equation verbatim answer leak
    d_leak = d_ok | {"questions": [d_ok["questions"][0] | {
        "prompt": "Cumhuriyet 29 Ekim 1923 tarihinde mi ilan edilmedi?"}]}
    res_l = validate(d_leak, d_ctx)
    assert res_l.status == "BLOCKED"
    assert any(i.code == "PROMPT_KEY" for i in res_l.issues)

    # DIFFERENCE_KEY with 'karşılaştır' goal
    m_ctx = dict(sources={"B1": "İlk grup 12 mavi kare, ikinci grup 18 sarı üçgen yerleştirdi."},
                 protected=["12", "18"], goal="Parça sayılarını karşılaştır.")
    m_bad = dict(subject="Görsel Sanatlar", title="Mozaik", instruction="Sayıları incele.",
                 adapted_text=m_ctx["sources"]["B1"],
                 questions=[dict(id="q1", source_id="B1", skill="Karşılaştırma",
                                 prompt="İlk grup 12, ikinci grup 18 parça yerleştirdi. İki grup arasındaki fark kaçtır?")],
                 answers={"q1": "8"})
    res_m = validate(m_bad, m_ctx)
    assert res_m.status == "BLOCKED"
    assert any(i.code == "DIFFERENCE_KEY" and i.expected == "6" for i in res_m.issues)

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

import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import tutor

R="/api/v1/learn"

@pytest.fixture
def browser(tmp_path):
    with TestClient(create_app(tmp_path/"workshop.db"),base_url="http://localhost") as c:
        yield c

def publish(c):
    payload={"lesson":c.get(R+"/example").json(),"name":"8-A","approved":True}
    result=c.post(R+"/publish",json=payload)
    assert result.status_code==201,result.text
    return result.json()

def answer(c,d,text,confidence="sure"):
    return c.post(R+"/answer",headers={"x-attempt":d["id"]},json=dict(step=d["step"],choice=d["question"]["options"].index(text),confidence=confidence))

def test_classroom(browser):
    c=browser
    r=publish(c)
    path=R+"/rooms/"+r["code"]
    owner={"x-owner":r["key"]}
    assert c.get(path,headers={"x-owner":"guess"}).status_code==403
    for choice,route in [("30 TL","strategy"),("15 TL","foundation")]:
        first=c.post(path+"/join").json()
        assert set(first["question"])=={"options","prompt"}
        assert set(first)=={"id","step","question","skill","feedback"}
        probe=answer(c,first,"100 TL").json()
        assert probe["step"]=="probe"
        assert answer(c,first,"100 TL").status_code==409
        final=answer(c,probe,choice).json()
        assert final["feedback"]["route"]==route
        assert final["step"]=="transfer"
        assert answer(c,final,"198 TL").json()["step"]=="done"
        assert answer(c,final,"198 TL").status_code==409
    stats=c.get(path,headers=owner).json()
    assert stats["routes"]=={"foundation":1,"strategy":1}
    assert stats["initial"]==0 and stats["transfer"]==stats["confident_errors"]==2
    assert c.delete(path,headers={"x-owner":"guess"}).status_code==403
    assert c.delete(path,headers=owner).is_success
    assert c.post(path+"/join").status_code==404

@pytest.mark.parametrize("confidence,step",[("sure","transfer"),("guess","probe"),("unsure","probe")])
def test_solo(browser,confidence,step):
    d=browser.post(R+"/solo").json()
    assert answer(browser,d,"96 TL",confidence).json()["step"]==step

def test_gate(browser):
    lesson=tutor.example().model_dump()
    data=dict(name="8A",approved=False,lesson=lesson)
    assert browser.post(R+"/publish",json=data).status_code==409
    data["approved"]=True
    lesson["strategy"]="Son sorunun cevabı: 198 TL"
    assert browser.post(R+"/publish",json=data).status_code==422
    data["lesson"]=tutor.example().model_dump()
    data["lesson"]["transfer"].update(correct="A",wrong=["B","C"])
    assert browser.post(R+"/publish",json=data).status_code==422

def test_document_and_ai(browser,monkeypatch):
    c=browser
    text="Oran ve yüzde işlemleri"
    assert c.post("/api/documents/extract",data={"text":text}).json()["pages"][0]["text"]==text
    monkeypatch.setattr(tutor,"generate",lambda source,goal:tutor.example())
    assert c.post(R+"/draft",json=dict(source=text,goal="Yüzde")).is_success
    assert "correct" not in c.post(R+"/solo",json=dict(source=text,goal="Yüzde")).json()["question"]
    assert c.get("/atolye/").is_success


def _make_state():
    lesson = tutor.example()
    questions = {}
    for step in ("initial", "probe", "transfer"):
        q = getattr(lesson, step)
        options = [q.correct, *q.wrong]
        questions[step] = {
            "public": {"prompt": q.prompt, "options": options},
            "correct": 0,
            "explanation": q.explanation,
        }
    return {
        "skill": lesson.skill,
        "step": "initial",
        "scores": {},
        "confidence": {},
        "questions": questions,
        "foundation": lesson.foundation,
        "strategy": lesson.strategy,
        "route": None,
    }


def test_two_students_same_wrong_answer_branch_with_supports_and_mixed_report(browser):
    c = browser
    ex = tutor.example()
    r = publish(c)
    path = R + "/rooms/" + r["code"]
    owner = {"x-owner": r["key"]}

    s1 = c.post(path + "/join").json()
    s2 = c.post(path + "/join").json()
    mid_stats = c.get(path, headers=owner).json()
    assert mid_stats["started"] == 2 and mid_stats["completed"] == 0

    # Student 1: 100 TL (sure) -> probe -> 30 TL -> strategy -> transfer 198 TL (correct)
    s1_probe = answer(c, s1, "100 TL", "sure").json()
    assert s1_probe["step"] == "probe"
    assert "correct" not in s1_probe["question"] and "explanation" not in s1_probe["question"]
    s1_transfer = answer(c, s1_probe, "30 TL", "sure").json()
    assert s1_transfer["step"] == "transfer"
    assert s1_transfer["feedback"]["route"] == "strategy"
    assert s1_transfer["feedback"]["support"] == ex.strategy
    assert "correct" not in s1_transfer["question"] and "explanation" not in s1_transfer["question"]
    s1_done = answer(c, s1_transfer, "198 TL", "sure").json()
    assert s1_done["step"] == "done"
    assert s1_done["scores"] == {"initial": False, "probe": True, "transfer": True}
    assert s1_done["suggestion"] == "Pekiştirmek için yarın benzer bir soru çöz."

    partial = c.get(path, headers=owner).json()
    assert partial["started"] == 2 and partial["completed"] == 1
    assert partial["routes"] == {"strategy": 1}

    # Student 2: 100 TL (sure) -> probe -> 15 TL -> foundation -> transfer 200 TL (wrong)
    s2_probe = answer(c, s2, "100 TL", "sure").json()
    assert s2_probe["step"] == "probe"
    s2_transfer = answer(c, s2_probe, "15 TL", "sure").json()
    assert s2_transfer["step"] == "transfer"
    assert s2_transfer["feedback"]["route"] == "foundation"
    assert s2_transfer["feedback"]["support"] == ex.foundation
    s2_done = answer(c, s2_transfer, "200 TL", "sure").json()
    assert s2_done["step"] == "done"
    assert s2_done["scores"] == {"initial": False, "probe": False, "transfer": False}
    assert s2_done["suggestion"] == "Başka bir örnekte tekrar dene."

    stats = c.get(path, headers=owner).json()
    assert stats["started"] == 2 and stats["completed"] == 2
    assert stats["initial"] == 0 and stats["transfer"] == 1
    assert stats["confident_errors"] == 2
    assert stats["routes"] == {"strategy": 1, "foundation": 1}


@pytest.mark.parametrize("confidence", ["unsure", "guess"])
def test_wrong_low_confidence_routes_to_probe_without_confident_error(browser, confidence):
    c = browser
    r = publish(c)
    path = R + "/rooms/" + r["code"]
    owner = {"x-owner": r["key"]}

    first = c.post(path + "/join").json()
    probe = answer(c, first, "100 TL", confidence).json()
    assert probe["step"] == "probe"
    transfer = answer(c, probe, "15 TL", confidence).json()
    assert transfer["feedback"]["route"] == "foundation"
    done = answer(c, transfer, "198 TL", confidence).json()
    assert done["step"] == "done"

    stats = c.get(path, headers=owner).json()
    assert stats["confident_errors"] == 0
    assert stats["routes"] == {"foundation": 1}
    assert stats["transfer"] == 1


def test_direct_path_skips_probe_end_to_end(browser):
    c = browser
    r = publish(c)
    path = R + "/rooms/" + r["code"]
    owner = {"x-owner": r["key"]}

    first = c.post(path + "/join").json()
    transfer = answer(c, first, "96 TL", "sure").json()
    assert transfer["step"] == "transfer"
    assert transfer["feedback"]["route"] == "direct"
    assert "support" not in transfer["feedback"]
    done = answer(c, transfer, "198 TL", "sure").json()
    assert done["step"] == "done"
    assert set(done["scores"]) == {"initial", "transfer"}
    assert "probe" not in done["scores"]

    stats = c.get(path, headers=owner).json()
    assert stats["initial"] == 1 and stats["transfer"] == 1
    assert stats["confident_errors"] == 0
    assert stats["routes"] == {"direct": 1}


@pytest.mark.parametrize(
    "init_conf,probe_choice,expected_route",
    [
        ("unsure", "30 TL", "strategy"),
        ("unsure", "15 TL", "foundation"),
        ("guess", "30 TL", "strategy"),
        ("guess", "15 TL", "foundation"),
    ],
)
def test_correct_low_confidence_enters_probe_and_completes_transfer(browser, init_conf, probe_choice, expected_route):
    c = browser
    ex = tutor.example()
    first = c.post(R + "/solo").json()
    probe = answer(c, first, "96 TL", init_conf).json()
    assert probe["step"] == "probe"
    transfer = answer(c, probe, probe_choice, "unsure").json()
    assert transfer["step"] == "transfer"
    assert transfer["feedback"]["route"] == expected_route
    expected_support = ex.strategy if expected_route == "strategy" else ex.foundation
    assert transfer["feedback"]["support"] == expected_support
    assert ex.initial.explanation in transfer["feedback"]["note"]
    assert ex.probe.explanation in transfer["feedback"]["note"]

    done = answer(c, transfer, "198 TL", "sure").json()
    assert done["step"] == "done"
    assert done["scores"]["initial"] is True
    assert done["scores"]["probe"] is (expected_route == "strategy")
    assert done["scores"]["transfer"] is True
    # Solo attempt is deleted once completed, so replay returns 404.
    assert answer(c, transfer, "198 TL", "sure").status_code == 404


def test_advance_step_guards_and_invalid_payloads(browser):
    from fastapi import HTTPException
    from backend.learning import Reply, advance

    state = _make_state()
    with pytest.raises(HTTPException) as exc:
        advance(state, Reply(step="transfer", choice=0, confidence="sure"))
    assert exc.value.status_code == 409
    assert state["step"] == "initial" and state["scores"] == {}

    advance(state, Reply(step="initial", choice=1, confidence="sure"))
    assert state["step"] == "probe"
    advance(state, Reply(step="probe", choice=0, confidence="sure"))
    assert state["step"] == "transfer"
    with pytest.raises(HTTPException) as exc2:
        advance(state, Reply(step="probe", choice=0, confidence="sure"))
    assert exc2.value.status_code == 409
    assert state["step"] == "transfer"

    advance(state, Reply(step="transfer", choice=0, confidence="sure"))
    assert state["step"] == "done"
    with pytest.raises(HTTPException) as exc3:
        advance(state, Reply(step="transfer", choice=0, confidence="sure"))
    assert exc3.value.status_code == 409

    # API payload validation: invalid choice or confidence -> 422
    first = browser.post(R + "/solo").json()
    for bad_payload in (
        {"step": "initial", "choice": -1, "confidence": "sure"},
        {"step": "initial", "choice": 3, "confidence": "sure"},
        {"step": "initial", "choice": True, "confidence": "sure"},
        {"step": "initial", "choice": 0, "confidence": "maybe"},
    ):
        resp = browser.post(R + "/answer", headers={"x-attempt": first["id"]}, json=bad_payload)
        assert resp.status_code == 422, bad_payload


def test_example_support_texts_quality_and_no_transfer_leak():
    import re

    ex = tutor.example()
    assert ex.foundation.strip() and ex.strategy.strip()
    assert ex.foundation.casefold() != ex.strategy.casefold()
    assert "yüzde" in ex.foundation.casefold()
    assert "başlangıç" in ex.strategy.casefold() and "yeni tutar" in ex.strategy.casefold()

    forbidden_labels = ("kolay", "bep", "tanı", "disleksi", "kesin eksiklik")
    for text in (ex.foundation, ex.strategy):
        low = text.casefold()
        for label in forbidden_labels:
            assert not re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", low), label

    transfer_key = ex.transfer.correct.casefold()
    transfer_num = re.search(r"\d+", transfer_key).group(0)
    for field_name, text in (
        ("foundation", ex.foundation),
        ("strategy", ex.strategy),
        ("initial.explanation", ex.initial.explanation),
        ("probe.explanation", ex.probe.explanation),
    ):
        assert transfer_key not in text.casefold(), field_name
        assert not re.search(r"(?<!\d)" + re.escape(transfer_num) + r"(?!\d)", text), field_name


@pytest.mark.parametrize("field", ["initial", "probe"])
def test_publish_rejects_transfer_answer_in_earlier_explanation(browser, field):
    lesson = tutor.example().model_dump()
    lesson[field]["explanation"] += " Benzer örnekte 198 TL bulunur."
    response = browser.post(R + "/publish", json={"name": "8-A", "approved": True, "lesson": lesson})
    assert response.status_code == 422
    assert "daha önce" in response.json()["detail"]


def test_publish_rejects_identical_support(browser):
    lesson = tutor.example().model_dump()
    lesson["strategy"] = lesson["foundation"]
    response = browser.post(R + "/publish", json={"name": "8-A", "approved": True, "lesson": lesson})
    assert response.status_code == 422
    assert "farklı" in response.json()["detail"]


@pytest.mark.parametrize("correct,status", [("348 TL", 422), ("310,50 TL", 201)])
def test_publish_compares_currency_key_with_worked_equation(browser, correct, status):
    lesson = tutor.example().model_dump()
    lesson["initial"] = {
        "prompt": "300 TL'ye %15 zam ve yeni fiyata %10 indirim yapılırsa fiyat kaç TL?",
        "correct": correct,
        "wrong": ["300 TL", "310,50 TL" if correct == "348 TL" else "348 TL"],
        "explanation": "300 × 1,15 × 0,90 = 310,50 TL.",
    }
    response = browser.post(R + "/publish", json={"name": "8-A", "approved": True, "lesson": lesson})
    assert response.status_code == status
    if status == 422:
        assert "uyuşmuyor" in response.json()["detail"]

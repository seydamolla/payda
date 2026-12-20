import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import tutor
from tests.lesson_fixture import example

R="/api/v1/learn"
SOLO_DRAFT = {
    "source": "Ardışık yüzde değişimlerinde her yeni yüzde bir önceki ara tutara uygulanır. 100 TL önce %20 artınca 120 TL, sonra %20 azalınca 96 TL olur.",
    "goal": "Ardışık yüzde değişimleri",
}

@pytest.fixture
def browser(tmp_path):
    with TestClient(create_app(tmp_path/"workshop.db"),base_url="http://localhost") as c:
        yield c

def publish(c):
    # These tests explicitly cover lessons published before the reading extension.
    lesson = example().model_dump()
    for field in ("plain", "reading", "misconceptions"):
        lesson.pop(field, None)
    for step in ("initial", "probe", "transfer"):
        lesson[step].pop("wrong_tags", None)
    payload = {"lesson": lesson, "name": "8-A", "approved": True}
    result=c.post(R+"/publish",json=payload)
    assert result.status_code==201,result.text
    return result.json()

def answer(c,d,text,confidence="sure"):
    return c.post(R+"/answer",headers={"x-attempt":d["id"]},json=dict(step=d["step"],choice=d["question"]["options"].index(text),confidence=confidence))

def test_example_endpoint_removed(browser):
    assert browser.get(R + "/example").status_code == 404


@pytest.mark.parametrize("payload", [None, {}, {"source": "   ", "goal": "Yüzde"}, {"source": "Yüzde işlemleri"}])
def test_solo_requires_source_and_goal(browser, payload):
    assert browser.post(R + "/solo", json=payload).status_code == 422


def test_publish_rejects_example_lesson(browser):
    lesson = example().model_dump()
    lesson["generation_method"] = "example"
    assert browser.post(R + "/publish", json=dict(name="8-A", approved=True, lesson=lesson)).status_code == 422


def test_existing_example_classroom_can_still_be_joined(browser, tmp_path):
    import json
    import sqlite3

    room = publish(browser)
    with sqlite3.connect(tmp_path / "workshop.db") as conn:
        stored = conn.execute("SELECT lesson FROM classrooms WHERE code = ?", (room["code"],)).fetchone()
        lesson = json.loads(stored[0])
        lesson["generation_method"] = "example"
        conn.execute("UPDATE classrooms SET lesson = ? WHERE code = ?", (json.dumps(lesson), room["code"]))
    response = browser.post(R + "/rooms/" + room["code"] + "/join")
    assert response.status_code == 200
    assert response.json()["question"]["prompt"] == lesson["initial"]["prompt"]


@pytest.fixture
def solo_generation(monkeypatch):
    def generate(source, goal):
        assert source == SOLO_DRAFT["source"]
        assert goal == SOLO_DRAFT["goal"]
        lesson = example()
        lesson.generation_method = "llm"
        return lesson

    monkeypatch.setattr(tutor, "generate", generate)


def test_solo_generation_failure_creates_no_attempt(browser, monkeypatch, tmp_path):
    import sqlite3
    from fastapi import HTTPException

    def unavailable(source, goal):
        raise HTTPException(503, "Yerel model kullanılamıyor.")

    monkeypatch.setattr(tutor, "generate", unavailable)
    response = browser.post(R + "/solo", json=SOLO_DRAFT)
    assert response.status_code == 503
    with sqlite3.connect(tmp_path / "workshop.db") as conn:
        assert conn.execute("SELECT count(*) FROM practice").fetchone()[0] == 0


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
def test_solo(browser,solo_generation,confidence,step):
    d=browser.post(R+"/solo",json=SOLO_DRAFT).json()
    assert answer(browser,d,"96 TL",confidence).json()["step"]==step

def test_gate(browser):
    lesson=example().model_dump()
    data=dict(name="8A",approved=False,lesson=lesson)
    assert browser.post(R+"/publish",json=data).status_code==409
    data["approved"]=True
    lesson["strategy"]="Son sorunun cevabı: 198 TL"
    assert browser.post(R+"/publish",json=data).status_code==422
    data["lesson"]=example().model_dump()
    data["lesson"]["transfer"].update(correct="A",wrong=["B","C"])
    assert browser.post(R+"/publish",json=data).status_code==422

def test_document_and_ai(browser,solo_generation):
    c=browser
    text=SOLO_DRAFT["source"]
    assert c.post("/api/documents/extract",data={"text":text}).json()["pages"][0]["text"]==text
    draft = c.post(R+"/draft",json=SOLO_DRAFT)
    assert draft.status_code == 200
    assert draft.json()["generation_method"] == "llm"
    assert "correct" not in c.post(R+"/solo",json=SOLO_DRAFT).json()["question"]
    assert c.get("/atolye/").is_success


def _make_state():
    lesson = example()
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
    ex = example()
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
def test_correct_low_confidence_enters_probe_and_completes_transfer(browser, solo_generation, init_conf, probe_choice, expected_route):
    c = browser
    ex = example()
    first = c.post(R + "/solo", json=SOLO_DRAFT).json()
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


def test_advance_step_guards_and_invalid_payloads(browser, solo_generation):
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
    first = browser.post(R + "/solo", json=SOLO_DRAFT).json()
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

    ex = example()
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
    lesson = example().model_dump()
    lesson[field]["explanation"] += " Benzer örnekte 198 TL bulunur."
    response = browser.post(R + "/publish", json={"name": "8-A", "approved": True, "lesson": lesson})
    assert response.status_code == 422
    assert "daha önce" in response.json()["detail"]


def test_publish_rejects_identical_support(browser):
    lesson = example().model_dump()
    lesson["strategy"] = lesson["foundation"]
    response = browser.post(R + "/publish", json={"name": "8-A", "approved": True, "lesson": lesson})
    assert response.status_code == 422
    assert "farklı" in response.json()["detail"]


@pytest.mark.parametrize("correct,status", [("348 TL", 422), ("310,50 TL", 201)])
def test_publish_compares_currency_key_with_worked_equation(browser, correct, status):
    lesson = example().model_dump()
    lesson["initial"] = {
        "prompt": "300 TL'ye %15 zam ve yeni fiyata %10 indirim yapılırsa fiyat kaç TL?",
        "correct": correct,
        "wrong": ["300 TL", "310,50 TL" if correct == "348 TL" else "348 TL"],
        "explanation": "300 × 1,15 × 0,90 = 310,50 TL.",
    }
    lesson.update(plain=None, reading=None)
    # The multi-factor worked equation is flagged for teacher review even when the key is computable.
    response = browser.post(R + "/publish", json={"name": "8-A", "approved": True, "lesson": lesson, "reviewed": ["initial"]})
    assert response.status_code == status
    if status == 422:
        assert "uyuşmuyor" in response.json()["detail"]


@pytest.fixture
def reading_workshop(tmp_path, monkeypatch):
    from pydantic import Field, model_validator

    from backend import learning
    from backend.schemas import Input

    # Until the shared models land, exercise the API with a test-only contract.
    if not {"plain", "reading", "misconceptions"} <= tutor.Lesson.model_fields.keys() or (
        "wrong_tags" not in tutor.Question.model_fields
    ):
        class TaggedQuestion(tutor.Question):
            wrong_tags: list[str] | None = Field(default=None, min_length=2, max_length=2)

            @model_validator(mode="after")
            def distinct_tags(self):
                if self.wrong_tags is not None and len(set(self.wrong_tags)) != 2:
                    raise ValueError("Etiketler farklı olmalı.")
                return self

        class TaggedMisconception(Input):
            ad: tutor.Short
            note: tutor.Text

        class TaggedLesson(tutor.Lesson):
            initial: TaggedQuestion
            probe: TaggedQuestion
            transfer: TaggedQuestion
            misconceptions: dict[str, TaggedMisconception] | None = None
            plain: TaggedQuestion | None = None
            reading: tutor.Text | None = None

            @model_validator(mode="after")
            def require_reading(self):
                if self.plain is not None and self.reading is None:
                    raise ValueError("Sade soru için okuma desteği gerekli.")
                return self

        class TaggedPublish(learning.Publish):
            lesson: TaggedLesson

        monkeypatch.setattr(tutor, "Lesson", TaggedLesson)
        monkeypatch.setattr(learning, "Publish", TaggedPublish)

    db = tmp_path / "reading.sqlite"
    with TestClient(create_app(db), base_url="http://localhost") as client:
        yield client, db


def _reading_lesson(*, tagged=True, plain=True):
    lesson = {
        "skill": "İki sayıyı toplama",
        "initial": {
            "prompt": "Bir kutuda 16 kalem var. 7 kalem eklenirse toplam kaç kalem olur?",
            "correct": "23",
            "wrong": ["21", "25"],
            "explanation": "16 + 7 = 23.",
        },
        "probe": {
            "prompt": "5 artı 2 kaç eder?",
            "correct": "7",
            "wrong": ["8", "9"],
            "explanation": "5 + 2 = 7.",
        },
        "transfer": {
            "prompt": "24 artı 8 kaç eder?",
            "correct": "32",
            "wrong": ["30", "34"],
            "explanation": "24 + 8 = 32.",
        },
        "foundation": "Sayı doğrusunda ilk sayıdan başla.",
        "strategy": "Önce onlukları, ardından birlikleri topla.",
    }
    if tagged:
        lesson["initial"]["wrong_tags"] = ["Y1", "Y2"]
        lesson["probe"]["wrong_tags"] = ["Y3", "Y2"]
        lesson["misconceptions"] = {
            "Y1": {"ad": "Eksik toplama", "note": "Birlikleri yeniden say."},
            "Y2": {"ad": "Fazla toplama", "note": "Eklenen birlikleri yeniden say."},
            "Y3": {"ad": "Bir fazlasını ekleme", "note": "Eklenen miktarı kontrol et."},
        }
    if plain:
        lesson["plain"] = {**lesson["initial"], "prompt": "16 + 7 kaç?"}
        lesson["reading"] = "Sorunun verdiği iki sayıyı sırayla bul."
    return tutor.Lesson.model_validate(lesson).model_dump(exclude_none=True)


def _reading_room(client, *, tagged=True, plain=True):
    lesson = _reading_lesson(tagged=tagged, plain=plain)
    response = client.post(R + "/publish", json={"name": "8-A", "lesson": lesson, "approved": True})
    assert response.status_code == 201, response.text
    room = response.json()
    return R + "/rooms/" + room["code"], {"X-Owner": room["key"]}


def _reading_answer(client, attempt, option, *, listened=False, confidence="sure"):
    response = client.post(
        R + "/answer",
        headers={"X-Attempt": attempt["id"]},
        json={
            "step": attempt["step"],
            "choice": attempt["question"]["options"].index(option),
            "confidence": confidence,
            "listened": listened,
        },
    )
    assert response.status_code == 200
    return response.json()


def test_tagged_report_counts_shuffled_initial_options(reading_workshop, monkeypatch):
    from backend.learning import secrets

    def reverse_options(_rng, options):
        options.reverse()

    monkeypatch.setattr(secrets.SystemRandom, "shuffle", reverse_options)
    client, _ = reading_workshop
    path, owner = _reading_room(client)
    reviews = []
    for wrong in ("21", "25", "21"):
        initial = client.post(path + "/join").json()
        assert initial["question"]["options"] == ["25", "21", "23"]
        assert set(initial["question"]) == {"prompt", "options"}
        reviews.append(_reading_answer(client, initial, wrong, listened=True))
    pending = client.get(path, headers=owner).json()
    assert pending["listened"] == 0

    for index, review in enumerate(reviews):
        if index == 1:  # This student has listened but has not finished.
            continue
        transfer = _reading_answer(client, review, "23", listened=True)
        assert _reading_answer(client, transfer, "32")["step"] == "done"

    report = client.get(path, headers=owner).json()
    assert report["completed"] == 2
    assert report["wrong_choices"] == [
        {"id": "Y1", "ad": "Eksik toplama", "count": 2},
        {"id": "Y2", "ad": "Fazla toplama", "count": 1},
    ]
    assert report["routes"] == {"reading": 2}
    assert report["listened"] == 2  # Count completed attempts, not listen events.


def test_plain_correct_selects_reading_and_prunes_attempt(reading_workshop):
    import json
    import sqlite3

    client, db = reading_workshop
    path, owner = _reading_room(client)
    initial = client.post(path + "/join").json()
    plain = _reading_answer(client, initial, "21")
    assert plain["step"] == "plain"
    assert plain["feedback"]["note"] == "Aynı soruyu daha kısa soralım."
    transfer = _reading_answer(client, plain, "23", listened=True)
    assert transfer["step"] == "transfer"
    assert transfer["feedback"]["route"] == "reading"
    assert transfer["feedback"]["support"] == "Sorunun verdiği iki sayıyı sırayla bul."
    assert transfer["feedback"]["note"] == "16 + 7 = 23."
    finished = _reading_answer(client, transfer, "32")
    assert finished["scores"] == {"initial": False, "plain": True, "transfer": True}
    assert client.get(path, headers=owner).json()["listened"] == 1

    with sqlite3.connect(db) as conn:
        state = json.loads(conn.execute("SELECT state FROM practice").fetchone()[0])
    assert set(state) == {"step", "scores", "route", "confidence", "tags", "listened"}
    assert state["tags"] == {"initial": "Y1"}
    assert state["listened"] == {"plain": True}


def test_plain_incorrect_falls_back_to_probe(reading_workshop):
    client, _ = reading_workshop
    path, _ = _reading_room(client)
    plain = _reading_answer(client, client.post(path + "/join").json(), "21")
    probe = _reading_answer(client, plain, "21")
    assert probe["step"] == "probe"
    assert probe["feedback"]["note"] == "Ön bilgiyi kısa bir soruyla kontrol edelim."
    assert _reading_answer(client, probe, "7")["feedback"]["route"] == "strategy"


@pytest.mark.parametrize("confidence,step", [("sure", "transfer"), ("unsure", "probe")])
def test_correct_initial_bypasses_plain(reading_workshop, confidence, step):
    client, _ = reading_workshop
    path, _ = _reading_room(client)
    initial = client.post(path + "/join").json()
    assert _reading_answer(client, initial, "23", confidence=confidence)["step"] == step


def test_legacy_activity_and_pre_feature_attempt(reading_workshop):
    import json
    import sqlite3

    client, db = reading_workshop
    path, owner = _reading_room(client, tagged=False, plain=False)
    initial = client.post(path + "/join").json()
    with sqlite3.connect(db) as conn:
        raw = conn.execute("SELECT state FROM practice").fetchone()[0]
        state = json.loads(raw)
        for field in ("tags", "listened", "reading"):
            state.pop(field)
        for question in state["questions"].values():
            question.pop("tags")
        conn.execute("UPDATE practice SET state = ?", (json.dumps(state),))
    probe = _reading_answer(client, initial, "21")
    assert probe["step"] == "probe"
    transfer = _reading_answer(client, probe, "8")
    assert transfer["feedback"]["route"] == "foundation"
    assert _reading_answer(client, transfer, "32")["step"] == "done"

    with sqlite3.connect(db) as conn:
        state = json.loads(conn.execute("SELECT state FROM practice").fetchone()[0])
        del state["tags"], state["listened"]
        conn.execute("UPDATE practice SET state = ?", (json.dumps(state),))
    report = client.get(path, headers=owner).json()
    assert report["routes"] == {"foundation": 1}
    assert report["started"] == report["completed"] == report["transfer"] == 1
    assert "wrong_choices" not in report and "listened" not in report


def test_tagged_room_rejects_another_room_owner(reading_workshop):
    client, _ = reading_workshop
    path, _ = _reading_room(client)
    _, other_owner = _reading_room(client)
    assert client.get(path, headers=other_owner).status_code == 403


def test_report_counts_only_initial_tags(reading_workshop):
    import json
    import sqlite3

    client, db = reading_workshop
    path, owner = _reading_room(client)
    plain = _reading_answer(client, client.post(path + "/join").json(), "21")
    probe = _reading_answer(client, plain, "21")
    transfer = _reading_answer(client, probe, "8")
    assert transfer["feedback"]["route"] == "foundation"
    assert _reading_answer(client, transfer, "32")["step"] == "done"

    with sqlite3.connect(db) as conn:
        state = json.loads(conn.execute("SELECT state FROM practice").fetchone()[0])
    assert state["tags"] == {"initial": "Y1", "plain": "Y1", "probe": "Y3"}
    report = client.get(path.lower(), headers=owner).json()
    assert report["wrong_choices"] == [{"id": "Y1", "ad": "Eksik toplama", "count": 1}]
    assert report["wrong_choices_by_step"]["initial"] == report["wrong_choices"]
    assert report["wrong_choices_by_step"]["probe"] == [
        {"id": "Y3", "ad": "Bir fazlasını ekleme", "count": 1}
    ]


def test_mixed_case_classroom_code(browser, monkeypatch, tmp_path):
    import sqlite3
    from backend import learning

    monkeypatch.setattr(learning.secrets, "token_hex", lambda n: "ab12cd34")
    room = publish(browser)
    path = R + "/rooms/%20ab12cd34%20"
    headers = {"X-Owner": room["key"]}
    assert browser.post(path + "/join").status_code == 200
    assert browser.get(path, headers={"X-Owner": "wrong"}).status_code == 403
    assert browser.delete(path, headers={"X-Owner": "wrong"}).status_code == 403
    assert browser.get(path, headers=headers).json()["started"] == 1
    assert browser.delete(path, headers=headers).status_code == 200
    assert browser.post(path + "/join").status_code == 404
    assert browser.get(path, headers=headers).status_code == 403
    with sqlite3.connect(tmp_path / "workshop.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM practice").fetchone()[0] == 0


def test_current_example_step_totals_include_partial_attempt(browser):
    path, headers, lesson = _reading_room_from_example(browser)
    for completed in (True, False):
        first = browser.post(path + "/join").json()
        plain = _reading_answer(browser, first, lesson["initial"]["wrong"][0], listened=True)
        if completed:
            probe = _reading_answer(browser, plain, lesson["plain"]["wrong"][0])
            transfer = _reading_answer(browser, probe, lesson["probe"]["wrong"][0])
            _reading_answer(browser, transfer, lesson["transfer"]["wrong"][0])
    stats = browser.get(path, headers=headers).json()
    assert stats["started"] == 2
    assert stats["completed"] == stats["listened"] == 1
    assert stats["wrong_choices"] == stats["wrong_choices_by_step"]["initial"]
    assert {
        step: [(entry["id"], entry["count"]) for entry in entries]
        for step, entries in stats["wrong_choices_by_step"].items()
    } == {
        "initial": [("Y1", 2)], "plain": [("Y1", 1)],
        "probe": [(lesson["probe"]["wrong_tags"][0], 1)], "transfer": [("Y1", 1)],
    }


def _reading_room_from_example(client):
    lesson = example().model_dump()
    response = client.post(R + "/publish", json={
        "name": "8-A", "approved": True, "lesson": lesson
    })
    assert response.status_code == 201
    room = response.json()
    return R + "/rooms/" + room["code"], {"X-Owner": room["key"]}, lesson


def test_all_routes_share_one_report(browser):
    path, headers, lesson = _reading_room_from_example(browser)
    initial, plain, probe, transfer = (lesson[k] for k in ("initial", "plain", "probe", "transfer"))
    for options in (
        [initial["correct"], transfer["correct"]],
        [initial["wrong"][0], plain["correct"], transfer["correct"]],
        [initial["wrong"][0], plain["wrong"][0], probe["correct"], transfer["correct"]],
        [initial["wrong"][1], plain["wrong"][1], probe["wrong"][1], transfer["wrong"][0]],
    ):
        attempt = browser.post(path + "/join").json()
        for option in options:
            attempt = _reading_answer(browser, attempt, option)
        assert attempt["step"] == "done"
    stats = browser.get(path, headers=headers).json()
    assert stats["routes"] == {"reading": 1, "strategy": 1, "foundation": 1, "direct": 1}
    assert sum(stats["routes"].values()) == stats["completed"] == 4
    assert stats["transfer"] == 3


@pytest.mark.parametrize("prefix,ending", [("", "Son fiyat kaç TL?"), ("Bir mağazada ", "Son fiyat kaç TL?"), ("", "Ne kadar ödenir?")])
def test_reworded_prices(browser, prefix, ending):
    data = example().model_dump()
    data.update(plain=None, reading=None)
    q = data["initial"]
    q["prompt"] = prefix + q["prompt"].replace("Son fiyat kaç TL?", ending)
    for correct, wrong, status in [("95 TL", "100 TL", 422), ("96 TL", "96,00 TL", 422), ("96 TL", "100 TL", 201)]:
        q["correct"], q["wrong"][0] = correct, wrong
        assert browser.post(R+"/publish", json=dict(name="A", lesson=data, approved=True)).status_code == status


def test_review_unparsed_price(browser):
    lesson = example().model_dump()
    lesson.update(plain=None, reading=None)
    lesson["initial"]["prompt"] = "Etiket fiyatı bugün 100 TL. %20 zam ve %20 indirim ile ne öderim?"
    payload = dict(name="A", lesson=lesson, approved=True)
    assert browser.post(R+"/publish", json=payload).status_code == 422
    payload["reviewed"] = ["initial"]
    assert browser.post(R+"/publish", json=payload).status_code == 201


@pytest.mark.parametrize("update", [
    dict(prompt="İki ile iki kaç eder?", correct="Dört", wrong=["Üç", "Beş"]),
    dict(wrong_tags=["Y2", "Y1"]), dict(wrong=["120 TL", "80 TL"]),
    dict(prompt="100 USD. Önce %20 zam. Yeni fiyata %20 indirim. Son fiyat kaç USD?"),
])
def test_plain_cannot_change_task(browser, update):
    lesson = example().model_dump()
    lesson["plain"].update(update)
    assert browser.post(R + "/publish", json=dict(name="A", lesson=lesson, approved=True)).status_code == 422


@pytest.mark.parametrize("step", ["initial", "probe", "transfer"])
def test_reject_unrelated_skill(browser, step):
    lesson = example().model_dump()
    lesson.update(plain=None, reading=None)
    lesson[step].update(prompt="Türkiye’nin başkenti hangi şehirdir?", correct="Ankara",
                        wrong=["Bursa", "İzmir"], explanation="Başkent Ankara’dır.")
    assert browser.post(R+"/publish", json=dict(name="A", lesson=lesson, approved=True)).status_code == 422


def test_same_skill_different_context(browser, solo_generation):
    draft = browser.post(R + "/draft", json=SOLO_DRAFT)
    assert draft.status_code == 200
    lesson = draft.json()
    lesson["transfer"]["prompt"] = lesson["transfer"]["prompt"].replace("çanta", "bilet")
    published = browser.post(R+"/publish", json=dict(name="A", lesson=lesson, approved=True))
    assert published.status_code == 201
    attempt = browser.post(R + "/rooms/" + published.json()["code"] + "/join").json()
    transfer = _reading_answer(browser, attempt, lesson["initial"]["correct"])
    assert transfer["question"]["prompt"] == lesson["transfer"]["prompt"]


def test_report_uses_published_option_and_counts_untagged(browser):
    lesson = example().model_dump()
    for step in ("initial", "plain"):
        lesson[step]["wrong"][0] = "120 TL"
    lesson["misconceptions"]["Y1"]["ad"] = "100 TL — İşlem sırası (öneri)"
    lesson["probe"]["wrong_tags"] = None
    room = browser.post(R+"/publish", json=dict(name="A", lesson=lesson, approved=True)).json()
    path = R+"/rooms/"+room["code"]
    a = browser.post(path+"/join").json()
    for choice in ("120 TL", "80 TL", "20 TL"):
        a = answer(browser, a, choice).json()
    stats = browser.get(path, headers={"X-Owner": room["key"]}).json()
    assert stats["selected_options"]["initial"]["Y1"] == "120 TL"
    assert "100 TL" not in stats["wrong_choices"][0]["ad"]
    assert stats["untagged_errors"] == {"probe": 1}


def test_solo_expiry_migration_and_abandon(tmp_path, monkeypatch, solo_generation):
    import sqlite3
    from backend import learning
    path = tmp_path / "old.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE practice (id TEXT PRIMARY KEY, room TEXT, state JSON NOT NULL)")
        conn.execute("INSERT INTO practice VALUES ('old',NULL,'{}')")
    clock = [1000]
    monkeypatch.setenv("PAYDA_SOLO_TTL_SECONDS", "60")
    monkeypatch.setattr(learning, "solo_clock", lambda: clock[0])
    with TestClient(create_app(path), base_url="http://localhost") as c:
        room = publish(c)
        student = c.post(R+"/rooms/"+room["code"]+"/join").json()
        idle = c.post(R+"/solo",json=SOLO_DRAFT).json()
        active = c.post(R+"/solo",json=SOLO_DRAFT).json()
        clock[0] += 40
        active = answer(c, active, "100 TL").json()
        clock[0] += 30
        assert answer(c, idle, "100 TL").status_code == 404
        assert answer(c, active, "96 TL").status_code == 200
        assert answer(c, student, "100 TL").status_code == 200
        assert c.delete(R+"/solo", headers={"X-Attempt": student["id"]}).status_code == 404
        assert c.delete(R+"/solo", headers={"X-Attempt": active["id"]}).status_code == 204
        with sqlite3.connect(path) as conn:
            assert conn.execute("SELECT count(*) FROM practice WHERE room IS NULL").fetchone()[0] == 0

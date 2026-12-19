import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from fastapi.testclient import TestClient

from backend import tutor, workshop_jobs
from backend.main import create_app

R = "/api/v1/learn"
J = R + "/generations"
KEY = {"X-Generation-Key": "a" * 32}
OTHER = {"X-Generation-Key": "b" * 32}
BODY = {"source": "Birinci metin.\n\nİkinci metin.", "goal": "Yüzde hesaplama"}


def client(tmp_path):
    return TestClient(create_app(tmp_path / "room.db"), base_url="http://localhost")


@pytest.fixture
def c(tmp_path):
    with client(tmp_path) as browser:
        yield browser


def room(c):
    lesson = c.get(R + "/example").json()
    for tag, hint in [
        ("Y1", "Yeni tabanı kontrol et."),
        ("Y2", "İlk değişikliği işaretle."),
        ("Y3", "İşlem sayısını kontrol et."),
    ]:
        lesson["misconceptions"][tag].update(
            hint=hint, follow_up="Öğretmene özel değerlendirme."
        )
    res = c.post(
        R + "/publish", json={"name": "8-A", "lesson": lesson, "approved": True}
    )
    assert res.status_code == 201, res.text
    return R + "/rooms/" + res.json()["code"], {"X-Owner": res.json()["key"]}, lesson


def reply(c, data, lesson, index=None, confidence="sure"):
    step = data["step"]
    question = lesson[step]
    text = question["correct"] if index is None else question["wrong"][index]
    body = {
        "step": step,
        "choice": data["question"]["options"].index(text),
        "confidence": confidence,
    }
    res = c.post(R + "/answer", headers={"X-Attempt": data["id"]}, json=body)
    assert res.status_code == 200, res.text
    assert "Öğretmene özel" not in res.text and "source_refs" not in res.text
    return res.json()


def test_paired_and_private(c, tmp_path):
    path, key, lesson = room(c)

    def report():
        return c.get(path, headers=key).json()

    assert report()["recovery"] == {"eligible": 0, "successful": 0, "rate": None}
    for i in range(4):
        d = c.post(path + "/join").json()
        d = reply(c, d, lesson, i if i < 2 else None, "guess" if i == 3 else "sure")
        if i < 2:
            assert d["step"] == "plain" and "hint" not in d["feedback"]
            d = reply(c, d, lesson)
            assert (
                d["feedback"]["hint"]
                == lesson["misconceptions"][lesson["initial"]["wrong_tags"][i]]["hint"]
            )
        elif i == 3:
            assert d["step"] == "probe"
            d = reply(c, d, lesson)
        assert reply(c, d, lesson, 0 if i % 2 else None)["step"] == "done"
    with sqlite3.connect(tmp_path / "room.db") as db:
        for (state,) in db.execute("select state from practice"):
            assert set(json.loads(state)) == {
                "step",
                "scores",
                "route",
                "confidence",
                "tags",
                "listened",
            }
    reply(c, c.post(path + "/join").json(), lesson, 0)
    result = report()
    assert result == report()
    assert (result["started"], result["completed"]) == (5, 4)
    assert result["outcomes"] == {
        "wrong_to_correct": 1,
        "wrong_to_wrong": 1,
        "correct_to_correct": 1,
        "correct_to_wrong": 1,
    }
    assert (
        result["recovery"]
        == result["transfer_by_route"]["reading"]
        == {"eligible": 2, "successful": 1, "rate": 0.5}
    )
    assert result["transfer_by_confidence"]["guess"]["rate"] == 0
    assert result["transfer_by_misconception"]["Y1"]["eligible"] == 1
    assert c.get(path, headers=room(c)[1]).status_code == 403


@pytest.mark.parametrize("confidence,tag", [("sure", "Y1"), ("guess", "Y2")])
def test_confidence(c, confidence, tag):
    path, _, lesson = room(c)
    d = reply(c, c.post(path + "/join").json(), lesson, 0, confidence)
    d = reply(c, d, lesson, 1)
    d = reply(c, d, lesson)
    assert d["feedback"]["hint"] == lesson["misconceptions"][tag]["hint"]


def test_hint_leak(c):
    _, _, lesson = room(c)
    for hint in ("Yanıt 198 TL.", "Sonuç 96."):
        lesson["misconceptions"]["Y1"]["hint"] = hint
        assert (
            c.post(
                R + "/publish", json={"name": "8-A", "lesson": lesson, "approved": True}
            ).status_code
            == 422
        )


def test_30_concurrent(c):
    path, key, lesson = room(c)
    gate = Barrier(30, timeout=20)

    def attempt(i):
        gate.wait()
        d = c.post(path + "/join").json()
        d = reply(c, d, lesson, i % 2)
        d = reply(c, d, lesson, None if i % 3 == 0 else 1)
        if d["step"] == "probe":
            d = reply(c, d, lesson, None if i % 3 == 1 else 1)
        assert reply(c, d, lesson, None if i % 2 else 0)["step"] == "done"
        return d["id"]

    with ThreadPoolExecutor(30) as pool:
        assert len(set(pool.map(attempt, range(30)))) == 30
    stats = c.get(path, headers=key).json()
    assert stats["routes"] == {"reading": 10, "strategy": 10, "foundation": 10}
    assert stats["started"] == stats["completed"] == 30
    assert stats["recovery"] == {"eligible": 30, "successful": 15, "rate": 0.5}


def post(c, idem="one", body=BODY):
    return c.post(J, headers={**KEY, "Idempotency-Key": idem}, json=body)


def wait(c, url, status):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        data = c.get(url, headers=KEY).json()
        if data["status"] == status:
            return data
        time.sleep(0.025)
    pytest.fail(str(data))


def test_sources(c, monkeypatch):
    # Use source text that also passes semantic validation after integration.
    example = tutor.example()
    initial = example.initial.prompt.split('.')[0]
    other = " ".join(getattr(example, k).prompt for k in ("probe", "plain", "transfer"))
    body = dict(BODY, source=other.replace("?", "").replace(".", "") + "\n" + initial)
    def generate(source, goal, *, progress):
        progress("QUESTION_GENERATION")
        lesson = tutor.example()
        lesson.initial.source_refs = [
            tutor.WorkshopSourceRef(block_id="B2", excerpt=initial)
        ]
        return lesson

    monkeypatch.setattr(tutor, "generate", generate)
    res = post(c, body=body)
    assert res.status_code == 202, res.text
    url = res.headers["location"]
    job = wait(c, url, "SUCCEEDED")
    assert job["progress"] == 100
    assert post(c, body=body).json()["job_id"] == job["job_id"]
    assert post(c, body={**BODY, "goal": "Yeni amaç"}).status_code == 409
    for path in (url, url + "/sources"):
        assert c.get(path, headers=OTHER).status_code == 404
        assert c.get(path).status_code == 422
    data = c.get(url + "/sources", headers=KEY).json()
    assert data["by_step"]["initial"][0]["block_id"] == "B2"
    assert len(data["blocks"]) == 2
    payload = {
        "name": "8-A",
        "lesson": job["lesson"],
        "approved": True,
        "generation_id": job["job_id"],
    }
    assert c.post(R + "/publish", headers=OTHER, json=payload).status_code == 404
    assert c.post(R + "/publish", headers=KEY, json=payload).status_code == 422
    for step in ("probe", "plain", "transfer"):
        payload["lesson"][step]["source_refs"] = [
            {"block_id": "B1", "excerpt": getattr(example, step).prompt.replace("?", "").replace(".", "")}
        ]
    assert c.post(R + "/publish", headers=KEY, json=dict(payload, project_rev=1)).status_code == 422
    pub = c.post(R + "/publish", headers=KEY, json=payload)
    assert pub.status_code == 201, pub.text
    student = c.post(R + "/rooms/" + pub.json()["code"] + "/join")
    assert student.status_code == 200
    assert "source_refs" not in student.text and "block_id" not in student.text
    payload["lesson"]["initial"]["source_refs"][0]["block_id"] = "B1"
    assert c.post(R + "/publish", headers=KEY, json=payload).status_code == 422
    assert c.delete(url, headers=KEY).status_code == 409


def test_cancel_and_capacity(c, monkeypatch):
    started, release = Event(), Event()

    def generate(source, goal, *, progress):
        progress("SUPPORT_GENERATION")
        started.set()
        assert release.wait(10)
        return tutor.example()

    monkeypatch.setattr(tutor, "generate", generate)
    monkeypatch.setattr(workshop_jobs, "MAX_ACTIVE", 2)
    try:
        url = post(c).headers["location"]
        assert started.wait(5)
        assert wait(c, url, "RUNNING")["stage"] == "SUPPORT_GENERATION"
        queued = post(c, "two").headers["location"]
        assert post(c, "three").status_code == 429
        assert c.delete(url, headers=OTHER).status_code == 404
        for path in (queued, url):
            assert c.delete(path, headers=KEY).json()["status"] == "CANCELLED"
            assert c.get(path + "/sources", headers=KEY).status_code == 409
    finally:
        release.set()
    wait(c, post(c, "new").headers["location"], "SUCCEEDED")
    assert wait(c, url, "CANCELLED").get("lesson") is None


def test_failure_restart(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("private")

    monkeypatch.setattr(tutor, "generate", fail)
    with client(tmp_path) as c:
        url = post(c).headers["location"]
        assert "private" not in wait(c, url, "FAILED")["error"]
    with sqlite3.connect(tmp_path / "room.db") as db:
        db.execute(
            "update workshop_generations set status='RUNNING',request=?,error=NULL",
            (json.dumps(BODY),),
        )
    monkeypatch.setattr(tutor, "generate", lambda *a, **kw: tutor.example())
    with client(tmp_path) as c:
        assert wait(c, url, "SUCCEEDED")["lesson"]["skill"]


def test_filter_generated_hints():
    lesson = tutor.example()
    hints = lesson.misconceptions
    hints["Y1"].hint = "Her oran hangi tutara uygulanıyor?"
    hints["Y2"].hint = "Yüzdeyi 20 ile çarptın mı?"
    hints["Y3"].hint = "İşlemin sonucu budur."
    tutor._filter_generated_hints(lesson)
    assert hints["Y1"].hint and not hints["Y2"].hint and not hints["Y3"].hint


def test_price_sources():
    body = workshop_jobs.Draft(
        source="200 TL için %20 indirim.\n100 TL için %15 indirim.\n300 TL için %10 indirim.",
        goal="Bir tutarın yüzde hesabını yapar.",
    )
    draft, plain = tutor._direct_prices(body.source, body.goal)
    data = draft.model_dump()
    data["plain"] = {**data["initial"], "prompt": plain.prompt}
    lesson = tutor.Lesson(**data, reading="Metindeki tutarı işaretle.")
    workshop_jobs.link_direct_prices(lesson, body)
    workshop_jobs.check_refs(lesson, body.source)
    assert [
        getattr(lesson, s).source_refs[0].block_id for s in workshop_jobs.STEPS
    ] == ["B1", "B1", "B2", "B3"]


def test_generated_suggestions_request_hints_without_breaking_old_lessons():
    schema = tutor._support_schema("percent", require_hints=True).model_json_schema()
    assert "hint" in schema["$defs"]["ChoiceSuggestion"]["required"]
    assert tutor.Misconception(ad="Yöntem", note="Kontrol et.").hint is None


def test_identical_generated_hints_are_not_personal():
    lesson = tutor.example()
    hints = lesson.misconceptions
    hints["Y1"].hint = "Hangi tutara uyguladın?"
    hints["Y2"].hint = "Hangi tutara uyguladın ?"
    tutor._filter_generated_hints(lesson)
    assert not hints["Y1"].hint and not hints["Y2"].hint


def test_integrated_queue_and_publication_keep_original_sentence_ids(c, monkeypatch):
    # One paragraph, three distinct retrieval blocks. Only the model is stubbed.
    body = dict(source="Boya 350 TL %20. Kalem 140 TL %15. Çanta 600 TL %12.",
                goal="Bir tutarın yüzdesini hesaplar.")

    def generate(source, goal, *, progress):
        draft, plain = tutor._direct_prices(source, goal)
        data = draft.model_dump()
        data["plain"] = {**data["initial"], "prompt": plain.prompt}
        return tutor.Lesson(**data, reading="Metindeki tutarı işaretle.",
                            source_id=workshop_jobs.digest(source))

    monkeypatch.setattr(tutor, "generate", generate)
    url = post(c, body=body).headers["location"]
    result = wait(c, url, "SUCCEEDED")
    sources = c.get(url + "/sources", headers=KEY).json()
    assert [s["block_id"] for s in sources["blocks"]] == ["B1", "B2", "B3"]
    assert sources["by_step"]["transfer"][0]["block_id"] == "B3"
    payload = dict(name="6-C", lesson=result["lesson"], approved=True,
                   generation_id=result["job_id"], reviewed=list(workshop_jobs.STEPS))
    published = c.post(R + "/publish", headers=KEY, json=payload)
    assert published.status_code == 201, published.text
    payload["lesson"]["source_id"] = "unrelated"
    assert c.post(R + "/publish", headers=KEY, json=payload).status_code == 422
    payload["lesson"]["source_id"] = workshop_jobs.digest(body["source"])
    payload["lesson"]["transfer"]["source_refs"] = sources["by_step"]["probe"]
    rejected = c.post(R + "/publish", headers=KEY, json=payload)
    assert rejected.status_code == 422 and "transfer" in rejected.text


def test_whole_amount_hint_does_not_reveal_result_when_base_is_hundred():
    draft, _ = tutor._direct_prices("200 TL %20. 100 TL %15. 300 TL %10.",
                                    "Bir tutarın yüzdesini hesaplar.")
    hint = tutor._price_hint(draft.probe, "100 TL")
    assert "tamamı" in hint and "15" not in hint


def test_generated_price_label_does_not_repeat_the_question_in_the_report():
    draft, _ = tutor._direct_prices("200 TL %20. 100 TL %15. 300 TL %10.",
                                    "Bir tutarın yüzdesini hesaplar.")
    q = draft.initial
    assert "kalan tutarı" in tutor._price_label(q, "160 TL", q.prompt)
    assert "tamamını" in tutor._price_label(q, "200 TL", q.prompt)
    assert tutor._price_label(q, "160 TL", "Pay ve kalan") == "Pay ve kalan"

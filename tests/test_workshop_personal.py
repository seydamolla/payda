import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from fastapi.testclient import TestClient

from backend import tutor, workshop_jobs
from backend.main import create_app
from tests.lesson_fixture import example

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


def _llm_lesson():
    lesson = example()
    lesson.generation_method = "llm"
    return lesson


def room(c):
    lesson = _llm_lesson().model_dump()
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
    assert result["in_progress"] == 1
    assert result["active_steps"] == {"plain": 1}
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
    assert stats["in_progress"] == 0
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
    def generate(source, goal, *, progress):
        progress("QUESTION_GENERATION")
        lesson = _llm_lesson()
        lesson.initial.source_refs = [
            tutor.SourceRef(block_id="B2", excerpt="İkinci metin")
        ]
        return lesson

    monkeypatch.setattr(tutor, "generate", generate)
    res = post(c)
    assert res.status_code == 202, res.text
    url = res.headers["location"]
    job = wait(c, url, "SUCCEEDED")
    assert job["progress"] == 100
    assert post(c).json()["job_id"] == job["job_id"]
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
            {"block_id": "B1", "excerpt": "Birinci metin"}
        ]
    pub = c.post(R + "/publish", headers=KEY, json=payload)
    assert pub.status_code == 201, pub.text
    student = c.post(R + "/rooms/" + pub.json()["code"] + "/join")
    assert student.status_code == 200
    assert "İkinci metin" not in student.text and "source_refs" not in student.text
    payload["lesson"]["initial"]["source_refs"][0]["block_id"] = "B1"
    assert c.post(R + "/publish", headers=KEY, json=payload).status_code == 422
    assert c.delete(url, headers=KEY).status_code == 409


def test_cancel_and_capacity(c, monkeypatch):
    started, release = Event(), Event()

    def generate(source, goal, *, progress):
        progress("SUPPORT_GENERATION")
        started.set()
        assert release.wait(10)
        return _llm_lesson()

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
    monkeypatch.setattr(tutor, "generate", lambda *a, **kw: _llm_lesson())
    with client(tmp_path) as c:
        assert wait(c, url, "SUCCEEDED")["lesson"]["skill"]

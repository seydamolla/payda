import asyncio
import time
from threading import Event

from fastapi.testclient import TestClient
import pytest
import httpx

from backend.main import create_app

ROOT = "/api/v1"
PAIR = {
    "evidence": "Bir görüş.",
    "block": 1,
    "standard": "İki fikir nasıl ayrılır?",
    "supported": "Fikirleri yaz. Farkları nelerdir?",
    "answer": "Örnek",
}
BODY = {"base_rev": 2, "learning_goal": "Karşılaştırma", "support_preferences": {}}


def prepare(c, ready=True):
    p = c.post(
        ROOT + "/projects",
        json=dict(
            base_rev=0,
            subject="Felsefe",
            grade_level=11,
            output_language="tr",
            estimated_minutes=20,
            question_count=1,
        ),
    ).json()
    path = ROOT + "/projects/" + p["id"]
    source = c.post(
        path + "/sources", json=dict(base_rev=0, kind="text", text="Bir görüş.\nHariç.")
    ).json()
    if ready:
        blocks = source["blocks"]
        for i, b in enumerate(blocks):
            b.pop("source_id")
            b.update(included=not i, teacher_confirmed=not i)
        c.put(
            path + "/sources/" + source["id"], json=dict(base_rev=1, blocks=blocks)
        ).raise_for_status()
    return path


def submit(c, p, key="abc"):
    response = c.post(p + "/generate", json=BODY, headers={"Idempotency-Key": key})
    assert response.status_code == 202, response.text
    return ROOT + "/jobs/" + response.json()["job_id"]


def result(c, url):
    for _ in range(150):
        job = c.get(url).json()
        if job["status"] not in ("QUEUED", "RUNNING"):
            return job
        time.sleep(0.02)
    pytest.fail("İş tamamlanmadı")


def client(tmp_path, model):
    return TestClient(
        create_app(tmp_path / "test.db", generator=model), base_url="http://localhost"
    )


def test_retry_then_success(tmp_path):
    calls = []

    async def fake(task, feedback):
        calls.append((task, feedback))
        if len(calls) == 1:
            return {"pairs": []}
        if len(calls) == 2:
            return {"pairs": [dict(PAIR, block=2)]}
        return {"pairs": [PAIR]}

    with client(tmp_path, fake) as c:
        p = prepare(c)
        url = submit(c, p)
        j = result(c, url)
        assert (
            j["status"] == "SUCCEEDED" and j["attempts"] == 3 and j["result_rev"] == 3
        )
        assert submit(c, p) == url
        assert len(calls) == 3 and calls[1][1] and calls[2][1]
        assert calls[0][0]["blocks"] == [{"block": 1, "text": "Bir görüş."}]
        data = c.get(p).json()
        assert data["status"] == "IN_REVIEW"
        rev = data["current_revision"]
        assert [x["kind"] for x in rev["variants"]] == ["standard", "supported"]
        assert rev["findings"][0]["status"] == "OPEN"
        assert c.post(p + "/generate", json=BODY).status_code == 409
        c.post(
            p + "/sources", json=dict(base_rev=3, kind="text", text="Başka görüş")
        ).raise_for_status()
        assert not c.get(p).json().get("current_revision")


@pytest.mark.parametrize("action", ["cancel", "edit", "delete"])
def test_late_result(tmp_path, action):
    start, release, done = Event(), Event(), Event()

    async def fake(task, feedback):
        start.set()
        while not release.is_set():
            await asyncio.sleep(0.01)
        done.set()
        return {"pairs": [PAIR]}

    with client(tmp_path, fake) as c:
        p = prepare(c)
        url = submit(c, p)
        assert start.wait(2)
        assert submit(c, p) == url
        assert c.get(p).json()["status"] == "GENERATING"
        if action == "cancel":
            assert c.delete(url).json()["status"] == "CANCELLED"
        elif action == "edit":
            c.post(
                p + "/sources", json=dict(base_rev=2, kind="text", text="Ek bilgi")
            ).raise_for_status()
        else:
            c.delete(p).raise_for_status()
        release.set()
        assert done.wait(2)
        if action == "delete":
            assert c.get(url).status_code == 404 and c.get(p).status_code == 404
        else:
            assert result(c, url)["status"] == "CANCELLED"
            assert not c.get(p).json().get("current_revision")


def test_unconfirmed(tmp_path):
    async def fake(task, feedback):
        raise AssertionError()

    with client(tmp_path, fake) as c:
        p = prepare(c, False)
        assert c.post(p + "/generate", json=dict(BODY, base_rev=1)).status_code == 422


def test_limit_and_queue(tmp_path):
    calls = []

    async def fake(task, feedback):
        calls.append(1)
        if len(calls) == 4:
            raise httpx.ConnectError("private")
        return {}

    with client(tmp_path, fake) as c:
        p = prepare(c)
        j = result(c, submit(c, p))
        assert j["status"] == "FAILED" and j["attempts"] == 3
        j = result(c, submit(c, p, "next"))
        assert j["status"] == "FAILED" and j["attempts"] == 1
        assert "private" not in j["error_message"]
        assert c.get(p).json()["rev"] == 2


@pytest.mark.parametrize(
    "patch",
    [
        {"supported": "Cevap: bir cevap. Nedir?"},
        {"standard": "Birinci soruyu yanıtla."},
        {"answer": "Kalem kutusu", "supported": "Kalem kutusu nedir?"},
        {"evidence": "Kaynakta olmayan ifade"},
    ],
)
def test_reject_unsafe_or_unsupported_drafts(patch):
    from backend.generation import Draft, check

    draft = Draft.model_validate({"pairs": [{**PAIR, **patch}]})
    assert check(draft, [{"text": "Bir görüş."}], 1)


def test_web_generation_contract(tmp_path):
    async def generate(task, feedback):
        return {"pairs": [PAIR]}

    with client(tmp_path, generate) as c:
        path = prepare(c)
        latest = c.get(path).json()
        assert latest["rev"] == 2
        assert c.post(path + "/generate", json=dict(BODY, base_rev=1)).status_code == 409
        assert c.post(path + "/generate", json=dict(BODY, learning_goal="  ")).status_code == 422
        response = c.post(path + "/generate", json=dict(BODY, base_rev=latest["rev"]))
        assert response.status_code == 202
        assert response.headers["Location"] == ROOT + "/jobs/" + response.json()["job_id"]
        job = result(c, response.headers["Location"])
        assert job["status"] == "SUCCEEDED"
        saved = c.get(path).json()
        assert saved["rev"] == job["result_rev"] == saved["current_revision"]["rev"]
        for variant in saved["current_revision"]["variants"]:
            ref = variant["items"][0]["source_refs"][0]
            assert ref["source_id"] == latest["sources"][0]["id"]
            assert ref["block_id"] == latest["sources"][0]["blocks"][0]["id"]


def test_reject_goal_disguised_as_a_question():
    from backend import generation
    goal = "Metindeki neden sonuç ilişkisini açıklamak"
    with pytest.raises(generation.GuidanceError, match="hedef"):
        generation.check_question_goal(goal + "?", goal)
    generation.check_question_goal("Deniz kitaplarını neden çantasına koydu?", goal)


def test_causal_guidance_does_not_repeat_the_reason():
    from backend import generation
    item = dict(block=1, evidence="Ali üşüdüğü için eve gitti.",
                guidance="Üşüdüğü için eve gitti.", standard="Ali neden eve gitti?",
                answer="üşüdüğü için")
    raw = {"pairs": [item]}
    guided = generation.assemble(generation.guide_causal_questions(raw))["pairs"][0]
    assert "üşü" not in guided["supported"].casefold()
    assert guided["standard"] == item["standard"] and guided["answer"] == item["answer"]
    item["standard"] = "Ali neden üşüdüğü için eve gitti?"
    assert generation.guide_causal_questions(raw)["pairs"][0]["standard"] == "Ali neden eve gitti?"
    item["answer"] = "Acıktığı için."
    with pytest.raises(generation.GuidanceError, match="gerekçeyi"):
        generation.guide_causal_questions(raw)
    item["standard"] = "Ali nereye gitti?"
    with pytest.raises(generation.GuidanceError, match="nedenini"):
        generation.guide_causal_questions(raw)

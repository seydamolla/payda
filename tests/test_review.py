from .test_jobs import client, prepare, submit, result, PAIR, BODY
import pytest


async def model(task, feedback):
    pair = PAIR
    if task.get("previous_prompt"):
        assert task["question_count"] == 1
        pair = dict(PAIR, supported="İki fikri oku. Aralarında hangi fark var?")
    return {"pairs": [pair]}


@pytest.fixture
def draft(tmp_path):
    with client(tmp_path, model) as c:
        p = prepare(c)
        assert result(c, submit(c, p))["status"] == "SUCCEEDED"
        yield c, p, c.get(p).json()["current_revision"]


def item(rev, n=0):
    return rev["variants"][n]["items"][0]


def patch(c, p, rev, **change):
    return c.patch(
        p + "/revisions",
        json=dict(
            base_rev=rev["rev"],
            item_id=item(rev)["id"],
            variant_kind="standard",
            **change,
        ),
    )


def decide(c, p, rev, index=0, reason="Kaynağı kontrol ettim."):
    return c.post(
        p + "/findings/" + rev["findings"][index]["id"] + "/review",
        json=dict(base_rev=rev["rev"], status="ACKNOWLEDGED", rationale=reason),
    )


def approve(c, p):
    return c.post(p + "/approve", json=dict(base_rev=c.get(p).json()["rev"]))


def test_approval(draft):
    c, p, r = draft
    assert approve(c, p).status_code == 409
    assert decide(c, p, r, reason="  ").status_code == 422
    assert decide(c, p, r).json()["review_rationale"]
    assert decide(c, p, r).status_code == 409
    approved = approve(c, p).json()
    assert approved["status"] == "APPROVED"
    assert (
        approved["rev"]
        == approved["approved_rev"]
        == approved["current_revision"]["rev"]
    )
    assert approve(c, p).json() == approved
    assert (
        c.post(p + "/checks", json={"base_rev": approved["rev"]}).json()["rev"]
        == approved["rev"]
    )
    assert patch(c, p, r, prompt="Hangisi?").status_code == 409
    r = patch(
        c,
        p,
        approved["current_revision"],
        prompt="Hangisi?",
        choices=["A", "B"],
        teacher_answer="B",
    ).json()
    assert item(r)["choices"] == ["A", "B"]
    assert r["checks"]["pending_teacher_review_count"] == 1
    assert not c.get(p).json().get("approved_rev")
    assert approve(c, p).status_code == 409


def test_blocking(draft):
    c, p, r = draft
    r = patch(c, p, r, prompt="Cevap: örnek. Hangisi?").json()
    assert r["checks"]["failed_count"] == 1
    assert decide(c, p, r, 1).status_code == 409
    assert decide(c, p, r).is_success
    assert approve(c, p).status_code == 409
    r = patch(c, p, c.get(p).json()["current_revision"], prompt="Hangisi?").json()
    assert (
        c.post(p + "/checks", json=dict(base_rev=r["rev"])).json()["checks"][
            "failed_count"
        ]
        == 0
    )


def test_lock_and_regeneration(draft):
    c, p, r = draft
    r = patch(c, p, r, is_locked=True).json()
    assert patch(c, p, r, prompt="Neden?").status_code == 409
    args = dict(BODY, base_rev=r["rev"])
    assert c.post(p + "/generate", json=args).status_code == 409
    args.update(regenerate_item_id=item(r)["id"], variant_kind="standard")
    assert c.post(p + "/generate", json=args).status_code == 409
    args.update(variant_kind="supported")
    assert c.post(p + "/generate", json=args).status_code == 404
    args.update(regenerate_item_id=item(r, 1)["id"])
    j = c.post(p + "/generate", json=args).json()
    assert result(c, "/api/v1/jobs/" + j["job_id"])["status"] == "SUCCEEDED"
    new = c.get(p).json()["current_revision"]
    assert item(r) == item(new)
    assert item(r, 1)["id"] == item(new, 1)["id"]
    assert item(r, 1)["prompt"] != item(new, 1)["prompt"]
    assert not item(patch(c, p, new, is_locked=False).json())["is_locked"]


def test_source_invalidates_approval(draft):
    c, p, r = draft
    assert decide(c, p, r).is_success
    approved = approve(c, p).json()
    assert c.post(
        p + "/sources",
        json=dict(base_rev=approved["rev"], kind="text", text="Başka kaynak"),
    ).is_success
    project = c.get(p).json()
    assert not project.get("approved_at") and not project.get("current_revision")
    assert approve(c, p).status_code == 409


def test_duplicate_regeneration_preserves_previous_revision(tmp_path):
    async def repeat(task, feedback):
        return {"pairs": [PAIR]}

    with client(tmp_path, repeat) as c:
        p = prepare(c)
        assert result(c, submit(c, p))["status"] == "SUCCEEDED"
        before = c.get(p).json()
        r = before["current_revision"]
        args = dict(
            BODY,
            base_rev=r["rev"],
            variant_kind="standard",
            regenerate_item_id=item(r)["id"],
        )
        j = c.post(p + "/generate", json=args).json()
        job = result(c, "/api/v1/jobs/" + j["job_id"])
        assert job["status"] == "FAILED" and job["attempts"] == 3
        assert "Son kontrol" in job["error_message"]
        assert c.get(p).json() == before

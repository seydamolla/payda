import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from backend import learning
from backend.main import create_app

LEARN = "/api/v1/learn"


@pytest.fixture
def classroom(tmp_path):
    db_path = tmp_path / "classroom.sqlite"
    with TestClient(create_app(db_path), base_url="http://localhost") as client:
        yield client, db_path


def publish(client, name="8-A"):
    lesson = client.get(f"{LEARN}/example").json()
    # Keep the original report contract under test with a legacy activity.
    for field in ("plain", "reading", "misconceptions"):
        lesson.pop(field, None)
    for step in ("initial", "probe", "transfer"):
        lesson[step].pop("wrong_tags", None)
    response = client.post(
        f"{LEARN}/publish", json={"name": name, "approved": True, "lesson": lesson}
    )
    assert response.status_code == 201
    room = response.json()
    return f"{LEARN}/rooms/{room['code']}", {"X-Owner": room["key"]}


def join(client, path):
    response = client.post(f"{path}/join")
    assert response.status_code == 200
    return response.json()


def report(client, path, headers):
    response = client.get(path, headers=headers)
    assert response.status_code == 200
    return response.json()


def finish(client, session, probe_choice, transfer_choice):
    for step, choice in (
        ("initial", "100 TL"),
        ("probe", probe_choice),
        ("transfer", transfer_choice),
    ):
        assert session["step"] == step
        response = client.post(
            f"{LEARN}/answer",
            headers={"X-Attempt": session["id"]},
            json={
                "step": step,
                "choice": session["question"]["options"].index(choice),
                "confidence": "sure",
            },
        )
        assert response.status_code == 200
        session = response.json()
    assert session["step"] == "done"


def test_demo_flow_counts(classroom):
    client, db_path = classroom
    path, headers = publish(client)
    a, b = join(client, path), join(client, path)
    distinct_sessions = a["id"] != b["id"]
    assert distinct_sessions
    snapshots = [report(client, path, headers)]
    finish(client, a, "15 TL", "198 TL")
    snapshots.append(report(client, path, headers))
    finish(client, b, "30 TL", "200 TL")
    snapshots.append(report(client, path, headers))
    assert [(r["started"], r["completed"]) for r in snapshots] == [(2, 0), (2, 1), (2, 2)]

    with sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True) as db:
        rows = db.execute(
            "SELECT state FROM practice WHERE room = ?", (path.rsplit("/", 1)[-1],)
        ).fetchall()
    states = [json.loads(row[0]) for row in rows]
    assert len(states) == snapshots[-1]["started"]
    assert sum(s["step"] == "done" for s in states) == snapshots[-1]["completed"]
    assert sum(s["scores"]["transfer"] for s in states) == snapshots[-1]["transfer"]


def test_report_fields(classroom):
    client, _ = classroom
    path, headers = publish(client)
    finish(client, join(client, path), "15 TL", "198 TL")
    finish(client, join(client, path), "30 TL", "200 TL")
    assert report(client, path, headers) == {
        "name": "8-A",
        "skill": client.get(f"{LEARN}/example").json()["skill"],
        "started": 2,
        "completed": 2,
        "initial": 0,
        "transfer": 1,
        "confident_errors": 2,
        "routes": {"foundation": 1, "strategy": 1},
    }


def test_cross_class_key_denied(classroom):
    client, _ = classroom
    a, key_a = publish(client, "8-A")
    b, key_b = publish(client, "8-B")
    for path, wrong_key in ((a, key_b), (b, key_a)):
        response = client.get(path, headers=wrong_key)
        assert response.status_code == 403
        assert set(response.json()) == {"type", "title", "status", "detail", "instance"}


@pytest.mark.parametrize("headers,status", [({}, 422), ({"X-Owner": "invalid"}, 403)])
def test_report_requires_key(classroom, headers, status):
    client, _ = classroom
    path, _ = publish(client)
    response = client.get(path, headers=headers)
    assert response.status_code == status
    assert set(response.json()) == {"type", "title", "status", "detail", "instance"}


def test_report_refresh_idempotent(classroom):
    client, _ = classroom
    path, headers = publish(client)
    finish(client, join(client, path), "15 TL", "198 TL")
    join(client, path)
    expected = report(client, path, headers)
    assert (expected["started"], expected["completed"]) == (2, 1)
    for _ in range(5):
        assert report(client, path, headers) == expected


def test_closed_class_blocks_join(classroom):
    client, db_path = classroom
    path, headers = publish(client)
    finished = join(client, path)
    finish(client, finished, "15 TL", "198 TL")
    pending = join(client, path)
    assert client.delete(path, headers=headers).json() == {"deleted": True}
    response = client.post(f"{path}/join")
    assert response.status_code == 404
    assert response.json()["detail"] == "Sınıf kodu bulunamadı."
    assert client.get(path, headers=headers).status_code == 403
    assert client.post(
        f"{LEARN}/answer",
        headers={"X-Attempt": pending["id"]},
        json={"step": "initial", "choice": 0, "confidence": "sure"},
    ).status_code == 404
    with sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM practice").fetchone() == (0,)


def test_close_requires_own_key(classroom):
    client, _ = classroom
    path, own_key = publish(client)
    _, other_key = publish(client, "8-B")
    assert client.delete(path).status_code == 422
    assert client.delete(path, headers={"X-Owner": "invalid"}).status_code == 403
    assert client.delete(path, headers=other_key).status_code == 403
    assert report(client, path, own_key)["name"] == "8-A"
    assert client.delete(path, headers=own_key).status_code == 200


def test_report_sees_consistent_snapshot_during_close(classroom, monkeypatch):
    client, db_path = classroom
    path, headers = publish(client)
    finish(client, join(client, path), "15 TL", "198 TL")

    # WAL permits deletion to commit while a report is reading an earlier snapshot.
    with sqlite3.connect(db_path) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)

    checked_owner = Event()
    continue_report = Event()
    real_owner = learning.owner

    def pause_after_report_authorization(conn, code, key):
        room = real_owner(conn, code, key)
        if not checked_owner.is_set():
            checked_owner.set()
            assert continue_report.wait(timeout=10)
        return room

    monkeypatch.setattr(learning, "owner", pause_after_report_authorization)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending_report = executor.submit(report, client, path, headers)
        try:
            assert checked_owner.wait(timeout=10)
            assert client.delete(path, headers=headers).status_code == 200
        finally:
            continue_report.set()
        snapshot = pending_report.result(timeout=10)

    assert (snapshot["started"], snapshot["completed"]) == (1, 1)
    assert snapshot["transfer"] == 1
    assert snapshot["routes"] == {"foundation": 1}
    assert client.get(path, headers=headers).status_code == 403

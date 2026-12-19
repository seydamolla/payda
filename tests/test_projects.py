from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app

URL = "/api/v1/projects"
DATA = json.loads(Path("contracts/project.json").read_text(encoding="utf8"))
TEXT = {"base_rev": 0, "kind": "text", "text": "Birinci satır.\nİkinci satır."}


def open_api(path):
    return TestClient(create_app(path), base_url="http://127.0.0.1:8000")


@pytest.fixture
def client(tmp_path):
    with open_api(tmp_path / "api.db") as c:
        yield c


def create(c, subject="Müzik"):
    res = c.post(URL, json={**DATA, "subject": subject})
    assert res.status_code == 201, res.text
    assert res.json()["rev"] == 0 and res.json()["subject"] == subject
    return res.headers["location"]


def test_crud(client):
    assert client.get("/api/v1/health").json()["database"] == "ok"
    caps = client.get("/api/v1/capabilities").json()
    assert caps["service"] == "payda-web" and "sync-draft" not in caps["capabilities"]
    for name in ["Seramik", "Tarih", "İngilizce"]:
        path = create(client, name)
    assert len(client.get(URL).json()) == 3
    assert len(client.get(URL+"?limit=1&offset=1").json()) == 1
    assert client.delete(path).json() == {"deleted": True}
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("field,value", [
    ("subject", "  "), ("grade_level", 13), ("estimated_minutes", 181),
    ("question_count", 0), ("base_rev", 1), ("approved_rev", 0)])
def test_validation(client, field, value):
    r = client.post(URL, json={**DATA, field:value})
    assert r.status_code == 422
    assert r.headers["content-type"] == "application/problem+json"
    assert client.get(URL).json() == []


def test_sources(client):
    p = create(client)
    s = client.post(p+"/sources", json=TEXT).json()
    assert len(s["blocks"]) == 2
    path = p+"/sources/"+s["id"]
    blocks = [{k:v for k,v in b.items() if k!="source_id"} for b in s["blocks"]]
    for b in blocks:
        b["teacher_confirmed"] = True
    assert client.put(path, json={"base_rev":1,"blocks":blocks[:1]}).status_code == 422
    assert client.get(p).json()["rev"] == 1
    assert client.put(path, json={"base_rev":1,"blocks":blocks}).status_code == 200
    assert client.get(p).json()["status"] == "SOURCES_READY"
    r = client.post(p+"/sources", json=TEXT)
    assert r.status_code == 409 and r.json()["current_rev"] == 2
    assert client.put(p+"/sources/"+str(uuid4()), json={"base_rev":2,"blocks":blocks}).status_code == 404
    assert client.get(p).json()["rev"] == 2


def test_concurrent(client):
    p = create(client)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post(p+"/sources",json=TEXT).status_code, range(2)))
    assert sorted(results) == [201,409]
    assert len(client.get(p).json()["sources"]) == 1


def test_restart(tmp_path):
    file = tmp_path/"restart.db"
    with open_api(file) as c:
        path = create(c)
        c.post(path+"/sources",json=TEXT)
    with open_api(file) as c:
        assert c.get(path).json()["sources"][0]["blocks"][1]["text"] == "İkinci satır."

"""The QR listener shares classroom data but cannot administer a classroom."""
from time import monotonic

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.phone import phone_app


def test_paired_student(tmp_path):
    root = "/api/v1/learn"
    base = "http://192.168.1.25:8232"
    app = create_app(tmp_path / "workshop.sqlite")
    with TestClient(app, base_url="http://localhost") as teacher:
        lesson = teacher.get(root + "/example").json()
        body = dict(lesson=lesson, name="8-A", approved=True)
        room = teacher.post(root + "/publish", json=body).json()
        path = root + "/rooms/" + room["code"]
        owner = {"X-Owner": room["key"]}
        gateway = phone_app(base, "test-session", monotonic() + 60, app.state.workshop)
        with TestClient(gateway, base_url=base) as student:
            assert student.get("/atolye/").is_success
            assert student.post(path + "/join").status_code == 401
            student.headers.update({"X-Payda-Session": "test-session", "Origin": base})
            for method, url in [("GET", path), ("DELETE", path), ("POST", root + "/publish"),
                                ("POST", root + "/draft"), ("POST", root + "/solo")]:
                assert student.request(method, url, headers=owner).status_code in (404, 405)
            step = student.post(path + "/join").json()
            for answer in ["100 TL", "80 TL", "15 TL", "198 TL"]:
                payload = dict(step=step["step"], confidence="sure",
                               choice=step["question"]["options"].index(answer))
                step = student.post(root + "/answer", json=payload,
                                    headers={"X-Attempt": step["id"]}).json()
            assert step["step"] == "done"
            report = teacher.get(path, headers=owner).json()
            assert report["completed"] == report["transfer"] == report["routes"]["foundation"] == 1


def test_workshop_validation_matches_openapi(tmp_path):
    app = create_app(tmp_path / "validation.sqlite")
    path = "/api/v1/learn/publish"
    with TestClient(app, base_url="http://localhost") as client:
        response = client.post(path, json={})
        assert response.status_code == 422
        schema = app.openapi()["paths"][path]["post"]["responses"]["422"]
        assert response.json()["title"] == schema["description"] == "Unprocessable Entity"

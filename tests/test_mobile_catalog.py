"""Read-only checks for the paired catalog and optional desktop grant."""
from time import monotonic
from pathlib import Path
import json

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.phone import phone_app


def test_catalog_on_paired_phone(tmp_path):
    base = "http://192.168.1.15:8232"
    app = create_app(tmp_path / "phone.sqlite")
    for study in (False, True):
        gateway = phone_app(base, "fixture", monotonic() + 60, app.state.workshop, study=study)
        with TestClient(gateway, base_url=base) as client:
            assert client.get("/api/v1/learn/topics").status_code == 401
            assert client.get("/api/phone/features").status_code == 401
            client.headers.update({"X-Payda-Session": "fixture", "Origin": base})
            assert client.get("/api/phone/features").json() == {"study": study}
            subjects = client.get("/api/v1/learn/topics").json()["subjects"]
            assert len(subjects) == 5 and all(s["topics"] for s in subjects)
            catalog = Path(__file__).resolve().parents[1] / "frontend/public/atolye/topics.json"
            assert json.loads(catalog.read_text(encoding="utf-8"))["subjects"] == subjects
            # Inspect the route table only. Never request a lesson or submit work.
            routes = {(route.path, verb) for route in gateway.routes
                      for verb in getattr(route, "methods", ())}
            for method in ("POST", "DELETE"):
                assert (("/api/v1/learn/solo", method) in routes) == study
            assert ("/api/v1/learn/publish", "POST") not in routes
            assert ("/api/phone/start-study", "POST") not in routes

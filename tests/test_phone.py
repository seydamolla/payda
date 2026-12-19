from base64 import b64decode
from io import BytesIO
from time import monotonic, time
from urllib.parse import urlsplit
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import phone
from backend.demo import app

ORIGIN = "http://127.0.0.1:8231"
LAN = "http://192.168.1.25:8232"
DESKTOP = {"origin": ORIGIN, "x-payda-control": "desktop"}


def test_phone_access(monkeypatch):
    client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 4001))
    endpoint = "/api/phone/"
    monkeypatch.setattr(phone, "_session", None)
    server = SimpleNamespace(should_exit=False)
    monkeypatch.setattr(phone, "begin", lambda workshop=None: phone.Session(server, int(time()) + 60, "qr", LAN))
    assert client.post(endpoint+"start").status_code == 403
    assert client.post(endpoint+"start", headers={**DESKTOP, "origin": "https://unrelated.test"}).status_code == 403
    remote = TestClient(app, base_url=ORIGIN, client=("192.168.1.12", 4002))
    assert remote.post(endpoint+"start", headers=DESKTOP).status_code == 403
    assert not client.post(endpoint+"status", headers=DESKTOP).json().get("image")
    assert client.post(endpoint+"start", headers=DESKTOP).json()["image"] == "qr"
    assert client.post(endpoint+"status", headers=DESKTOP).headers["cache-control"] == "no-store"
    assert not client.post(endpoint+"stop", headers=DESKTOP).json().get("image")
    assert server.should_exit


def test_session_limits():
    api = phone.phone_app(LAN, "sample", monotonic()+30)
    c = TestClient(api, base_url=LAN)
    headers = {"x-payda-session": "sample", "origin": LAN}
    assert c.get("/api/health").status_code == 401
    assert c.get("/api/health", headers={"x-payda-session": "old"}).status_code == 401
    assert c.get("/api/health", headers=headers).status_code == 200
    assert c.get("/api/health", headers={**headers, "host": "other.test"}).status_code == 403
    assert c.post("/api/phone/start", headers=headers).status_code in (404, 405)
    assert c.post("/api/documents/extract", data={"text": "Deneme"}, headers=headers).json()["pages"][0]["text"] == "Deneme"
    expired = TestClient(phone.phone_app(LAN, "sample", monotonic()-1), base_url=LAN)
    assert expired.get("/api/health", headers=headers).status_code == 403


@pytest.mark.parametrize("host", ["0.0.0.0", "127.0.0.1", "203.0.113.5"])
def test_private_interfaces_only(host, monkeypatch):
    monkeypatch.setenv("PAYDA_LAN_IP", host)
    with pytest.raises(ValueError):
        phone.lan_address()


def test_decode_qr_and_use_session(monkeypatch):
    reader = pytest.importorskip("zxingcpp")
    monkeypatch.delenv("PAYDA_TLS_CERT", raising=False)
    monkeypatch.delenv("PAYDA_TLS_KEY", raising=False)
    monkeypatch.setattr(phone, "lan_address", lambda: "192.168.1.25")
    servers = []

    # Keep the test entirely in-process. No LAN port is opened.
    def simulate_start(server):
        servers.append(server.config.app)
        server.started = True

    monkeypatch.setattr(phone.uvicorn.Server, "run", simulate_start)
    monkeypatch.setattr(phone.Timer, "start", lambda timer: None)
    session = phone.begin()
    with Image.open(BytesIO(b64decode(session.image))) as image:
        decoded = reader.read_barcode(image.convert("RGB")).text
    parts = urlsplit(decoded)
    assert parts.geturl().split("#")[0] == LAN + "/"
    assert parts.fragment.startswith("payda=")
    token = parts.fragment.removeprefix("payda=")
    assert len(token) == 43
    client = TestClient(servers[0], base_url=LAN)
    assert client.get("/api/health", headers={"x-payda-session": token}).status_code == 200

"""Opt-in, short-lived phone access. The desktop API stays on loopback."""
import base64
from dataclasses import dataclass
from io import BytesIO
from ipaddress import IPv4Address, IPv4Network
import os
from pathlib import Path
import secrets
import socket
from threading import Lock, Thread, Timer
from time import monotonic, sleep, time

import qrcode
import uvicorn
from fastapi import APIRouter, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .documents.upload_router import router as documents

router = APIRouter(prefix="/api/phone")
WEB = Path(__file__).resolve().parents[1] / "frontend" / "out"
NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
PORT = 8232
LIFETIME = 1800
_lock = Lock()


@dataclass
class Session:
    server: uvicorn.Server
    expires: int
    image: str
    address: str
    study: bool = False


_session: Session | None = None


def lan_address() -> str:
    # A UDP connect selects an interface without sending a packet.
    address = os.getenv("PAYDA_LAN_IP")
    if not address:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 80))
            address = probe.getsockname()[0]
    if not any(IPv4Address(address) in subnet for subnet in NETWORKS):
        raise ValueError("No private IPv4 interface")
    return address


def phone_app(address: str, token: str, deadline: float, workshop: APIRouter | None = None, *, study: bool = False) -> FastAPI:
    phone = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    phone.include_router(documents)
    # Only paired student actions, never teacher generation or publication.
    if workshop is not None:
        from .learning import AiAssistRequest
        from .tutor import ASSIST_STUDENT_ACTIONS

        @phone.get("/api/phone/features")
        def features():
            return {"study": study}

        allowed = {
            "/learn/topics": "GET",
            "/learn/rooms/{code}/join": "POST", "/learn/answer": "POST",
            "/learn/assignments": "GET", "/learn/assignments/answer": "POST",
        }
        for route in workshop.routes:
            if route.path == "/learn/ai-assist":
                assist = route.endpoint

                @phone.post("/api/v1/learn/ai-assist")
                async def student_assist(
                    body: AiAssistRequest, x_attempt: str | None = Header(default=None, max_length=100)
                ):
                    if body.action not in ASSIST_STUDENT_ACTIONS or not x_attempt:
                        raise HTTPException(403, "Yalnızca öğrenci desteği kullanılabilir.")
                    return await assist(body, x_attempt=x_attempt, x_owner=None)

            if study and route.path == "/learn/solo":
                for method in route.methods & {"POST", "DELETE"}:
                    phone.add_api_route("/api/v1" + route.path, route.endpoint,
                                        methods=[method], status_code=route.status_code)
            method = allowed.get(route.path)
            if method and method in route.methods:
                phone.add_api_route("/api/v1" + route.path, route.endpoint, methods=[method])
        assets = WEB.parent / "public" / "atolye"
        if assets.is_dir():
            phone.mount("/atolye", StaticFiles(directory=assets, html=True))

    @phone.middleware("http")
    async def protect(request: Request, call_next):
        origin = request.headers.get("origin")
        if (monotonic() >= deadline or str(request.base_url).rstrip("/") != address
                or (origin and origin != address)):
            return JSONResponse({"detail": "Bağlantı geçersiz."}, status_code=403)
        if request.url.path.startswith("/api/"):
            value = request.headers.get("x-payda-session", "")
            if not secrets.compare_digest(value.encode(), token.encode()):
                return JSONResponse({"detail": "Bilgisayardan QR kodu yeniden okutun."}, status_code=401)
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    if (WEB / "index.html").is_file():
        phone.mount("/", StaticFiles(directory=WEB, html=True))
    return phone


def begin(workshop: APIRouter | None = None, *, study: bool = False) -> Session:
    host = lan_address()
    cert, key = os.getenv("PAYDA_TLS_CERT"), os.getenv("PAYDA_TLS_KEY")
    if bool(cert) != bool(key):
        raise ValueError("Both certificate and key are required")
    protocol = "https" if cert else "http"
    address = f"{protocol}://{host}:{PORT}"
    token = secrets.token_urlsafe(32)
    deadline = monotonic() + LIFETIME
    data = BytesIO()
    qrcode.make(f"{address}/#payda={token}").save(data, format="PNG")
    server = uvicorn.Server(uvicorn.Config(
        phone_app(address, token, deadline, workshop, study=study), host=host, port=PORT, proxy_headers=False,
        ssl_certfile=cert, ssl_keyfile=key, access_log=False, log_level="error",
        limit_concurrency=24, timeout_graceful_shutdown=3,
    ))
    worker = Thread(target=server.run, daemon=True)
    worker.start()
    limit = monotonic() + 5
    while not server.started:
        if not worker.is_alive() or monotonic() >= limit:
            server.should_exit = True
            raise OSError("Phone listener unavailable")
        sleep(0.03)
    timer = Timer(max(0, deadline-monotonic()), setattr, args=(server, "should_exit", True))
    timer.daemon = True
    timer.start()
    return Session(server, int(time()+deadline-monotonic()), base64.b64encode(data.getvalue()).decode(), address, study)


@router.post("/{action}")
def control(action: str, request: Request):
    global _session
    origin = request.headers.get("origin")
    # No cross-origin or forwarded access to the desktop control.
    if (request.url.hostname not in {"127.0.0.1", "localhost", "::1"}
            or not request.client or request.client.host not in {"127.0.0.1", "::1"}
            or origin != str(request.base_url).rstrip("/")
            or request.headers.get("x-payda-control") != "desktop"):
        raise HTTPException(403, "Telefon bağlantısını bilgisayarınızdan yönetin.")
    with _lock:
        if _session and (_session.expires <= time() or _session.server.should_exit):
            _session.server.should_exit = True
            _session = None
        if action == "stop":
            if _session:
                _session.server.should_exit = True
                _session = None
        elif action in ("start", "start-study"):
            if _session and action == "start-study" and not _session.study:
                raise HTTPException(409, "Önce mevcut telefon bağlantısını kapatın.")
            if not _session:
                try:
                    workshop = getattr(request.app.state, "workshop", None)
                    _session = begin(workshop, study=True) if action == "start-study" else begin(workshop)
                except (OSError, ValueError):
                    raise HTTPException(503, "Özel Wi-Fi ağına bağlanıp tekrar deneyin. 8232 portunu ve varsa HTTPS ayarlarını kontrol edin.") from None
        elif action != "status":
            raise HTTPException(404)
        data = ({"expires": _session.expires, "image": _session.image, "address": _session.address, "study": _session.study}
                if _session else {})
        data["supports_study"] = True
        data["tls"] = bool(os.getenv("PAYDA_TLS_CERT"))
        return JSONResponse(data, headers={"Cache-Control": "no-store"})

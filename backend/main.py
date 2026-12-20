import asyncio
import os
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import database as db, generation, jobs
from . import review, exports, phone, learning, workshop_jobs
from .documents.upload_router import router as documents
from fastapi.staticfiles import StaticFiles
from .schemas import Mutation, Revision, Finding, EditRevision, Decision, Report
from .schemas import Generate, Job, Accepted
from .schemas import AddText, CreateProject, EditSource, Problem, Project, Source


def status_title(status: int) -> str:
    # Keep the published API wording stable across Python 3.12 and 3.13.
    return "Unprocessable Entity" if status == 422 else HTTPStatus(status).phrase


def problem(request, status, detail, current_rev=None, *, headers=None):
    body = Problem(
        type=f"urn:payda:http:{status}",
        title=status_title(status),
        status=status,
        detail=detail,
        instance=request.url.path,
        current_rev=current_rev,
    )
    return JSONResponse(
        body.model_dump(exclude_none=True),
        status_code=status,
        media_type="application/problem+json",
        headers=headers,
    )


def create_app(path=None, *, generator=generation.generate, checker=generation.check):
    target = Path(path or os.getenv("PAYDA_DB", "data/payda.sqlite"))
    engine = create_engine(URL.create("sqlite", database=str(target)))

    @asynccontextmanager
    async def lifespan(app):
        target.parent.mkdir(parents=True, exist_ok=True)
        db.Base.metadata.create_all(engine)
        learning.initialize_solo(engine)
        app.state.workshop_queue = workshop_jobs.WorkshopQueue(engine)
        app.state.workshop_queue.start()
        app.state.worker = jobs.Worker(engine, generator, checker)
        app.state.worker.recover()
        async def cleanup():
            while True:
                await asyncio.sleep(60)
                try:
                    with engine.begin() as conn:
                        learning.expire_solo(conn)
                except OperationalError:
                    # Retry on the next tick when another writer holds the database.
                    continue

        cleanup_task = asyncio.create_task(cleanup())
        task = asyncio.create_task(app.state.worker.run())
        app.state.worker_task = task
        try:
            yield
        finally:
            task.cancel()
            cleanup_task.cancel()
            app.state.workshop_queue.close()
            await asyncio.gather(task, cleanup_task, return_exceptions=True)
            engine.dispose()

    app = FastAPI(
        title="PAYDA • Proje ve kaynak API",
        version="1.5.0",
        description="Tek bilgisayarda yerel geliştirme. Kullanıcı hesabı yok.",
        servers=[{"url": "http://127.0.0.1:8231"}],
        lifespan=lifespan,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        if isinstance(error.detail, dict):
            return problem(
                request,
                error.status_code,
                error.detail["message"],
                error.detail.get("current_rev"),
                headers=error.headers,
            )
        return problem(request, error.status_code, error.detail, headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, error):
        fields = ", ".join(".".join(map(str, e["loc"])) for e in error.errors()[:5])
        return problem(request, 422, f"Geçersiz istek. Alanları kontrol edin: {fields}")

    @app.exception_handler(OperationalError)
    async def busy(request, error):
        return problem(request, 503, "Veritabanı kullanılamıyor. Tekrar deneyin.")

    errors = {
        code: {
            "description": status_title(code),
            "content": {
                "application/problem+json": {"schema": Problem.model_json_schema()}
            },
        }
        for code in (404, 409, 422, 503)
    }
    api = APIRouter(prefix="/api/v1", responses=errors)

    @api.get("/capabilities")
    def capabilities():
        return {"service": "payda-web", "capabilities": ["materials", "workshop"]}

    @api.get("/health")
    def health() -> dict[str, str]:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM projects LIMIT 1"))
        return {
            "status": "ok",
            "database": "ok",
            "service": "payda-web",
            "ai": "groq_gemini",
            "model_status": "checked_on_generation",
            "worker": "stopped" if app.state.worker_task.done() else "running",
        }

    @api.post("/projects", status_code=201, response_model_exclude_none=True)
    def create_project(body: CreateProject, response: Response) -> Project:
        with engine.begin() as conn:
            project = db.create(conn, body)
        response.headers["Location"] = "/api/v1/projects/" + project["id"]
        return project

    @api.get("/projects", response_model_exclude_none=True)
    def list_projects(
        limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=2**31 - 1)
    ) -> list[Project]:
        with engine.connect() as conn:
            return db.recent(conn, limit, offset)

    @api.get("/projects/{pid}", response_model_exclude_none=True)
    def project(pid: UUID) -> Project:
        with engine.connect() as conn:
            return db.get(conn, pid)

    @api.delete("/projects/{pid}")
    def delete_project(pid: UUID) -> dict[str, bool]:
        with engine.begin() as conn:
            db.remove(conn, pid)
        return {"deleted": True}

    @api.post("/projects/{pid}/sources", status_code=201)
    def add_source(pid: UUID, body: AddText) -> Source:
        with engine.begin() as conn:
            return db.write_source(conn, pid, body)

    @api.put("/projects/{pid}/sources/{sid}")
    def edit_source(pid: UUID, sid: UUID, body: EditSource) -> Source:
        with engine.begin() as conn:
            return db.write_source(conn, pid, body, sid)

    @api.post(
        "/projects/{pid}/generate",
        status_code=202,
        responses={202: {"headers": {"Location": {"schema": {"type": "string"}}}}},
    )
    def generate_project(
        pid: UUID,
        body: Generate,
        response: Response,
        idempotency_key: str | None = Header(None, min_length=1, max_length=128),
    ) -> Accepted:
        if app.state.worker_task.done():
            raise HTTPException(503, "Üretim kuyruğu çalışmıyor.")
        with engine.begin() as conn:
            accepted = jobs.enqueue(conn, pid, body, idempotency_key)
        app.state.worker_task.get_loop().call_soon_threadsafe(app.state.worker.wake.set)
        response.headers["Location"] = f"/api/v1/jobs/{accepted['job_id']}"
        return accepted

    @api.get("/jobs/{jid}", response_model_exclude_none=True)
    def get_job(jid: UUID) -> Job:
        with engine.connect() as conn:
            return jobs.inspect_job(conn, jid)

    @api.delete("/jobs/{jid}", response_model_exclude_none=True)
    def cancel_job(jid: UUID) -> Job:
        with engine.begin() as conn:
            return jobs.inspect_job(conn, jid, cancel=True)

    @api.patch("/projects/{pid}/revisions", response_model_exclude_none=True)
    def revise(pid: UUID, body: EditRevision) -> Revision:
        with engine.begin() as conn:
            return review.apply(conn, pid, body, "edit")

    @api.post("/projects/{pid}/checks", response_model_exclude_none=True)
    def run_checks(pid: UUID, body: Mutation) -> Report:
        with engine.begin() as conn:
            return review.apply(conn, pid, body, "checks")

    @api.post("/projects/{pid}/findings/{fid}/review", response_model_exclude_none=True)
    def decide(pid: UUID, fid: UUID, body: Decision) -> Finding:
        with engine.begin() as conn:
            return review.apply(conn, pid, body, "decide", fid)

    @api.post("/projects/{pid}/approve", response_model_exclude_none=True)
    def approve(pid: UUID, body: Mutation) -> Project:
        with engine.begin() as conn:
            return review.apply(conn, pid, body, "approve")

    api.include_router(exports.routes(engine))
    app.state.workshop = learning.routes(engine)
    api.include_router(app.state.workshop)
    api.include_router(workshop_jobs.routes(engine, app.state))
    app.include_router(api)
    app.include_router(documents)
    app.include_router(phone.router)
    workshop = phone.WEB.parent / "public" / "atolye"
    if workshop.is_dir():
        app.mount(
            "/atolye", StaticFiles(directory=workshop, html=True), name="workshop"
        )
    if (phone.WEB / "index.html").is_file():
        app.mount("/", StaticFiles(directory=phone.WEB, html=True), name="web")
    return app


app = create_app()

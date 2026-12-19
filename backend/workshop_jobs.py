"""Persistent workshop queue. One worker per local PAYDA server."""

import hashlib
import json
import logging
import secrets
import threading
import time
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import Field
from sqlalchemy import (
    JSON,
    Column,
    Integer,
    String,
    Table,
    UniqueConstraint,
    delete,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.exc import OperationalError

from . import tutor
from .ai.source_tools import MAX_SOURCE, split_source
from .database import Base
from .schemas import Input

log = logging.getLogger(__name__)
MAX_ACTIVE = 8
RETENTION = 86400
STEPS = ("initial", "plain", "probe", "transfer")
PROGRESS = {
    "SOURCE_ANALYSIS": 10,
    "QUESTION_GENERATION": 30,
    "SUPPORT_GENERATION": 65,
    "VALIDATION": 85,
}
Key = Annotated[
    str,
    Header(
        alias="X-Generation-Key",
        min_length=32,
        max_length=128,
        pattern="^[A-Za-z0-9_-]+$",
    ),
]

jobs = Table(
    "workshop_generations",
    Base.metadata,
    Column("id", String, primary_key=True),
    Column("owner", String, nullable=False),
    Column("idem", String, nullable=False),
    Column("fingerprint", String, nullable=False),
    Column("created", Integer, nullable=False),
    Column("updated", Integer, nullable=False),
    Column("status", String, nullable=False, index=True),
    Column("stage", String, nullable=False),
    Column("progress", Integer, nullable=False),
    Column("request", JSON),
    Column("lesson", JSON),
    Column("error", String),
    UniqueConstraint("owner", "idem"),
)


class Draft(Input):
    source: str = Field(min_length=3, max_length=MAX_SOURCE)
    goal: str = Field(min_length=3, max_length=200)


class Generation(Input):
    job_id: UUID
    status: Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
    stage: Literal[
        "QUEUED",
        "SOURCE_ANALYSIS",
        "QUESTION_GENERATION",
        "SUPPORT_GENERATION",
        "VALIDATION",
        "SUCCEEDED",
        "FAILED",
        "CANCELLED",
    ]
    progress: int = Field(ge=0, le=100)
    lesson: tutor.Lesson | None = None
    error: str | None = None


class Block(Input):
    block_id: str
    text: str


class Sources(Input):
    blocks: list[Block]
    by_step: dict[str, list[tutor.WorkshopSourceRef]]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def blocks(source):
    # IDs must be identical for retrieval, teacher review and publication.
    return {part.block_id: part.text for part in split_source(source)}


def references(lesson):
    return {
        step: q.source_refs
        for step in STEPS
        if (q := getattr(lesson, step)) and q.source_refs
    }


def link_direct_prices(lesson, body):
    # Only link the exact questions built from source pairs, never infer a
    # source from a shared word or an isolated number.
    direct = tutor._direct_prices(body.source, body.goal)
    if not direct:
        return
    draft, plain = direct
    matches = [
        (key, match.group())
        for key, line in blocks(body.source).items()
        for match in tutor.PRICE_PAIR.finditer(line)
    ]
    if len(matches) != 3:
        return
    for step, index in (("initial", 0), ("plain", 0), ("probe", 1), ("transfer", 2)):
        q = getattr(lesson, step)
        expected = plain if step == "plain" else getattr(draft, step)
        if q and not q.source_refs and q.prompt == expected.prompt:
            key, excerpt = matches[index]
            q.source_refs = [tutor.WorkshopSourceRef(block_id=key, excerpt=excerpt)]


def check_refs(lesson, source):
    parts = blocks(source)
    for step, refs in references(lesson).items():
        for ref in refs:
            if ref.excerpt not in parts.get(ref.block_id, ""):
                raise HTTPException(
                    422, f"{step} için alıntı ilgili kaynak bloğunda bulunamadı."
                )


def owned(conn, job_id, key):
    row = conn.execute(select(jobs).where(jobs.c.id == str(job_id))).first()
    if not row or not key or not secrets.compare_digest(row.owner, digest(key)):
        raise HTTPException(404, "Üretim işi bulunamadı.")
    return row


def view(row):
    return Generation(
        job_id=row.id,
        status=row.status,
        stage=row.stage,
        progress=row.progress,
        lesson=row.lesson,
        error=row.error,
    )


def expire(conn):
    conn.execute(
        delete(jobs).where(
            jobs.c.status.in_(("SUCCEEDED", "FAILED", "CANCELLED")),
            jobs.c.updated < int(time.time()) - RETENTION,
        )
    )


class Cancelled(Exception):
    pass


class WorkshopQueue:
    def __init__(self, engine):
        self.engine = engine
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread = threading.Thread(
            target=self.run, name="payda-workshop", daemon=True
        )

    def start(self):
        with self.engine.begin() as conn:
            expire(conn)
            conn.execute(
                update(jobs)
                .where(jobs.c.status == "RUNNING")
                .values(
                    status="QUEUED",
                    stage="QUEUED",
                    progress=0,
                    updated=int(time.time()),
                )
            )
        self.thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        self.thread.join(timeout=2)

    def claim(self):
        with self.engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            row = conn.execute(
                select(jobs)
                .where(jobs.c.status == "QUEUED")
                .order_by(jobs.c.created, jobs.c.id)
                .limit(1)
            ).first()
            if row:
                conn.execute(
                    update(jobs)
                    .where(jobs.c.id == row.id)
                    .values(
                        status="RUNNING",
                        stage="SOURCE_ANALYSIS",
                        progress=10,
                        updated=int(time.time()),
                    )
                )
            return row

    def change(self, job_id, **values):
        while not self.stop.is_set():
            try:
                with self.engine.begin() as conn:
                    result = conn.execute(
                        update(jobs)
                        .where(jobs.c.id == job_id, jobs.c.status == "RUNNING")
                        .values(updated=int(time.time()), **values)
                    )
                    if not result.rowcount:
                        raise Cancelled()
                return
            except OperationalError:
                self.stop.wait(0.25)
        raise Cancelled()

    def process(self, row):
        def progress(stage):
            self.change(row.id, stage=stage, progress=PROGRESS[stage])

        try:
            body = Draft.model_validate(row.request)
            lesson = tutor.generate(body.source, body.goal, progress=progress)
            progress("VALIDATION")
            tutor.check_lesson(lesson)
            tutor.check_alignment(lesson)
            link_direct_prices(lesson, body)
            check_refs(lesson, body.source)
        except Cancelled:
            raise
        except HTTPException as exc:
            self.change(
                row.id, status="FAILED", error=str(exc.detail)[:500], request=None
            )
        except Exception as exc:  # noqa: BLE001 - isolate model failures, never log source text
            log.error("Workshop job %s failed (%s)", row.id, type(exc).__name__)
            self.change(
                row.id,
                status="FAILED",
                error="Üretim tamamlanamadı. Yeniden deneyin.",
                request=None,
            )
        else:
            self.change(
                row.id,
                status="SUCCEEDED",
                stage="SUCCEEDED",
                progress=100,
                lesson=lesson.model_dump(exclude_none=True),
            )

    def run(self):
        while not self.stop.is_set():
            try:
                self.wake.clear()
                row = self.claim()
                if row:
                    self.process(row)
                else:
                    self.wake.wait(30)
            except Cancelled:
                continue
            except OperationalError:
                self.stop.wait(0.5)


def routes(engine, state):
    api = APIRouter(prefix="/learn/generations", tags=["Atölye üretimi"])

    @api.post(
        "",
        status_code=202,
        response_model_exclude_none=True,
        responses={429: {"description": "Kuyruk dolu"}},
    )
    def enqueue(
        body: Draft,
        response: Response,
        key: Key,
        idempotency_key: str = Header(min_length=1, max_length=128),
    ) -> Generation:
        queue = state.workshop_queue
        tutor.screen([body.source, body.goal])
        owner = digest(key)
        payload = body.model_dump()
        fingerprint = digest(json.dumps(payload, sort_keys=True))
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            expire(conn)
            row = conn.execute(
                select(jobs).where(
                    jobs.c.owner == owner, jobs.c.idem == digest(idempotency_key)
                )
            ).first()
            if row and row.fingerprint != fingerprint:
                raise HTTPException(
                    409, "Aynı istek anahtarıyla farklı içerik gönderilemez."
                )
            if not row:
                if not queue.thread.is_alive():
                    raise HTTPException(503, "Üretim işçisi çalışmıyor.")
                if (
                    conn.scalar(
                        select(func.count())
                        .select_from(jobs)
                        .where(jobs.c.status.in_(("QUEUED", "RUNNING")))
                    )
                    >= MAX_ACTIVE
                ):
                    raise HTTPException(
                        429, "Üretim kuyruğu dolu. Daha sonra tekrar deneyin."
                    )
                jid = str(uuid4())
                now = int(time.time())
                conn.execute(
                    insert(jobs).values(
                        id=jid,
                        owner=owner,
                        idem=digest(idempotency_key),
                        fingerprint=fingerprint,
                        created=time.time_ns(),
                        updated=now,
                        request=payload,
                        status="QUEUED",
                        stage="QUEUED",
                        progress=0,
                    )
                )
                row = owned(conn, jid, key)
        queue.wake.set()
        response.headers["Location"] = f"/api/v1/learn/generations/{row.id}"
        response.headers["Cache-Control"] = "no-store"
        return view(row)

    @api.get("/{job_id}", response_model_exclude_none=True)
    def status(job_id: UUID, key: Key, response: Response) -> Generation:
        response.headers["Cache-Control"] = "no-store"
        with engine.connect() as conn:
            return view(owned(conn, job_id, key))

    @api.delete("/{job_id}", response_model_exclude_none=True)
    def cancel(job_id: UUID, key: Key, response: Response) -> Generation:
        response.headers["Cache-Control"] = "no-store"
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            row = owned(conn, job_id, key)
            if row.status in ("SUCCEEDED", "FAILED"):
                raise HTTPException(409, "Tamamlanan iş iptal edilemez.")
            conn.execute(
                update(jobs)
                .where(jobs.c.id == row.id)
                .values(
                    status="CANCELLED",
                    stage="CANCELLED",
                    request=None,
                    lesson=None,
                    updated=int(time.time()),
                )
            )
            return view(owned(conn, job_id, key))

    @api.get("/{job_id}/sources")
    def sources(job_id: UUID, key: Key, response: Response) -> Sources:
        response.headers["Cache-Control"] = "no-store"
        with engine.connect() as conn:
            row = owned(conn, job_id, key)
        if row.status != "SUCCEEDED":
            raise HTTPException(409, "Başarılı üretim sonucu gerekli.")
        return Sources(
            blocks=[
                Block(block_id=k, text=v)
                for k, v in blocks(row.request["source"]).items()
            ],
            by_step=references(tutor.Lesson.model_validate(row.lesson)),
        )

    return api

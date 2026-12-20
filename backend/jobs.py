"""One local worker. SQLite owns the queue, not the HTTP request."""

import asyncio
import logging
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import insert, select, update

from . import database as db, generation, review, planning
from .ai.cloud_client import CloudError
from .cloud_messages import cloud_error_message
from .database import Jobs, Projects, now
from .schemas import Revision

ACTIVE = ("QUEUED", "RUNNING")
LIMIT = 3
logger = logging.getLogger(__name__)


def selected(project):
    return [
        b
        for s in project["sources"]
        for b in s["blocks"]
        if b["included"] and b["teacher_confirmed"]
    ]


def enqueue(conn, pid, body, key):
    conn.exec_driver_sql("BEGIN IMMEDIATE")
    pid = str(pid)
    project = db.get(conn, pid)
    payload = body.model_dump(mode="json", exclude_none=True)
    query = select(Jobs).where(Jobs.project_id == pid)
    if key:
        prior = conn.execute(query.where(Jobs.key == key)).first()
        if prior:
            if prior.payload != payload:
                raise HTTPException(
                    409, "Bu işlem anahtarı farklı bir istekte kullanıldı."
                )
            return dict(job_id=prior.id, status=prior.status)
    if project["rev"] != body.base_rev:
        raise HTTPException(
            409, {"message": "Projeyi yeniden açın.", "current_rev": project["rev"]}
        )
    active = conn.execute(query.where(Jobs.status.in_(ACTIVE))).first()
    if active:
        if active.payload == payload and key == active.key:
            return dict(job_id=active.id, status=active.status)
        raise HTTPException(409, "Projenin çalışan bir üretim görevi var.")
    if project["status"] not in ("SOURCES_READY", "IN_REVIEW"):
        raise HTTPException(422, "Önce seçilen kaynak bloklarını onaylayın.")
    review.validate_target(project, payload)
    if sum(len(b["text"]) for b in selected(project)) > 10000:
        raise HTTPException(422, "Üretim için daha kısa bir bölüm seçin.")
    planning.create(payload, selected(project))
    jid, stamp = str(uuid4()), now()
    conn.execute(
        insert(Jobs).values(
            id=jid,
            project_id=pid,
            payload=payload,
            key=key,
            attempts=0,
            status="QUEUED",
            created_at=stamp,
            updated_at=stamp,
        )
    )
    return dict(job_id=jid, status="QUEUED")


def inspect_job(conn, jid, cancel=False):
    if cancel:
        conn.execute(
            update(Jobs)
            .where(Jobs.id == str(jid), Jobs.status.in_(ACTIVE))
            .values(status="CANCELLED", updated_at=now())
        )
    row = conn.execute(select(Jobs).where(Jobs.id == str(jid))).first()
    if row is None:
        raise HTTPException(404, "Görev bulunamadı.")
    progress, stage = {
        "QUEUED": (0, "Sırada"),
        "RUNNING": (min(90, 10 + 25 * row.attempts), "Üretiliyor"),
        "SUCCEEDED": (100, "Öğretmen incelemesine hazır"),
        "FAILED": (100, "Üretim başarısız"),
        "CANCELLED": (100, "İptal edildi"),
    }[row.status]
    return dict(
        id=row.id,
        project_id=row.project_id,
        status=row.status,
        attempts=row.attempts,
        created_at=row.created_at,
        updated_at=row.updated_at,
        progress_percent=progress,
        stage_message=stage,
        error_message=row.error_message,
        result_rev=row.result_rev,
    )


class Worker:
    def __init__(self, engine, generate, check):
        self.engine = engine
        self.generate = generate
        self.check = check
        self.wake = asyncio.Event()

    def recover(self):
        with self.engine.begin() as conn:
            conn.execute(
                update(Jobs)
                .where(Jobs.status == "RUNNING")
                .values(
                    status="FAILED",
                    error_message="Servis yeniden başladı. Tekrar deneyin.",
                    updated_at=now(),
                )
            )

    def claim(self):
        with self.engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            row = conn.execute(
                select(Jobs)
                .where(Jobs.status == "QUEUED")
                .order_by(Jobs.created_at, Jobs.id)
                .limit(1)
            ).first()
            if row:
                conn.execute(
                    update(Jobs)
                    .where(Jobs.id == row.id)
                    .values(status="RUNNING", updated_at=now())
                )
            return row

    def change(self, jid, **fields):
        with self.engine.begin() as conn:
            return conn.execute(
                update(Jobs)
                .where(Jobs.id == jid, Jobs.status == "RUNNING")
                .values(updated_at=now(), **fields)
            ).rowcount

    def finish(self, job, rev):
        # The model ran outside this transaction. Re-check both the job and revision.
        with self.engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            if conn.scalar(select(Jobs.status).where(Jobs.id == job.id)) != "RUNNING":
                return
            pid = job.project_id
            fields = conn.scalar(
                select(Projects.metadata_fields).where(Projects.id == pid)
            )
            fields.update(
                learning_goal=rev["learning_goal"],
                current_revision=rev,
                support_preferences=job.payload["support_preferences"],
            )
            saved = conn.execute(
                update(Projects)
                .where(Projects.id == pid, Projects.rev == job.payload["base_rev"])
                .values(rev=rev["rev"], metadata_fields=fields, updated_at=now())
            )
            conn.execute(
                update(Jobs)
                .where(Jobs.id == job.id)
                .values(
                    status="SUCCEEDED" if saved.rowcount else "CANCELLED",
                    result_rev=rev["rev"] if saved.rowcount else None,
                    updated_at=now(),
                )
            )

    async def process(self, job):
        with self.engine.connect() as conn:
            project = db.get(conn, job.project_id)
        blocks = selected(project)
        task = {
            k: project[k]
            for k in (
                "subject",
                "grade_level",
                "output_language",
                "estimated_minutes",
                "question_count",
            )
        }
        task.update(
            job.payload,
            blocks=[{"block": i, "text": b["text"]} for i, b in enumerate(blocks, 1)],
        )
        task["pedagogical_plan"] = planning.create(job.payload, blocks)
        if job.payload.get("regenerate_item_id"):
            rev = project["current_revision"]
            planning.ensure(rev)
            task["pedagogical_plan"] = rev["pedagogical_plan"]
            target = review.target(
                project["current_revision"],
                job.payload["variant_kind"],
                job.payload["regenerate_item_id"],
            )
            task["fixed_pair"] = planning.family_context(rev, target, blocks)
            task.update(question_count=1, previous_prompt=target["prompt"])
        feedback = ""
        for attempt in range(1, LIMIT + 1):
            if not self.change(job.id, attempts=attempt):
                return
            try:
                raw = await self.generate(task, feedback)
                draft = generation.Draft.model_validate(raw)
                feedback = planning.check_draft(task, draft) or self.check(
                    draft, blocks, task["question_count"]
                )
            except generation.GuidanceError as error:
                feedback = str(error)
            except ValueError:
                feedback = "Şemaya uygun eksiksiz JSON döndür."
            if not feedback:
                result = generation.revision(draft, blocks, job.payload, now())
                if job.payload.get("regenerate_item_id"):
                    result = review.merge(project, job.payload, result)
                    if not result:
                        feedback = (
                            "Önceki sorudan ve diğer sürümden farklı bir soru yaz."
                        )
                        continue
                review.inspect(
                    project, result, reset=bool(job.payload.get("regenerate_item_id"))
                )
                self.finish(
                    job, Revision.model_validate(result).model_dump(mode="json")
                )
                return
        self.change(
            job.id,
            status="FAILED",
            error_message="Üç denemede kontroller geçilemedi."
            + (f" Son kontrol — {feedback}" if self.check is generation.check else ""),
        )

    async def run(self):
        while True:
            self.wake.clear()
            job = self.claim()
            if not job:
                await self.wake.wait()
                continue
            try:
                await asyncio.wait_for(self.process(job), timeout=85)
            except (TimeoutError, httpx.TimeoutException):
                self.change(
                    job.id,
                    status="FAILED",
                    error_message="Üretim süresi doldu. Daha kısa kaynak veya daha az soru deneyin.",
                )
            except CloudError as exc:
                self.change(job.id, status="FAILED", error_message=cloud_error_message(exc))
            except httpx.HTTPError:
                self.change(
                    job.id, status="FAILED", error_message="Bulut hizmeti kullanılamıyor. API anahtarlarını, kotayı ve bağlantıyı kontrol edin."
                )
            except Exception as exc:
                logger.error("Job %s: %s", job.id, type(exc).__name__)
                self.change(
                    job.id, status="FAILED", error_message="Görev tamamlanamadı."
                )

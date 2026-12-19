"""Local workshop. One immutable, teacher-approved activity per room."""

import os
import secrets
from time import time as solo_clock
from collections import Counter
from hashlib import sha256
from typing import Literal
from uuid import UUID


from fastapi import APIRouter, HTTPException, Header, Request, Response
from pydantic import Field
from sqlalchemy import Table, Column, String, JSON, Integer, select, insert, update, delete

from .database import Base, Projects, now
from .quality.workshop import STEPS, source_error
from .schemas import Input
from . import tutor, workshop_jobs
from .workshop_jobs import Draft
from .workshop_metrics import Outcomes, TransferRate, insights

rooms = Table(
    "classrooms",
    Base.metadata,
    Column("code", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("owner", String, nullable=False),
    Column("lesson", JSON, nullable=False),
    Column("created_at", String, nullable=False),
)
attempts = Table(
    "practice",
    Base.metadata,
    Column("id", String, primary_key=True),
    Column("room", String, index=True),
    Column("state", JSON, nullable=False),
    Column("last_activity", Integer),
)


class Publish(Input):
    generation_id: UUID | None = None
    name: str = Field(min_length=1, max_length=64)
    lesson: tutor.Lesson
    approved: bool = Field(strict=True)
    project_id: UUID | None = None
    project_rev: int | None = Field(default=None, ge=0, strict=True)
    reviewed: list[Literal["initial", "plain", "probe", "transfer"]] = Field(default_factory=list)


class Reply(Input):
    step: Literal["initial", "plain", "probe", "transfer"]
    choice: int = Field(strict=True, ge=0, le=2)
    confidence: Literal["sure", "unsure", "guess"]
    listened: bool = False


class PublishedRoom(Input):
    code: str
    key: str


class PublicQuestion(Input):
    prompt: str
    options: list[str]


class WorkshopFeedback(Input):
    correct: bool
    note: str
    route: Literal["direct", "reading", "foundation", "strategy"] | None = None
    support: str | None = None
    hint: str | None = None


class WorkshopStep(Input):
    id: str
    skill: str
    step: Literal["initial", "plain", "probe", "transfer", "done"]
    feedback: WorkshopFeedback | None
    question: PublicQuestion | None = None
    scores: dict[str, bool] | None = None
    suggestion: str | None = None


class WrongChoice(Input):
    id: str
    ad: str
    count: int


class ClassroomReport(Input):
    name: str
    skill: str
    started: int
    completed: int
    initial: int
    transfer: int
    confident_errors: int
    routes: dict[str, int]
    wrong_choices: list[WrongChoice] | None = None
    wrong_choices_by_step: dict[str, list[WrongChoice]] | None = None
    listened: int | None = None
    selected_options: dict[str, dict[str, str]] | None = None
    untagged_errors: dict[str, int] | None = None
    outcomes: Outcomes | None = None
    recovery: TransferRate | None = None
    transfer_by_route: dict[str, TransferRate] | None = None
    transfer_by_confidence: dict[str, TransferRate] | None = None
    transfer_by_misconception: dict[str, TransferRate] | None = None


def digest(key):
    return sha256(key.encode()).hexdigest()


def owner(conn, code, key):
    row = conn.execute(select(rooms).where(rooms.c.code == code)).first()
    if not row or not secrets.compare_digest(row.owner, digest(key)):
        raise HTTPException(403, "Sınıf yönetim anahtarı geçersiz.")
    return row


def present(identifier, state, feedback=None):
    step = state["step"]
    result = dict(id=identifier, skill=state["skill"], step=step, feedback=feedback)
    if step != "done":
        result["question"] = state["questions"][step]["public"]
    else:
        result["scores"] = state["scores"]
        result["suggestion"] = (
            "Başka bir örnekte tekrar dene."
            if not state["scores"]["transfer"]
            else "Pekiştirmek için yarın benzer bir soru çöz."
        )
    return result


def expire_solo(conn):
    ttl = max(1, int(os.getenv("PAYDA_SOLO_TTL_SECONDS", "86400")))
    conn.execute(delete(attempts).where(
        attempts.c.room.is_(None), attempts.c.last_activity <= int(solo_clock()) - ttl
    ))


def initialize_solo(engine):
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(practice)")}
        if "last_activity" not in columns:
            conn.exec_driver_sql("ALTER TABLE practice ADD COLUMN last_activity INTEGER")
        # Give legacy sessions one full inactivity period after migration.
        conn.execute(update(attempts).where(
            attempts.c.room.is_(None), attempts.c.last_activity.is_(None)
        ).values(last_activity=int(solo_clock())))
        expire_solo(conn)


def begin(conn, lesson, room=None):
    identifier = secrets.token_urlsafe(24)
    questions = {}
    for step in ("initial", "plain", "probe", "transfer"):
        q = getattr(lesson, step, None)
        if q is None:
            continue
        wrong_tags = getattr(q, "wrong_tags", None) or [None, None]
        correct_option = (q.correct, None)
        options = [correct_option, *zip(q.wrong, wrong_tags, strict=True)]
        secrets.SystemRandom().shuffle(options)
        questions[step] = dict(
            public=dict(prompt=q.prompt, options=[text for text, _ in options]),
            correct=options.index(correct_option),
            explanation=q.explanation,
            tags=[tag for _, tag in options],
        )
    state = dict(
        skill=lesson.skill,
        step="initial",
        scores={},
        confidence={},
        tags={},
        listened={},
        questions=questions,
        hints={tag: m.hint for tag, m in (lesson.misconceptions or {}).items() if m.hint},
        foundation=lesson.foundation,
        strategy=lesson.strategy,
        reading=getattr(lesson, "reading", None),
        route=None,
    )
    if room is None:
        expire_solo(conn)
    conn.execute(insert(attempts).values(id=digest(identifier), room=room, state=state,
                                        last_activity=int(solo_clock()) if room is None else None))
    return present(identifier, state)


def advance(state, body):
    step = body.step
    if step != state["step"]:
        raise HTTPException(409, "Bu adım zaten yanıtlandı veya henüz açılmadı.")
    q = state["questions"][step]
    correct = body.choice == q["correct"]
    state["scores"][step] = correct
    state["confidence"][step] = body.confidence
    tags = state.setdefault("tags", {})
    question_tags = q.get("tags")
    if not correct and question_tags is not None:
        tag = question_tags[body.choice]
        if tag is not None:
            tags[step] = tag
    listened = state.setdefault("listened", {})
    if body.listened:
        listened[step] = True
    feedback = {"correct": correct}
    if step == "initial" and not correct and "plain" in state["questions"]:
        state["step"] = "plain"
        feedback["note"] = "Aynı soruyu daha kısa soralım."
    elif step == "plain" and correct:
        state["route"] = "reading"
        state["step"] = "transfer"
        feedback.update(support=state["reading"], route="reading", note=q["explanation"])
    elif step == "plain" or (step == "initial" and (not correct or body.confidence != "sure")):
        state["step"] = "probe"
        feedback["note"] = "Ön bilgiyi kısa bir soruyla kontrol edelim."
    elif step == "transfer":
        state["step"] = "done"
        feedback["note"] = q["explanation"]
    else:
        route = (
            ("foundation" if not correct else "strategy")
            if step == "probe"
            else "direct"
        )
        state["route"] = route
        state["step"] = "transfer"
        feedback["note"] = state["questions"]["initial"]["explanation"]
        if route != "direct":
            feedback["support"] = state[route]
            feedback["note"] = q["explanation"] + " " + feedback["note"]
        feedback["route"] = route
    if "support" in feedback:
        # An uncertain guess is weak evidence. Prefer a confirmed error on the
        # prerequisite, then a confident initial error, then the latest error.
        candidates = ["probe", "plain", "initial"]
        if state["confidence"]["initial"] == "sure":
            candidates = ["probe", "initial", "plain"]
        for name in candidates:
            hint = state.get("hints", {}).get(tags.get(name))
            if hint:
                feedback["hint"] = hint
                break
    return feedback


def _price_evidence(question, excerpt):
    verified = tutor._percentage(question)
    if verified is None:
        return None
    amount, rate, _ = verified
    return any((int(a), int(r)) == (amount, rate)
               for a, r in tutor.PRICE_PAIR.findall(excerpt))


def _check_sources(conn, body: Publish):
    has_refs = any(getattr(body.lesson, step) and getattr(body.lesson, step).source_refs for step in STEPS)
    if not has_refs and body.project_id is None and body.project_rev is None:
        return  # Existing text-only and manually created activities.
    if body.project_id is None or body.project_rev is None:
        raise HTTPException(422, "Kaynak alıntılarını doğrulamak için proje ve sürüm gerekli.")
    project = conn.execute(
        select(Projects.rev, Projects.sources).where(Projects.id == str(body.project_id))
    ).first()
    if not project or project.rev != body.project_rev:
        raise HTTPException(409, "Kaynak projesi değişti veya artık kullanılamıyor.")
    blocks = {
        block["id"]: block["text"]
        for source in project.sources for block in source["blocks"]
        if block["included"] and block["teacher_confirmed"]
    }
    error = source_error(body.lesson, blocks, price_pair=_price_evidence)
    if error:
        raise HTTPException(422, error)


def routes(engine):
    api = APIRouter(prefix="/learn", tags=["Öğrenme atölyesi"])

    @api.get("/example", response_model_exclude_none=True)
    def example() -> tutor.Lesson:
        return tutor.example()

    @api.post("/draft", response_model_exclude_none=True)
    def draft(body: Draft) -> tutor.Lesson:
        lesson = tutor.generate(body.source, body.goal)
        tutor.check_lesson(lesson)
        return lesson

    @api.post("/publish", status_code=201, response_model=PublishedRoom)
    def publish(body: Publish, request: Request, x_generation_key: str | None = Header(default=None, max_length=128)):
        if body.generation_id is not None and (body.project_id is not None or body.project_rev is not None):
            raise HTTPException(422, "Bir yayın için tek bir kaynak türü seçin.")
        if not body.approved:
            raise HTTPException(409, "Önce tüm soruları ve cevapları inceleyin.")
        labels = dict(initial="İlk soru", plain="Sade soru", probe="Takip sorusu", transfer="Yeni uygulama")
        reasons = {}
        for step in tutor.check_lesson(
            body.lesson, review_reasons=reasons,
            similarity=getattr(request.app.state, "question_similarity", None),
            similarity_threshold=getattr(request.app.state, "question_similarity_threshold", .94),
        ):
            if step not in body.reviewed:
                if step in reasons:
                    raise HTTPException(422, f"{labels[step]} — {' '.join(reasons[step])} [{step}]")
                raise HTTPException(422, f"{labels[step]} hesapla doğrulanamadı. İşlemi ve seçenekleri kontrol edin. [{step}]")
        tutor.check_alignment(body.lesson)
        tutor.screen([body.name])
        key = secrets.token_urlsafe(32)
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            if body.generation_id is not None:
                job = workshop_jobs.owned(conn, body.generation_id, x_generation_key)
                if job.status != "SUCCEEDED":
                    raise HTTPException(409, "Tamamlanmamış etkinlik yayımlanamaz.")
                source = job.request["source"]
                if body.lesson.source_id and body.lesson.source_id != workshop_jobs.digest(source):
                    raise HTTPException(422, "Dersin kaynağı üretim kaydıyla eşleşmiyor.")
                error = source_error(body.lesson, workshop_jobs.blocks(source), price_pair=_price_evidence)
                if error:
                    raise HTTPException(422, error)
                if any(q and not q.source_refs for q in (
                    body.lesson.initial, body.lesson.plain, body.lesson.probe, body.lesson.transfer
                )):
                    raise HTTPException(422, "Yayımlamadan önce eksik kaynak bağlantılarını tamamlayın.")
            else:
                _check_sources(conn, body)
            while True:
                code = secrets.token_hex(4).upper()
                if not conn.scalar(select(rooms.c.code).where(rooms.c.code == code)):
                    break
            conn.execute(
                insert(rooms).values(
                    code=code,
                    owner=digest(key),
                    name=body.name,
                    lesson=body.lesson.model_dump(),
                    created_at=now(),
                )
            )
        return dict(code=code, key=key)

    @api.post("/rooms/{code}/join", response_model=WorkshopStep, response_model_exclude_unset=True)
    def join(code: str):
        code = code.strip().upper()
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            lesson = conn.scalar(
                select(rooms.c.lesson).where(rooms.c.code == code)
            )
            if not lesson:
                raise HTTPException(404, "Sınıf kodu bulunamadı.")
            return begin(
                conn, tutor.Lesson.model_validate(lesson), code
            )

    @api.post("/solo", response_model=WorkshopStep, response_model_exclude_unset=True)
    def solo(body: Draft | None = None):
        lesson = tutor.generate(body.source, body.goal) if body else tutor.example()
        tutor.check_lesson(lesson)
        with engine.begin() as conn:
            return begin(conn, lesson)

    @api.delete("/solo", status_code=204)
    def abandon(x_attempt: str = Header(max_length=100)) -> Response:
        with engine.begin() as conn:
            result = conn.execute(delete(attempts).where(
                attempts.c.id == digest(x_attempt), attempts.c.room.is_(None)
            ))
            if not result.rowcount:
                raise HTTPException(404, "Bireysel çalışma bulunamadı.")
        return Response(status_code=204)

    @api.post("/answer", response_model=WorkshopStep, response_model_exclude_unset=True)
    def answer(body: Reply, x_attempt: str = Header(max_length=100)):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            expire_solo(conn)
            where = attempts.c.id == digest(x_attempt)
            row = conn.execute(select(attempts).where(where)).first()
            if not row:
                conn.commit()  # Commit expiry even though this response is a 404.
                raise HTTPException(404, "Oturum bulunamadı.")
            state = row.state
            feedback = advance(state, body)
            if state["step"] == "done":
                # Keep only aggregate inputs for a classroom, no question text or answers.
                if row.room:
                    conn.execute(
                        update(attempts)
                        .where(where)
                        .values(
                            state={
                                k: state[k]
                                for k in ("step", "scores", "route", "confidence", "tags", "listened")
                            }
                        )
                    )
                else:
                    conn.execute(delete(attempts).where(where))
            else:
                conn.execute(update(attempts).where(where).values(
                    state=state, last_activity=None if row.room else int(solo_clock())
                ))
            return present(x_attempt, state, feedback)

    @api.get("/rooms/{code}", response_model=ClassroomReport, response_model_exclude_unset=True)
    def report(code: str, x_owner: str = Header(max_length=100), include_insights: bool = False):
        code = code.strip().upper()
        with engine.connect() as conn:
            # Keep the authorization and counts in the same SQLite read snapshot.
            conn.exec_driver_sql("BEGIN")
            room = owner(conn, code, x_owner)
            states = conn.scalars(
                select(attempts.c.state).where(attempts.c.room == code)
            ).all()
        done = [s for s in states if s["step"] == "done"]
        stats = dict(
            name=room.name,
            skill=room.lesson["skill"],
            started=len(states),
            completed=len(done),
            initial=sum(s["scores"]["initial"] for s in done),
            transfer=sum(s["scores"]["transfer"] for s in done),
            confident_errors=sum(
                not s["scores"]["initial"] and s["confidence"]["initial"] == "sure"
                for s in done
            ),
            routes=dict(Counter(s["route"] for s in done)),
        )
        misconceptions = room.lesson.get("misconceptions") or {}
        counts = {}
        for state in states:
            for step, tag in state.get("tags", {}).items():
                if tag is not None:
                    counts.setdefault(step, Counter())[tag] += 1
        listened = sum(any(state.get("listened", {}).values()) for state in done)
        # Legacy reports keep their original shape unless this activity uses the new fields.
        if (
            counts
            or listened
            or misconceptions
            or room.lesson.get("plain")
            or any(room.lesson[step].get("wrong_tags") for step in ("initial", "probe", "transfer"))
        ):
            # Each tag is unique within its step. Resolve against the immutable
            # published choices rather than storing answer text in completed attempts.
            stats["selected_options"] = {
                step: dict(zip(q.get("wrong_tags") or [], q["wrong"]))
                for step in ("initial", "plain", "probe", "transfer")
                if (q := room.lesson.get(step)) and q.get("wrong_tags")
            }
            stats["untagged_errors"] = dict(Counter(
                step for state in states for step, correct in state["scores"].items()
                if not correct and step not in state.get("tags", {})
            ))

            def label(tag):
                ad = misconceptions.get(tag, {}).get("ad", tag)
                return ad.rsplit(" — ", 1)[-1] if ad.endswith("(öneri)") else ad

            by_step = {
                step: [
                    {"id": tag, "ad": label(tag), "count": count}
                    for tag, count in sorted(counter.items(), key=lambda pair: (-pair[1], pair[0]))
                ]
                for step, counter in counts.items()
            }
            stats["wrong_choices"] = by_step.get("initial", [])
            stats["wrong_choices_by_step"] = by_step
            stats["listened"] = listened
        if include_insights or "wrong_choices" in stats:
            stats.update(insights(done))
        return stats

    @api.delete("/rooms/{code}")
    def close(code: str, x_owner: str = Header(max_length=100)):
        code = code.strip().upper()
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            owner(conn, code, x_owner)
            conn.execute(delete(attempts).where(attempts.c.room == code))
            conn.execute(delete(rooms).where(rooms.c.code == code))
        return {"deleted": True}

    return api

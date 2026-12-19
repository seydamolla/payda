"""Local workshop. One immutable, teacher-approved activity per room."""

import secrets
from collections import Counter
from hashlib import sha256
from typing import Literal


from fastapi import APIRouter, HTTPException, Header
from pydantic import Field
from sqlalchemy import Table, Column, String, JSON, select, insert, update, delete

from .database import Base, now
from .schemas import Input
from . import tutor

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
)


class Draft(Input):
    source: str = Field(min_length=3, max_length=4500)
    goal: str = Field(min_length=3, max_length=200)


class Publish(Input):
    name: str = Field(min_length=1, max_length=64)
    lesson: tutor.Lesson
    approved: bool = Field(strict=True)


class Reply(Input):
    step: Literal["initial", "probe", "transfer"]
    choice: int = Field(strict=True, ge=0, le=2)
    confidence: Literal["sure", "unsure", "guess"]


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


def begin(conn, lesson, room=None):
    identifier = secrets.token_urlsafe(24)
    questions = {}
    for step in ("initial", "probe", "transfer"):
        q = getattr(lesson, step)
        options = [q.correct, *q.wrong]
        secrets.SystemRandom().shuffle(options)
        questions[step] = dict(
            public=dict(prompt=q.prompt, options=options),
            correct=options.index(q.correct),
            explanation=q.explanation,
        )
    state = dict(
        skill=lesson.skill,
        step="initial",
        scores={},
        confidence={},
        questions=questions,
        foundation=lesson.foundation,
        strategy=lesson.strategy,
        route=None,
    )
    conn.execute(insert(attempts).values(id=digest(identifier), room=room, state=state))
    return present(identifier, state)


def advance(state, body):
    step = body.step
    if step != state["step"]:
        raise HTTPException(409, "Bu adım zaten yanıtlandı veya henüz açılmadı.")
    q = state["questions"][step]
    correct = body.choice == q["correct"]
    state["scores"][step] = correct
    state["confidence"][step] = body.confidence
    feedback = {"correct": correct}
    if step == "initial" and (not correct or body.confidence != "sure"):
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
    return feedback


def routes(engine):
    api = APIRouter(prefix="/learn", tags=["Öğrenme atölyesi"])

    @api.get("/example")
    def example() -> tutor.Lesson:
        return tutor.example()

    @api.post("/draft")
    def draft(body: Draft) -> tutor.Lesson:
        lesson = tutor.generate(body.source, body.goal)
        tutor.check_lesson(lesson)
        return lesson

    @api.post("/publish", status_code=201)
    def publish(body: Publish):
        if not body.approved:
            raise HTTPException(409, "Önce tüm soruları ve cevapları inceleyin.")
        tutor.check_lesson(body.lesson)
        tutor.screen([body.name])
        key = secrets.token_urlsafe(32)
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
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

    @api.post("/rooms/{code}/join")
    def join(code: str):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            lesson = conn.scalar(
                select(rooms.c.lesson).where(rooms.c.code == code.strip().upper())
            )
            if not lesson:
                raise HTTPException(404, "Sınıf kodu bulunamadı.")
            return begin(
                conn, tutor.Lesson.model_validate(lesson), code.strip().upper()
            )

    @api.post("/solo")
    def solo(body: Draft | None = None):
        lesson = tutor.generate(body.source, body.goal) if body else tutor.example()
        tutor.check_lesson(lesson)
        with engine.begin() as conn:
            return begin(conn, lesson)

    @api.post("/answer")
    def answer(body: Reply, x_attempt: str = Header(max_length=100)):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            where = attempts.c.id == digest(x_attempt)
            row = conn.execute(select(attempts).where(where)).first()
            if not row:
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
                                for k in ("step", "scores", "route", "confidence")
                            }
                        )
                    )
                else:
                    conn.execute(delete(attempts).where(where))
            else:
                conn.execute(update(attempts).where(where).values(state=state))
            return present(x_attempt, state, feedback)

    @api.get("/rooms/{code}")
    def report(code: str, x_owner: str = Header(max_length=100)):
        with engine.connect() as conn:
            # Keep the authorization and counts in the same SQLite read snapshot.
            conn.exec_driver_sql("BEGIN")
            room = owner(conn, code, x_owner)
            states = conn.scalars(
                select(attempts.c.state).where(attempts.c.room == code)
            ).all()
        done = [s for s in states if s["step"] == "done"]
        return dict(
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

    @api.delete("/rooms/{code}")
    def close(code: str, x_owner: str = Header(max_length=100)):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            owner(conn, code, x_owner)
            conn.execute(delete(attempts).where(attempts.c.room == code))
            conn.execute(delete(rooms).where(rooms.c.code == code))
        return {"deleted": True}

    return api

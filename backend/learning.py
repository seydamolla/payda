"""Local workshop. One immutable, teacher-approved activity per room."""

import os
import secrets
from time import time as solo_clock
from collections import Counter, defaultdict
from hashlib import sha256
from typing import Literal
from uuid import UUID


from fastapi import APIRouter, HTTPException, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy import Table, Column, String, JSON, Integer, select, insert, update, delete

from .database import Base, Projects, now
from .quality.workshop import source_error
from .schemas import Input
from . import model_lane, teacher_tasks, tutor, workshop_jobs
from .workshop_jobs import Draft
from .workshop_metrics import Outcomes, TransferRate, error_history, insights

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
attempt_events = Table(
    "attempt_events",
    Base.metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("room", String, index=True, nullable=False),
    Column("attempt", String, index=True, nullable=False),
    Column("step", String, nullable=False),
    Column("choice", Integer, nullable=False),
    Column("selected_option", String, nullable=False),
    Column("correct", Integer, nullable=False),
    Column("confidence", String, nullable=False),
    Column("tag", String, nullable=True),
    Column("route", String, nullable=True),
    Column("listened", Integer, nullable=False),
    Column("created_at", String, nullable=False),
)

TOPICS_CATALOG = [
    {
        "subject": "Matematik",
        "topics": [
            {
                "topic": "Ardışık Yüzde Değişimleri",
                "goal": "Bir tutara uygulanan ardışık yüzde değişimlerini doğru taban üzerinden hesaplar.",
                "grades": [7, 8],
            },
            {
                "topic": "Kesirlerle Toplama ve Çıkarma",
                "goal": "Paydaları eşit olmayan kesirlerle toplama ve çıkarma işlemi yapar.",
                "grades": [5, 6],
            },
            {
                "topic": "Oran ve Orantı",
                "goal": "Doğru ve ters orantı gerektiren günlük yaşam problemlerini çözer.",
                "grades": [6, 7],
            },
            {
                "topic": "Doğrusal Denklemler",
                "goal": "Birinci dereceden bir bilinmeyenli denklemleri kurar ve çözer.",
                "grades": [7, 8],
            },
            {
                "topic": "Doğal Sayılarda Toplama",
                "goal": "İki doğal sayıyı günlük yaşam örnekleriyle toplar.",
                "grades": [1, 2, 3, 4],
            },
            {
                "topic": "Fonksiyonlar",
                "goal": "Verilen bir fonksiyonun bir noktadaki değerini hesaplar.",
                "grades": [9, 10, 11, 12],
            },
        ],
    },
    {
        "subject": "Türkçe",
        "topics": [
            {
                "topic": "Paragrafta Ana Fikir",
                "goal": "Metnin ana fikrini ve yardımcı düşüncelerini ayırt eder.",
                "grades": [5, 6, 7, 8],
            },
            {
                "topic": "Anlam İlişkileri",
                "goal": "Eş anlamlı, zıt anlamlı ve eş sesli sözcükleri bağlamda kullanır.",
                "grades": [5, 6],
            },
            {
                "topic": "Söz Sanatları",
                "goal": "Metinde benzetme, kişileştirme ve konuşturma sanatlarını belirler.",
                "grades": [6, 7, 8],
            },
            {
                "topic": "Heceler ve Sözcükler",
                "goal": "Bir sözcüğü hecelerine ayırır.",
                "grades": [1, 2, 3, 4],
            },
            {
                "topic": "Anlatım Biçimleri",
                "goal": "Bir metindeki anlatım biçimini örnekleriyle belirler.",
                "grades": [9, 10, 11, 12],
            },
        ],
    },
    {
        "subject": "Fen Bilimleri",
        "topics": [
            {
                "topic": "Kuvvet ve Hareket",
                "goal": "Sürat, yol ve zaman arasındaki ilişkiyi hesaplayarak yorumlar.",
                "grades": [6, 7],
            },
            {
                "topic": "Maddenin Hâl Değişimleri",
                "goal": "Erime, donma, buharlaşma ve yoğuşma süreçlerini enerji alışverişiyle açıklar.",
                "grades": [5, 6],
            },
            {
                "topic": "Hücre ve Bölünmeler",
                "goal": "Hücrenin temel kısımlarını ve mitoz ile mayoz arasındaki farkları açıklar.",
                "grades": [7, 8],
            },
            {
                "topic": "Canlılar ve Çevre",
                "goal": "Canlıların temel ihtiyaçlarını tanır.",
                "grades": [1, 2, 3, 4],
            },
            {
                "topic": "Enerjinin Korunumu",
                "goal": "Enerji dönüşümlerini günlük hayattan örneklerle açıklar.",
                "grades": [9, 10, 11, 12],
            },
        ],
    },
    {
        "subject": "Sosyal Bilgiler",
        "topics": [
            {
                "topic": "Üretim, Dağıtım ve Tüketim",
                "goal": "Kaynakların verimli kullanımının ekonomiye ve topluma etkisini değerlendirir.",
                "grades": [5, 6],
            },
            {
                "topic": "Harita ve Yön Bulma",
                "goal": "Paralel, meridyen ve ölçek kavramlarını kullanarak konum yorumlar.",
                "grades": [6, 7],
            },
            {
                "topic": "İletişim ve İnsan İlişkileri",
                "goal": "Etkili iletişimde empati ve ben dilinin rolünü ayırt eder.",
                "grades": [6, 7, 8],
            },
            {
                "topic": "Mahallemizi Tanıyalım",
                "goal": "Yakın çevresindeki kurumların görevlerini açıklar.",
                "grades": [1, 2, 3, 4],
            },
            {
                "topic": "Nüfus ve Göç",
                "goal": "Göçün nedenlerini ve sonuçlarını örneklerle açıklar.",
                "grades": [9, 10, 11, 12],
            },
        ],
    },
    {
        "subject": "İngilizce",
        "topics": [
            {
                "topic": "Daily Routines (Present Simple)",
                "goal": "Günlük rutinleri ve sıklık zarflarını doğru cümle yapısıyla kullanır.",
                "grades": [5, 6],
            },
            {
                "topic": "Making Comparisons",
                "goal": "İki nesne veya durumu karşılaştırma sıfatlarıyla kıyaslar.",
                "grades": [6, 7],
            },
            {
                "topic": "Simple Past Tense",
                "goal": "Geçmişte tamamlanmış olayları doğru fiil biçimleriyle ifade eder.",
                "grades": [7, 8],
            },
            {
                "topic": "Colours and Numbers",
                "goal": "Renkleri ve sayıları İngilizce ifade eder.",
                "grades": [1, 2, 3, 4],
            },
            {
                "topic": "Conditionals",
                "goal": "Koşul cümlelerinde uygun zaman yapısını seçer.",
                "grades": [9, 10, 11, 12],
            },
        ],
    },
]


class Publish(Input):
    generation_id: UUID | None = None
    project_id: UUID | None = None
    project_rev: int | None = Field(default=None, ge=0, strict=True)
    name: str = Field(min_length=1, max_length=64)
    lesson: tutor.Lesson
    approved: bool = Field(strict=True)
    reviewed: list[Literal["initial", "plain", "probe", "transfer"]] = Field(default_factory=list)


class Reply(Input):
    step: Literal["initial", "plain", "probe", "transfer"]
    choice: int = Field(strict=True, ge=0, le=2)
    confidence: Literal["sure", "unsure", "guess"]
    listened: bool = False


class PublishedRoom(Input):
    code: str
    key: str


class WrongChoice(Input):
    id: str
    ad: str
    count: int


class ErrorHistoryStep(Input):
    errors: int
    tags: dict[str, int]
    options: dict[str, int]


class ErrorHistoryEvent(Input):
    step: str
    selected_option: str
    confidence: str
    tag: str | None = None
    tag_label: str | None = None
    route: str | None = None
    listened: bool
    created_at: str


class ErrorHistory(Input):
    total_errors: int
    by_step: dict[str, ErrorHistoryStep]
    recent_errors: list[ErrorHistoryEvent]


class ClassroomReport(Input):
    name: str
    skill: str
    started: int
    completed: int
    in_progress: int | None = None
    active_steps: dict[str, int] | None = None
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
    error_history: ErrorHistory | None = None
    assignments: dict[str, dict[str, int]] | None = None


class AiAssistRequest(Input):
    action: Literal[
        "explain_simpler",
        "extra_hint",
        "similar_question",
        "class_summary",
        "next_lesson_plan",
        "remedial_question",
        "reteach",
        "reinforcement_test",
        "personal_homework",
    ]
    room_code: str | None = Field(default=None, max_length=16)


def digest(key):
    return sha256(key.encode()).hexdigest()


def owner(conn, code, key):
    row = conn.execute(select(rooms).where(rooms.c.code == code)).first()
    if not row or not key or not secrets.compare_digest(row.owner, digest(key)):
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


def _prioritized_hint(state):
    tags = state.get("tags", {})
    candidates = ["probe", "plain", "initial"]
    if state.get("confidence", {}).get("initial") == "sure":
        candidates = ["probe", "initial", "plain"]
    for name in candidates:
        hint = state.get("hints", {}).get(tags.get(name))
        if hint:
            return hint
    return None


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
        hints={tag: item.hint for tag, item in (lesson.misconceptions or {}).items() if item.hint},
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
        hint = _prioritized_hint(state)
        if hint:
            feedback["hint"] = hint
    return feedback


def _generate_from_draft(body: Draft) -> tutor.Lesson:
    # Match the teacher queue: supplied notes take priority over a synthetic source.
    if body.is_topic_only() and len(body.source.strip()) < 3:
        return tutor.generate(
            body.source,
            body.goal,
            source_mode=body.source_mode or "topic",
            subject=body.subject,
            topic=body.topic,
            grade_level=body.grade_level,
        )
    options = {"grade_level": body.grade_level} if body.grade_level is not None else {}
    return tutor.generate(body.source, body.goal, **options)


def _label_tag(misconceptions, tag):
    ad = (misconceptions or {}).get(tag, {}).get("ad", tag)
    return ad.rsplit(" — ", 1)[-1] if ad.endswith("(öneri)") else ad


def _build_report(room, states, event_rows, *, include_insights=False):
    done = [s for s in states if s["step"] == "done"]
    active = [s for s in states if s["step"] != "done"]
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
    # Legacy reports keep their original shape unless this activity uses the new fields
    # or the caller explicitly requests insights.
    if (
        include_insights
        or counts
        or listened
        or misconceptions
        or room.lesson.get("plain")
        or any(room.lesson[step].get("wrong_tags") for step in ("initial", "probe", "transfer"))
    ):
        stats["in_progress"] = len(active)
        stats["active_steps"] = dict(Counter(s["step"] for s in active))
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
        by_step = {
            step: [
                {"id": tag, "ad": _label_tag(misconceptions, tag), "count": count}
                for tag, count in sorted(counter.items(), key=lambda pair: (-pair[1], pair[0]))
            ]
            for step, counter in counts.items()
        }
        stats["wrong_choices"] = by_step.get("initial", [])
        stats["wrong_choices_by_step"] = by_step
        stats["listened"] = listened
        stats.update(insights(done))
        stats["error_history"] = error_history(event_rows, misconceptions)
    return stats


def _check_project_sources(conn, body: Publish):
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
    error = source_error(body.lesson, blocks)
    if error:
        raise HTTPException(422, error)


def routes(engine):
    api = APIRouter(prefix="/learn", tags=["Öğrenme atölyesi"])
    teacher_tasks.add_routes(api, engine)

    @api.get("/topics")
    def topics():
        return {"subjects": TOPICS_CATALOG}

    @api.post("/draft", response_model_exclude_none=True)
    def draft(body: Draft) -> tutor.Lesson:
        lesson = model_lane.run(None, lambda: _generate_from_draft(body))
        tutor.check_lesson(lesson)
        return lesson

    @api.post("/publish", status_code=201, response_model=PublishedRoom)
    def publish(
        body: Publish,
        request: Request,
        x_generation_key: str | None = Header(default=None, max_length=128),
    ):
        if not body.approved:
            raise HTTPException(409, "Önce tüm soruları ve cevapları inceleyin.")
        if body.lesson.generation_method == "example":
            raise HTTPException(422, "Hazır örnek ders yayımlanamaz. Kaynak metninizden yeni bir ders oluşturun.")
        labels = dict(initial="İlk soru", plain="Sade soru", probe="Takip sorusu", transfer="Yeni uygulama")
        reasons = {}
        for step in tutor.check_lesson(
            body.lesson,
            review_reasons=reasons,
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
                workshop_jobs.check_refs(body.lesson, job.request["source"])
                if any(
                    q and not q.source_refs
                    for q in (
                        body.lesson.initial,
                        body.lesson.plain,
                        body.lesson.probe,
                        body.lesson.transfer,
                    )
                ):
                    raise HTTPException(422, "Yayımlamadan önce eksik kaynak bağlantılarını tamamlayın.")
            elif body.project_id is not None or body.project_rev is not None:
                _check_project_sources(conn, body)
            elif workshop_jobs.references(body.lesson):
                raise HTTPException(422, "Kaynak bağlantıları için generation_id veya project_id gerekli.")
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

    @api.post("/solo")
    def solo(body: Draft):
        lesson = model_lane.run(None, lambda: _generate_from_draft(body))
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

    @api.post("/answer")
    def answer(body: Reply, x_attempt: str = Header(max_length=100)):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            expire_solo(conn)
            attempt_hash = digest(x_attempt)
            where = attempts.c.id == attempt_hash
            row = conn.execute(select(attempts).where(where)).first()
            if not row:
                conn.commit()  # Commit expiry even though this response is a 404.
                raise HTTPException(404, "Oturum bulunamadı.")
            state = row.state
            question_meta = (state.get("questions") or {}).get(body.step)
            feedback = advance(state, body)
            if row.room and question_meta is not None:
                question_tags = question_meta.get("tags")
                event_tag = (
                    question_tags[body.choice]
                    if (not feedback["correct"] and question_tags is not None)
                    else None
                )
                conn.execute(
                    insert(attempt_events).values(
                        room=row.room,
                        attempt=attempt_hash,
                        step=body.step,
                        choice=body.choice,
                        selected_option=question_meta["public"]["options"][body.choice],
                        correct=1 if feedback["correct"] else 0,
                        confidence=body.confidence,
                        tag=event_tag,
                        route=feedback.get("route") or state.get("route"),
                        listened=1 if body.listened else 0,
                        created_at=now(),
                    )
                )
            if state["step"] == "done":
                # Keep only aggregate inputs for a classroom, no question text or answers.
                if row.room:
                    teacher_tasks.start_pending(conn, attempt_hash, state)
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

    @api.get("/rooms/{code}", response_model=ClassroomReport)
    def report(code: str, include_insights: bool = False, x_owner: str = Header(max_length=100)):
        code = code.strip().upper()
        with engine.connect() as conn:
            # Keep the authorization and counts in the same SQLite read snapshot.
            conn.exec_driver_sql("BEGIN")
            room = owner(conn, code, x_owner)
            states = conn.scalars(
                select(attempts.c.state).where(attempts.c.room == code)
            ).all()
            event_rows = conn.execute(
                select(attempt_events)
                .where(attempt_events.c.room == code)
                .order_by(attempt_events.c.id)
            ).all()
            stats = _build_report(room, states, event_rows, include_insights=include_insights)
            if assigned := teacher_tasks.totals(conn, code):
                stats["assignments"] = assigned
        validated = ClassroomReport.model_validate(stats).model_dump()
        # Omit unset top-level optional fields while preserving nested rate=None.
        return JSONResponse({k: v for k, v in validated.items() if v is not None})

    @api.get("/rooms/{code}/history")
    def history(code: str, x_owner: str = Header(max_length=100)):
        code = code.strip().upper()
        with engine.connect() as conn:
            conn.exec_driver_sql("BEGIN")
            room = owner(conn, code, x_owner)
            event_rows = conn.execute(
                select(attempt_events)
                .where(attempt_events.c.room == code)
                .order_by(attempt_events.c.id)
            ).all()
        misconceptions = room.lesson.get("misconceptions") or {}
        by_step_totals = Counter()
        by_step_errors = Counter()
        by_step_tags = defaultdict(Counter)
        by_step_options = defaultdict(Counter)
        for row in event_rows:
            by_step_totals[row.step] += 1
            if not row.correct:
                by_step_errors[row.step] += 1
                by_step_options[row.step][row.selected_option] += 1
                if row.tag is not None:
                    by_step_tags[row.step][row.tag] += 1
        summary = error_history(event_rows, misconceptions, recent_limit=50)
        return {
            "name": room.name,
            "skill": room.lesson["skill"],
            "total_events": len(event_rows),
            "error_count": summary["total_errors"],
            "by_step": {
                step: {
                    "total": total,
                    "errors": by_step_errors[step],
                    "by_tag": dict(by_step_tags[step]),
                    "by_option": dict(by_step_options[step]),
                }
                for step, total in by_step_totals.items()
            },
            "recent_errors": summary["recent_errors"],
            "events": [
                {
                    "id": row.id,
                    "step": row.step,
                    "choice": row.choice,
                    "selected_option": row.selected_option,
                    "correct": bool(row.correct),
                    "confidence": row.confidence,
                    "tag": row.tag,
                    "tag_label": _label_tag(misconceptions, row.tag) if row.tag else None,
                    "route": row.route,
                    "listened": bool(row.listened),
                    "created_at": row.created_at,
                }
                for row in event_rows[-200:]
            ],
        }

    @api.post("/ai-assist")
    async def ai_assist(
        body: AiAssistRequest,
        x_attempt: str | None = Header(default=None, max_length=100),
        x_owner: str | None = Header(default=None, max_length=100),
    ):
        if body.action in tutor.ASSIST_STUDENT_ACTIONS:
            if not x_attempt:
                raise HTTPException(403, "Öğrenci oturum anahtarı gerekli.")
            with engine.connect() as conn:
                conn.exec_driver_sql("BEGIN")
                row = conn.execute(
                    select(attempts).where(attempts.c.id == digest(x_attempt))
                ).first()
                if not row:
                    raise HTTPException(404, "Oturum bulunamadı.")
                state = row.state
                classroom = conn.execute(select(rooms).where(rooms.c.code == row.room)).first() if row.room else None
            step = state["step"]
            if step == "done":
                raise HTTPException(409, "Tamamlanan oturum için destek istenemez.")
            question = state["questions"][step]
            current_correct = question["public"]["options"][question["correct"]]
            transfer_q = state["questions"].get("transfer")
            transfer_correct = (
                transfer_q["public"]["options"][transfer_q["correct"]]
                if transfer_q
                else ""
            )
            hint = _prioritized_hint(state)
            context = {
                "beceri": state["skill"],
                "adim": step,
                "soru": question["public"]["prompt"],
                "secenekler": sorted(question["public"]["options"]),
            }
            if hint:
                context["odak_ipucu"] = hint
            def produce():
                return tutor.assist(
                    body.action, context=context,
                    forbidden_answers=tuple(ans for ans in (current_correct, transfer_correct) if ans),
                )

            if not classroom:
                return await model_lane.arun(None, produce)
            if body.action == "extra_hint" and hint and not any(
                tutor._text_leaks(hint, key) for key in (current_correct, transfer_correct) if key
            ):
                result = {"action": body.action, "text": hint}
            else:
                result = await teacher_tasks.cached(engine, classroom, body.action, context, produce)
            teacher_tasks.record_support(engine, row.id, classroom.code)
            return result

        if not body.room_code:
            raise HTTPException(422, "Öğretmen desteği için room_code gerekli.")
        code = body.room_code.strip().upper()
        with engine.connect() as conn:
            conn.exec_driver_sql("BEGIN")
            room = owner(conn, code, x_owner)
            states = conn.scalars(
                select(attempts.c.state).where(attempts.c.room == code)
            ).all()
            event_rows = conn.execute(
                select(attempt_events)
                .where(attempt_events.c.room == code)
                .order_by(attempt_events.c.id)
            ).all()
        stats = _build_report(room, states, event_rows, include_insights=True)
        counts = Counter()
        for step_items in (stats.get("wrong_choices_by_step") or {}).values():
            for item in step_items:
                counts[item["id"], item["ad"]] += item["count"]
        top_errors = [
            {"id": tag, "ad": label, "count": count}
            for (tag, label), count in counts.most_common(6)
        ]
        context = {
            "beceri": stats["skill"],
            "baslayan": stats["started"],
            "tamamlanan": stats["completed"],
            "devam_eden": stats.get("in_progress", 0),
            "aktif_adimlar": stats.get("active_steps", {}),
            "yollar": stats["routes"],
            "sonuclar": stats.get("outcomes", {}),
            "toparlanma": stats.get("recovery", {}),
            "oncelikli_yanilgilar": top_errors[:6],
            "toplam_hata_kaydi": (stats.get("error_history") or {}).get("total_errors", 0),
        }
        if body.action in teacher_tasks.ACTIONS:
            brief = {k: context[k] for k in ("beceri", "oncelikli_yanilgilar")}
            return await teacher_tasks.prepare(engine, room, body.action, states, brief)
        forbidden = (
            (room.lesson["transfer"]["correct"],)
            if body.action == "remedial_question"
            else ()
        )
        return await teacher_tasks.cached(
            engine, room, body.action, context,
            lambda: tutor.assist(body.action, context=context, forbidden_answers=forbidden),
        )

    @api.delete("/rooms/{code}")
    def close(code: str, x_owner: str = Header(max_length=100)):
        code = code.strip().upper()
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            owner(conn, code, x_owner)
            teacher_tasks.clear(conn, code)
            conn.execute(delete(attempt_events).where(attempt_events.c.room == code))
            conn.execute(delete(attempts).where(attempts.c.room == code))
            conn.execute(delete(rooms).where(rooms.c.code == code))
        return {"deleted": True}

    return api

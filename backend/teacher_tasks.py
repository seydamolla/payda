"""Room-scoped generation pool, teacher approval and private practice."""

from collections import Counter
from hashlib import sha256
import json
import secrets

from fastapi import Header, HTTPException
from pydantic import Field
from sqlalchemy import JSON, Column, Integer, String, Table, delete, insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from . import model_lane, teacher_content
from .database import Base
from .schemas import Input


LEVELS = ("kolay", "orta", "zor")
ACTIONS = ("reteach", "reinforcement_test", "personal_homework")
CACHE_VERSION = "v2-"
pool = Table(
    "lesson_pool", Base.metadata,
    Column("room", String, primary_key=True),
    Column("key", String, primary_key=True),
    Column("content", JSON, nullable=False),
    Column("assigned", Integer),
)
deliveries = Table(
    "practice_delivery", Base.metadata,
    Column("room", String, index=True, nullable=False),
    Column("attempt", String, primary_key=True),
    Column("draft", String, primary_key=True),
    Column("progress", JSON, nullable=False),
)
assisted = Table(
    "practice_assisted", Base.metadata,
    Column("room", String, index=True, nullable=False),
    Column("attempt", String, primary_key=True),
)


class Assign(Input):
    room_code: str = Field(min_length=1, max_length=16)
    draft_id: str = Field(min_length=1, max_length=64)


class Answer(Input):
    id: str = Field(min_length=1, max_length=64)
    choice: int = Field(strict=True, ge=0, le=2)


def clear(conn, code):
    for table in (deliveries, assisted, pool):
        conn.execute(delete(table).where(table.c.room == code))


def record_support(engine, attempt, code):
    from .learning import attempts
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        if conn.scalar(select(attempts.c.room).where(attempts.c.id == attempt)) != code:
            raise HTTPException(404, "Oturum kapatıldı.")
        conn.execute(sqlite_insert(assisted).values(room=code, attempt=attempt).on_conflict_do_nothing())


def _key(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _entry(code, key):
    return (pool.c.room == code) & (pool.c.key == key)


async def cached(engine, room, action, inputs, produce):
    """Coalesce before inference. Never hold an SQLite transaction during inference."""
    key = CACHE_VERSION + _key([CACHE_VERSION, action, inputs])[:64 - len(CACHE_VERSION)]
    code = room.code
    where = _entry(code, key)

    def compute():
        from .learning import rooms
        with engine.connect() as conn:
            value = conn.scalar(select(pool.c.content).where(where))
        if value is not None:
            return value
        value = produce()
        if "questions" in value:
            value["draft_id"] = key
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            if conn.scalar(select(rooms.c.owner).where(rooms.c.code == code)) != room.owner:
                raise HTTPException(409, "Sınıf kapatıldı.")
            conn.execute(sqlite_insert(pool).values(
                room=code, key=key, content=value
            ).on_conflict_do_nothing())
            return conn.scalar(select(pool.c.content).where(where))

    with engine.connect() as conn:
        existing = conn.scalar(select(pool.c.content).where(where))
    if existing is not None:
        return existing
    return await model_lane.arun((engine, code, room.owner, key), compute)


def _focus(state, lesson):
    # Use the most recent error, never a diagnosis based on a single answer.
    for step in reversed(tuple(state["scores"])):
        if not state["scores"][step]:
            tag = state["tags"].get(step)
            label = (lesson.get("misconceptions") or {}).get(tag, {}).get("ad")
            return label or lesson[step]["prompt"]
    return None


def _level(state, used_support):
    scores = state["scores"]
    if not scores:
        return "orta"
    if list(scores.values()).count(False) >= 2:
        return "kolay"
    recent = list(scores)[-2:]
    if (len(recent) == 2 and not used_support and state.get("route") == "direct"
            and all(scores[s] and state["confidence"].get(s) == "sure" for s in recent)):
        return "zor"
    return "orta"


async def prepare(engine, room, action, states, context):
    lesson = room.lesson
    steps = [lesson[k] for k in ("initial", "plain", "probe", "transfer") if lesson.get(k)]
    excerpts = [ref["excerpt"] for q in steps for ref in q.get("source_refs") or []]
    prompts = [q["prompt"] for q in steps]
    context["kaynak"] = list(dict.fromkeys(excerpts or prompts))
    if action == "reteach":
        return await cached(engine, room, action, context, lambda: {
            "action": action, "text": teacher_content.reteach(context)
        })
    if not states:
        raise HTTPException(409, "Önce öğrencilerin etkinliğe katılmasını bekleyin.")
    if action == "personal_homework":
        groups = Counter(filter(None, (_focus(s, lesson) for s in states)))
        if not groups:
            raise HTTPException(409, "Kişisel ödev için henüz yanlış yanıt yok.")
        plan = [(focus, "kolay") for focus, _ in groups.most_common()]
    else:
        errors = context["oncelikli_yanilgilar"]
        focus = errors[0]["ad"] if errors else context["beceri"]
        plan = [(focus, level) for level in LEVELS]

    with engine.connect() as conn:
        sent = conn.scalars(select(pool.c.content).where(
            pool.c.room == room.code, pool.c.assigned.is_not(None)
        )).all()
    prior = [q["prompt"] for item in sent for q in item["questions"]]

    def produce():
        questions = []
        for focus, level in plan:
            question = teacher_content.question(
                context, focus=focus, level=level,
                avoid=prompts + prior[-6:] + [q["prompt"] for q in questions],
            )
            questions.append({**question, "focus": focus, "level": level})
        return {"action": action, "questions": questions}

    return await cached(engine, room, action, [plan, len(sent)], produce)


def _new_item():
    return {"id": secrets.token_urlsafe(18), "order": secrets.SystemRandom().sample(range(3), 3)}


def _next(questions, progress, level):
    remaining = [i for i in range(len(questions)) if str(i) not in progress]
    if remaining:
        index = min(remaining, key=lambda i: abs(LEVELS.index(questions[i]["level"]) - LEVELS.index(level)))
        progress[str(index)] = _new_item()


def _tasks():
    return select(deliveries, pool.c.content).join(pool, _entry(deliveries.c.room, deliveries.c.draft))


def start_pending(conn, attempt, state):
    """Resolve level at lesson completion if teacher sent the test mid-lesson."""
    rows = conn.execute(_tasks().where(deliveries.c.attempt == attempt)).all()
    if not rows:
        return
    used = conn.scalar(select(assisted.c.attempt).where(assisted.c.attempt == attempt))
    for row in rows:
        if row.progress or row.content["action"] != "reinforcement_test":
            continue
        _next(row.content["questions"], row.progress, _level(state, bool(used)))
        conn.execute(update(deliveries).where(
            deliveries.c.attempt == attempt, deliveries.c.draft == row.draft
        ).values(progress=row.progress))


def totals(conn, code):
    summary = {}
    for row in conn.execute(_tasks().where(deliveries.c.room == code)):
        action = row.content["action"]
        stats = summary.setdefault(action, dict(assigned=0, completed=0, answered=0, correct=0))
        answers = [v["correct"] for v in row.progress.values() if "correct" in v]
        expected = 1 if action == "personal_homework" else len(row.content["questions"])
        stats["assigned"] += 1
        stats["completed"] += int(len(answers) == expected)
        stats["answered"] += len(answers)
        stats["correct"] += sum(answers)
    return summary


def add_routes(api, engine):
    from .learning import attempts, digest, owner

    @api.post("/assign")
    def assign(body: Assign, x_owner: str = Header(max_length=100)):
        code = body.room_code.upper()
        where = _entry(code, body.draft_id)
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            room = owner(conn, code, x_owner)
            row = conn.execute(select(pool).where(where)).first()
            if not row or "questions" not in row.content:
                raise HTTPException(404, "Bu sınıfta böyle bir taslak yok.")
            if row.assigned is not None:
                return {"assigned": row.assigned}
            if not row.key.startswith(CACHE_VERSION):
                raise HTTPException(409, "Bu taslak eski doğrulama sürümüne ait. Yeniden oluşturun.")
            questions = row.content["questions"]
            used = set(conn.scalars(select(assisted.c.attempt).where(assisted.c.room == code)))
            targets = []
            for attempt in conn.execute(select(attempts).where(attempts.c.room == code)):
                state = attempt.state
                progress = {}
                if row.content["action"] == "personal_homework":
                    focus = _focus(state, room.lesson)
                    if not focus:
                        continue
                    index = next((i for i, q in enumerate(questions) if q["focus"] == focus), None)
                    if index is None:
                        raise HTTPException(409, "Yeni hata türü var. Ödevi yeniden oluşturun.")
                    progress[str(index)] = _new_item()
                elif state["step"] == "done":
                    _next(questions, progress, _level(state, attempt.id in used))
                targets.append(dict(room=code, attempt=attempt.id, draft=body.draft_id, progress=progress))
            if not targets:
                raise HTTPException(409, "Ödev için uygun öğrenci oturumu bulunamadı.")
            conn.execute(insert(deliveries), targets)
            conn.execute(update(pool).where(where).values(assigned=len(targets)))
            return {"assigned": len(targets)}

    def private_rows(conn, token):
        ident = digest(token)
        student = conn.execute(select(attempts).where(attempts.c.id == ident)).first()
        if not student or not student.room:
            raise HTTPException(404, "Sınıf oturumu bulunamadı.")
        if student.state["step"] != "done":
            raise HTTPException(409, "Önce etkinliği tamamlayın.")
        return conn.execute(_tasks().where(deliveries.c.attempt == ident)).all()

    @api.get("/assignments")
    def assignments(x_attempt: str = Header(max_length=100)):
        items = []
        with engine.connect() as conn:
            conn.exec_driver_sql("BEGIN")
            for row in private_rows(conn, x_attempt):
                personal = row.content["action"] == "personal_homework"
                for index, result in row.progress.items():
                    q = row.content["questions"][int(index)]
                    options = [q["options"][i] for i in result.get("order", range(3))]
                    public = {k: v for k, v in result.items() if k in ("id", "correct")}
                    items.append(dict(**public, answered="correct" in result,
                                      title="Kişisel ödev" if personal else "Pekiştirme testi",
                                      prompt=q["prompt"], options=options, hint=q["hint"], level=q["level"]))
        return {"items": items}

    @api.post("/assignments/answer")
    def answer_task(body: Answer, x_attempt: str = Header(max_length=100)):
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            for row in private_rows(conn, x_attempt):
                for index, result in row.progress.items():
                    if result["id"] != body.id:
                        continue
                    if "correct" in result:
                        raise HTTPException(409, "Bu soru zaten yanıtlandı.")
                    questions = row.content["questions"]
                    question = questions[int(index)]
                    choice = result.get("order", range(3))[body.choice]
                    result["correct"] = correct = choice == question["correct_index"]
                    if row.content["action"] == "reinforcement_test":
                        current = LEVELS.index(question["level"])
                        next_level = LEVELS[max(0, min(2, current + (1 if correct else -1)))]
                        _next(questions, row.progress, next_level)
                    conn.execute(update(deliveries).where(
                        deliveries.c.attempt == row.attempt, deliveries.c.draft == row.draft
                    ).values(progress=row.progress))
                    return {"correct": correct}
            raise HTTPException(404, "Bu oturumda soru bulunamadı.")

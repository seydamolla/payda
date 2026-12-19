from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, Integer, String, delete, insert, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from fastapi import HTTPException

from .schemas import Block, Source


class Base(DeclarativeBase):
    pass


class Projects(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    rev: Mapped[int] = mapped_column(Integer)
    metadata_fields: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(String)
    updated_at: Mapped[str] = mapped_column(String)
    sources: Mapped[list] = mapped_column(JSON)


class Exports(Base):
    __tablename__ = "exports"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(String, index=True)
    rev: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String)
    variant: Mapped[str | None] = mapped_column(String)


class Jobs(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(String, index=True)
    status: Mapped[str] = mapped_column(String, index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    key: Mapped[str | None] = mapped_column(String)
    attempts: Mapped[int] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(String)
    result_rev: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[str] = mapped_column(String)
    updated_at: Mapped[str] = mapped_column(String)


def now():
    return datetime.now(UTC).isoformat()


def present(row, active=False):
    selected = [b for s in row.sources for b in s["blocks"] if b["included"]]
    ready = bool(selected) and all(b["teacher_confirmed"] for b in selected)
    status = "SOURCES_READY" if ready else "DRAFT"
    if row.metadata_fields.get("current_revision"):
        status = "APPROVED" if row.metadata_fields.get("approved_rev") == row.rev else "IN_REVIEW"
    if active:
        status = "GENERATING"
    return dict(**row.metadata_fields, id=row.id, rev=row.rev, sources=row.sources,
                created_at=row.created_at, updated_at=row.updated_at,
                status=status)


def get(conn, pid):
    row = conn.execute(select(Projects).where(Projects.id == str(pid))).first()
    if row is None:
        raise HTTPException(404, "Proje bulunamadı.")
    return present(row, str(pid) in active_projects(conn))


def create(conn, data):
    stamp, pid = now(), str(uuid4())
    conn.execute(insert(Projects).values(
        id=pid, rev=0, metadata_fields=data.model_dump(exclude={"base_rev"}),
        created_at=stamp, updated_at=stamp, sources=[]))
    return get(conn, pid)


def active_projects(conn):
    return set(conn.scalars(select(Jobs.project_id).where(Jobs.status.in_(["QUEUED","RUNNING"]))))


def recent(conn, limit, offset):
    active = active_projects(conn)
    query = select(Projects).order_by(Projects.updated_at.desc(), Projects.id)
    return [present(r, r.id in active) for r in conn.execute(query.limit(limit).offset(offset))]


def remove(conn, pid):
    conn.execute(delete(Exports).where(Exports.project_id == str(pid)))
    conn.execute(delete(Jobs).where(Jobs.project_id == str(pid)))
    if not conn.execute(delete(Projects).where(Projects.id == str(pid))).rowcount:
        raise HTTPException(404, "Proje bulunamadı.")


def write_source(conn, pid: UUID, data, sid: UUID | None = None):
    # Updating the revision first serializes concurrent writers. Any error rolls back.
    changed = conn.execute(update(Projects).where(
        Projects.id == str(pid), Projects.rev == data.base_rev
    ).values(rev=Projects.rev + 1, updated_at=now()))
    project = get(conn, pid)
    if changed.rowcount != 1:
        raise HTTPException(409, {"current_rev": project["rev"],
                                  "message": "Proje değişti. Son sürümü yeniden açın."})
    sources = project["sources"]
    if sid is None:
        sid = uuid4()
        parts = [p.strip() for p in data.text.splitlines() if p.strip()]
        if not parts or len(parts) > 500:
            raise HTTPException(422, "1–500 dolu satır gönderin.")
        blocks = [Block(id=uuid4(), source_id=sid, order=i, text=part,
                        included=True, teacher_confirmed=False)
                  for i, part in enumerate(parts)]
        source = Source(id=sid, project_id=pid, kind="text", blocks=blocks, created_at=now())
        sources.append(source.model_dump(mode="json"))
    else:
        saved = next((s for s in sources if s["id"] == str(sid)), None)
        if saved is None:
            raise HTTPException(404, "Bu projede kaynak bulunamadı.")
        if {b["id"] for b in saved["blocks"]} != {str(b.id) for b in data.blocks}:
            raise HTTPException(422, "Kaynağın tüm bloklarını kendi kimlikleriyle gönderin.")
        saved["blocks"] = [dict(b.model_dump(mode="json"), source_id=str(sid))
                           for b in sorted(data.blocks, key=lambda b: b.order)]
        source = Source.model_validate(saved)
    conn.execute(update(Jobs).where(Jobs.project_id == str(pid),
                 Jobs.status.in_(["QUEUED", "RUNNING"])).values(status="CANCELLED", updated_at=now()))
    fields = conn.scalar(select(Projects.metadata_fields).where(Projects.id == str(pid)))
    fields.pop("current_revision", None)
    fields.pop("approved_rev", None)
    fields.pop("approved_at", None)
    conn.execute(update(Projects).where(Projects.id == str(pid)).values(
        sources=sources, metadata_fields=fields))
    return source

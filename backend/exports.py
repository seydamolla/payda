from typing import Literal
from uuid import UUID, uuid4
from datetime import datetime
from fastapi import HTTPException, Response, Request, APIRouter
from pydantic import Field, model_validator
from sqlalchemy import select, insert
from . import database as db, printing, planning, review
from .schemas import Input, Mutation

Kind = Literal["student_pdf", "teacher_key", "board"]
Variant = Literal["standard", "supported"]


class Preview(Mutation):
    kind: Kind
    variant_kind: Variant | None = None

    @model_validator(mode="after")
    def valid(self):
        if (self.kind == "student_pdf") != (self.variant_kind is not None):
            raise ValueError("Sadece öğrenci çıktısında sürüm seçin.")
        return self


class Export(Preview):
    copy_count: int = Field(default=1, ge=1, le=100, strict=True)
    preview_confirmed: bool = Field(strict=True)


class Artifact(Input):
    id: UUID
    project_id: UUID
    rev: int
    kind: Kind
    variant_kind: Variant | None = None
    copy_count: int
    page_count: int
    download_url: str
    filename: str
    created_at: datetime


def approved(conn, pid, rev):
    p = db.get(conn, pid)
    if (
        p["status"] != "APPROVED"
        or p["rev"] != rev
        or p["current_revision"]["rev"] != rev
    ):
        raise HTTPException(
            409,
            dict(
                message="Yalnızca güncel onaylı sürümü yazdırabilirsiniz.",
                current_rev=p["rev"],
            ),
        )
    current = p["current_revision"]
    planning.ensure(current)
    review.inspect(p, current)
    if any(f["status"] == "OPEN" for f in current["findings"]):
        raise HTTPException(
            409, "Yeni kontroller açık bulgu gösteriyor. Denetimi yeniden çalıştırın."
        )
    return p


def pdf(data, filename, disposition):
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def routes(engine):
    router = APIRouter()
    binary = {
        200: {
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    }

    @router.post(
        "/projects/{pid}/exports/preview", response_class=Response, responses=binary
    )
    def preview(pid: UUID, body: Preview):
        with engine.connect() as conn:
            p = approved(conn, pid, body.base_rev)
        data, _ = printing.render(p, body.kind, body.variant_kind)
        with engine.connect() as conn:
            approved(conn, pid, body.base_rev)
        return pdf(data, "payda-preview-" + body.kind + ".pdf", "inline")

    @router.post(
        "/projects/{pid}/exports", status_code=201, response_model_exclude_none=True
    )
    def create_export(pid: UUID, body: Export, request: Request) -> Artifact:
        if not body.preview_confirmed:
            raise HTTPException(422, "Önizlemeyi onaylayın.")
        with engine.connect() as conn:
            p = approved(conn, pid, body.base_rev)
        _, pages = printing.render(p, body.kind, body.variant_kind)
        eid = str(uuid4())
        stem = body.variant_kind or body.kind
        name = f"payda-{stem}-{str(pid)[:8]}-r{body.base_rev}.pdf"
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            approved(conn, pid, body.base_rev)
            conn.execute(
                insert(db.Exports).values(
                    id=eid,
                    project_id=str(pid),
                    rev=body.base_rev,
                    kind=body.kind,
                    variant=body.variant_kind,
                )
            )
        return Artifact(
            id=eid,
            project_id=pid,
            rev=body.base_rev,
            kind=body.kind,
            variant_kind=body.variant_kind,
            copy_count=body.copy_count,
            page_count=pages,
            filename=name,
            created_at=db.now(),
            download_url=str(request.url_for("download", eid=eid)),
        )

    @router.get("/exports/{eid}", response_class=Response, responses=binary)
    def download(eid: UUID):
        with engine.connect() as conn:
            row = conn.execute(
                select(db.Exports).where(db.Exports.id == str(eid))
            ).first()
            if not row:
                raise HTTPException(404, "Çıktı bulunamadı.")
            p = approved(conn, row.project_id, row.rev)
        data, _ = printing.render(p, row.kind, row.variant)
        with engine.connect() as conn:
            approved(conn, row.project_id, row.rev)
        return pdf(
            data,
            f"payda-{row.variant or row.kind}-{row.project_id[:8]}-r{row.rev}.pdf",
            "attachment",
        )

    return router

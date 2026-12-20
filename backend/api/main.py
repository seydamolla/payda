"""PAYDA V4 FastAPI HTTP server bridging mobile client and cloud AI services.

Start locally with:
    python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import uuid
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError

from backend.ai import ContentGenerator, find_forbidden_terms
from backend.documents.file_validator import DocumentError
from backend.ai.schemas import AnswerKeyEntry, GeneratedItem

from .exporter import generate_export_pdf
from .media import (
    ALLOWED_IMAGE_MIMES,
    ALLOWED_SOURCE_MIMES,
    MAX_SOURCE_BYTES,
    MediaValidationError,
    enhance_image_bytes,
    extract_pdf_blocks,
    extract_image_blocks,
    split_text_into_blocks,
)
from .schemas import (
    AddTextSourceRequest,
    BaseRevOnlyRequest,
    BlockModel,
    ChecksResponse,
    ContrastPreset,
    CreateExportRequest,
    CreateProjectRequest,
    ExportArtifactModel,
    GenerateAcceptedResponse,
    GenerateProjectRequest,
    JobModel,
    PatchRevisionRequest,
    ProjectModel,
    ReviewFindingRequest,
    RevisionModel,
    SourceModel,
    SyncDraftRequest,
    UpdateSourceBlocksRequest,
    default_support_preferences,
)
from .service import PaydaBackendService, run_deterministic_checks
from .store import NotFoundError, PaydaStore, RevisionConflictError, utc_now_iso

logger = logging.getLogger("payda.api")

DEFAULT_DATA_DIR = Path(os.getenv("PAYDA_DATA_DIR", "backend/.data"))


def create_app(
    *,
    data_dir: Path | None = None,
    generator_factory: Callable[[], ContentGenerator] | None = None,
    run_jobs_in_thread: bool = True,
) -> FastAPI:
    root_dir = Path(data_dir or DEFAULT_DATA_DIR)
    uploads_dir = root_dir / "uploads"
    exports_dir = root_dir / "exports"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    exports_dir.mkdir(parents=True, exist_ok=True)

    store = PaydaStore(root_dir / "payda_v4.sqlite3")
    service = PaydaBackendService(
        store=store,
        export_dir=exports_dir,
        generator_factory=generator_factory,
        run_jobs_in_thread=run_jobs_in_thread,
    )

    app = FastAPI(
        title="PAYDA V4 Local API",
        version="1.0.0",
        description="PAYDA V4 mobile API with Groq and Gemini.",
    )
    app.state.store = store
    app.state.service = service
    app.state.uploads_dir = uploads_dir
    app.state.exports_dir = exports_dir

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(RevisionConflictError)
    async def _handle_conflict(_request: Request, exc: RevisionConflictError) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc), "current_rev": exc.current_rev},
        )

    @app.exception_handler(NotFoundError)
    async def _handle_not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(MediaValidationError)
    async def _handle_media_error(_request: Request, exc: MediaValidationError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "payda-mobile",
            "free_backup_configured": bool(os.getenv("OPENROUTER_API_KEY", "").strip()),
            "groq_configured": bool(os.getenv("GROQ_API_KEY", "").strip()),
            "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        }

    router = APIRouter(prefix="/api/v1")

    @router.get("/capabilities")
    def capabilities():
        return {"service": "payda-mobile", "capabilities": ["projects", "sync-draft"]}

    def _reject_forbidden_terms(text: str, field_name: str) -> None:
        hits = find_forbidden_terms(text)
        if hits:
            raise HTTPException(
                status_code=422,
                detail=f"{field_name} alanında yasaklı/etiketleyici ifade kullanılamaz: {', '.join(hits)}",
            )

    def _editable_project(project_id: str, base_rev: int) -> ProjectModel:
        project = store.assert_rev_match(project_id, base_rev)
        if project.status == "GENERATING":
            raise HTTPException(status_code=409, detail="İçerik üretimi devam ediyor.")
        return project

    @router.post("/projects", response_model=ProjectModel, status_code=201)
    def create_project(payload: CreateProjectRequest) -> ProjectModel:
        _reject_forbidden_terms(payload.subject, "subject")
        if payload.learning_goal:
            _reject_forbidden_terms(payload.learning_goal, "learning_goal")
        now = utc_now_iso()
        project = ProjectModel(
            id=f"proj-{uuid.uuid4().hex[:8]}",
            rev=0,
            status="DRAFT",
            subject=payload.subject.strip(),
            grade_level=payload.grade_level,
            output_language=payload.output_language,
            estimated_minutes=payload.estimated_minutes,
            question_count=payload.question_count,
            learning_goal=payload.learning_goal.strip(),
            support_preferences=payload.support_preferences or default_support_preferences(),
            sources=[],
            created_at=now,
            updated_at=now,
        )
        return store.save_project(project, answer_keys={})

    @router.get("/projects", response_model=list[ProjectModel])
    def list_projects() -> list[ProjectModel]:
        return store.list_projects()

    @router.post("/projects/sync-draft", response_model=ProjectModel)
    def sync_draft(payload: SyncDraftRequest) -> ProjectModel:
        """Import editable draft data atomically, without granting approval or copying AI output."""
        draft = payload.project_snapshot
        local_only = draft.id.startswith("local-")
        project_id = f"proj-{uuid.uuid5(uuid.NAMESPACE_URL, draft.id).hex}" if local_only else draft.id
        operation = payload.operation_id or ("legacy-create" if local_only else None)
        fingerprint = hashlib.sha256(json.dumps(payload.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()
        if operation:
            replay = store.replay_draft(project_id, operation, fingerprint)
            if replay:
                return replay
        if local_only:
            if payload.base_rev != 0:
                raise HTTPException(status_code=422, detail="Yerel çalışma sürümü sıfır olmalıdır.")
            details = CreateProjectRequest.model_validate(draft.model_dump())
            project = ProjectModel(
                id=project_id, subject=details.subject, grade_level=details.grade_level,
                output_language=details.output_language, estimated_minutes=details.estimated_minutes,
                question_count=details.question_count, learning_goal=details.learning_goal,
                support_preferences=details.support_preferences or default_support_preferences(),
                created_at=utc_now_iso(), updated_at=utc_now_iso(),
            )
        else:
            project = _editable_project(draft.id, payload.base_rev)

        _reject_forbidden_terms(draft.subject, "subject")
        _reject_forbidden_terms(draft.learning_goal, "learning_goal")
        existing_sources = {source.id: source for source in project.sources}
        sources = []
        seen_source_ids: set[str] = set()
        seen_block_ids: set[str] = set()
        for source in draft.sources:
            if source.id in seen_source_ids:
                raise HTTPException(status_code=422, detail="Tekrarlanan kaynak kimliği.")
            seen_source_ids.add(source.id)
            existing = existing_sources.get(source.id)
            if existing is None and source.kind != "text":
                raise HTTPException(status_code=422, detail="Yerel dosya kaynakları yeniden yüklenmelidir.")
            blocks = []
            for block in source.blocks:
                if block.id in seen_block_ids or (block.included and not block.text.strip()):
                    raise HTTPException(status_code=422, detail="Geçersiz kaynak bloğu.")
                seen_block_ids.add(block.id)
                _reject_forbidden_terms(block.text, "block.text")
                blocks.append(block.model_copy(update={"source_id": source.id}))
            if existing is not None:
                sources.append(existing.model_copy(update={"blocks": blocks}))
            else:
                sources.append(SourceModel(
                    id=source.id, project_id=project.id, kind="text", mime_type="text/plain",
                    size_bytes=sum(len(block.text.encode("utf-8")) for block in blocks),
                    blocks=blocks, created_at=utc_now_iso(),
                ))
        if set(existing_sources) - seen_source_ids:
            raise HTTPException(status_code=422, detail="Taslak mevcut kaynakların tamamını içermelidir.")

        updated = project.model_copy(update={
            "rev": project.rev + 1,
            "status": "SOURCES_READY" if sources else "DRAFT",
            "sources": sources,
            "learning_goal": draft.learning_goal,
            "support_preferences": draft.support_preferences,
            "approved_rev": None,
            "approved_at": None,
            "updated_at": utc_now_iso(),
        })
        return store.save_draft(updated, None if local_only else project.rev, operation, fingerprint)

    @router.get("/projects/{project_id}", response_model=ProjectModel)
    def get_project(project_id: str) -> ProjectModel:
        if project_id.startswith("local-"):
            project_id = f"proj-{uuid.uuid5(uuid.NAMESPACE_URL, project_id).hex}"
        return store.get_project(project_id)

    @router.delete("/projects/{project_id}")
    def delete_project(project_id: str) -> dict[str, bool]:
        if store.get_project(project_id).status == "GENERATING":
            raise HTTPException(status_code=409, detail="İçerik üretimi devam ediyor.")
        deleted = store.delete_project(project_id)
        if not deleted:
            raise NotFoundError(f"Project not found: {project_id}")
        return {"deleted": True}

    @router.post("/projects/{project_id}/sources", response_model=SourceModel, status_code=201)
    async def add_source(project_id: str, request: Request) -> SourceModel:
        content_type = request.headers.get("content-type", "").lower()
        now = utc_now_iso()

        if "multipart/form-data" in content_type:
            form = await request.form()
            raw_base_rev = form.get("base_rev")
            if raw_base_rev is None:
                raise HTTPException(status_code=422, detail="base_rev alanı zorunludur.")
            try:
                base_rev = int(str(raw_base_rev))
            except ValueError as exc:
                raise HTTPException(status_code=422, detail="base_rev sayısal olmalıdır.") from exc

            project = _editable_project(project_id, base_rev)
            kind = str(form.get("kind") or "image")
            contrast_raw = str(form.get("contrast_preset") or "document")
            contrast_preset: ContrastPreset = (
                contrast_raw if contrast_raw in {"normal", "high", "document"} else "document"  # type: ignore[assignment]
            )
            upload = form.get("file")
            if upload is None or not hasattr(upload, "read"):
                raise HTTPException(status_code=422, detail="file alanı zorunludur.")

            upload_file: UploadFile = upload  # type: ignore[assignment]
            data = await upload_file.read(MAX_SOURCE_BYTES + 1)
            if len(data) > MAX_SOURCE_BYTES:
                raise MediaValidationError(
                    "Dosya boyutu 10 MB sınırını aşıyor.",
                    status_code=413,
                )

            mime_type = (upload_file.content_type or "").lower().strip()
            filename = upload_file.filename or f"kaynak-{uuid.uuid4().hex[:6]}"
            if mime_type not in ALLOWED_SOURCE_MIMES:
                if filename.lower().endswith(".pdf"):
                    mime_type = "application/pdf"
                elif filename.lower().endswith((".jpg", ".jpeg")):
                    mime_type = "image/jpeg"
                elif filename.lower().endswith(".png"):
                    mime_type = "image/png"
                elif filename.lower().endswith(".webp"):
                    mime_type = "image/webp"
                else:
                    raise MediaValidationError(
                        "Desteklenmeyen dosya türü. Yalnızca JPG, PNG, WebP veya PDF kabul edilir.",
                        status_code=422,
                    )

            source_id = f"src-{uuid.uuid4().hex[:8]}"
            if mime_type == "application/pdf" or kind == "pdf":
                page_count, blocks = await run_in_threadpool(extract_pdf_blocks, source_id, data)
                save_path = uploads_dir / f"{source_id}.pdf"
                save_path.write_bytes(data)
                source = SourceModel(
                    id=source_id,
                    project_id=project_id,
                    kind="pdf",
                    filename=filename,
                    mime_type="application/pdf",
                    size_bytes=len(data),
                    page_count=page_count,
                    blocks=blocks,
                    created_at=now,
                )
            else:
                if mime_type not in ALLOWED_IMAGE_MIMES:
                    raise MediaValidationError("Desteklenmeyen görsel formatı.", status_code=422)
                try:
                    processed_bytes, width, height = enhance_image_bytes(data, preset=contrast_preset, mime_type=mime_type)
                except MediaValidationError:
                    raise
                except Exception as exc:
                    raise MediaValidationError("Görsel dosyası okunamadı.", status_code=422) from exc
                save_path = uploads_dir / f"{source_id}.jpg"
                blocks = await run_in_threadpool(extract_image_blocks, source_id, processed_bytes)
                save_path.write_bytes(processed_bytes)
                source = SourceModel(
                    id=source_id,
                    project_id=project_id,
                    kind="image",
                    filename=filename,
                    mime_type="image/jpeg",
                    size_bytes=len(processed_bytes),
                    page_count=1,
                    contrast_preset=contrast_preset,
                    blocks=blocks or [
                        BlockModel(
                            id=f"blk-{uuid.uuid4().hex[:8]}",
                            source_id=source_id,
                            order=1,
                            text=(
                                f"Görsel yüklendi ({width}x{height}px, kontrast: {contrast_preset}). "
                                "Metni bu alana yazıp onaylayabilirsiniz."
                            ),
                            page_number=1,
                            included=True,
                            teacher_confirmed=False,
                        )
                    ],
                    created_at=now,
                )

            updated = project.model_copy(
                update={
                    "rev": project.rev + 1,
                    "status": "SOURCES_READY",
                    "approved_rev": None,
                    "approved_at": None,
                    "sources": [*project.sources, source],
                    "updated_at": now,
                }
            )
            try:
                store.save_project(updated, expected_rev=project.rev)
            except (RevisionConflictError, NotFoundError):
                save_path.unlink(missing_ok=True)
                raise
            return source

        try:
            payload = AddTextSourceRequest.model_validate(await request.json())
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=422, detail="Geçersiz metin kaynağı isteği.") from exc
        _reject_forbidden_terms(payload.text, "text")
        project = _editable_project(project_id, payload.base_rev)
        source_id = f"src-{uuid.uuid4().hex[:8]}"
        blocks = split_text_into_blocks(source_id=source_id, text=payload.text)
        if not blocks:
            raise HTTPException(status_code=422, detail="Kaynak metni boş olamaz.")
        source = SourceModel(
            id=source_id,
            project_id=project_id,
            kind="text",
            mime_type="text/plain",
            size_bytes=len(payload.text.encode("utf-8")),
            blocks=blocks,
            created_at=now,
        )
        updated = project.model_copy(
            update={
                "rev": project.rev + 1,
                "status": "SOURCES_READY",
                "approved_rev": None,
                "approved_at": None,
                "sources": [*project.sources, source],
                "updated_at": now,
            }
        )
        store.save_project(updated, expected_rev=project.rev)
        return source

    @router.put("/projects/{project_id}/sources/{source_id}", response_model=SourceModel)
    def update_source_blocks(
        project_id: str,
        source_id: str,
        payload: UpdateSourceBlocksRequest,
    ) -> SourceModel:
        project = _editable_project(project_id, payload.base_rev)
        block_ids = {b.id for b in payload.blocks}
        other_ids = {b.id for src in project.sources if src.id != source_id for b in src.blocks}
        if len(block_ids) != len(payload.blocks) or block_ids & other_ids:
            raise HTTPException(422, "Kaynak blok kimlikleri proje içinde benzersiz olmalı.")
        for blk in payload.blocks:
            if blk.included and not blk.text.strip():
                raise HTTPException(422, "Dahil edilen kaynak bloğu boş olamaz.")
            _reject_forbidden_terms(blk.text, "block.text")

        updated_source: SourceModel | None = None
        new_sources: list[SourceModel] = []
        for src in project.sources:
            if src.id == source_id:
                existing_pages = {b.id: b.page_number for b in src.blocks}
                updated_source = src.model_copy(
                    update={
                        "blocks": [
                            BlockModel(
                                id=b.id,
                                source_id=source_id,
                                order=b.order,
                                text=b.text,
                                page_number=existing_pages.get(b.id),
                                included=b.included,
                                teacher_confirmed=b.teacher_confirmed,
                            )
                            for b in payload.blocks
                        ]
                    }
                )
                new_sources.append(updated_source)
            else:
                new_sources.append(src)

        if updated_source is None:
            raise NotFoundError(f"Source not found: {source_id}")

        updated_project = project.model_copy(
            update={
                "rev": project.rev + 1,
                "status": "SOURCES_READY",
                "approved_rev": None,
                "approved_at": None,
                "sources": new_sources,
                "updated_at": utc_now_iso(),
            }
        )
        store.save_project(updated_project, expected_rev=project.rev)
        return updated_source

    @router.post(
        "/projects/{project_id}/generate",
        response_model=GenerateAcceptedResponse,
        status_code=202,
    )
    def generate_project(
        project_id: str,
        payload: GenerateProjectRequest,
    ) -> GenerateAcceptedResponse:
        _reject_forbidden_terms(payload.learning_goal, "learning_goal")
        project = _editable_project(project_id, payload.base_rev)
        if not any(b.included for s in project.sources for b in s.blocks):
            raise HTTPException(
                status_code=422,
                detail="Üretim başlatmadan önce en az bir dahil edilmiş kaynak blok ekleyin.",
            )
        if not payload.support_preferences or (
            payload.variant_kind and payload.variant_kind not in payload.support_preferences
        ):
            raise HTTPException(422, "Üretilecek sürüm için destek tercihleri gerekli.")
        if payload.regenerate_item_id is not None:
            if not payload.variant_kind or not project.current_revision or project.status == "SOURCES_READY":
                raise HTTPException(status_code=422, detail="Yeniden üretim için sürüm ve soru seçilmelidir.")
            item = next((i for v in project.current_revision.variants if v.kind == payload.variant_kind
                         for i in v.items if i.id == payload.regenerate_item_id), None)
            if item is None or item.is_locked:
                raise HTTPException(status_code=422, detail="Soru bulunamadı veya kilitli.")
        job = service.enqueue_generation_job(project, payload)
        return GenerateAcceptedResponse(job_id=job.id, status=job.status)

    @router.get("/jobs/{job_id}", response_model=JobModel)
    def get_job(job_id: str) -> JobModel:
        return store.get_job(job_id)

    @router.patch("/projects/{project_id}/revisions", response_model=RevisionModel)
    def patch_revision(
        project_id: str,
        payload: PatchRevisionRequest,
    ) -> RevisionModel:
        project = _editable_project(project_id, payload.base_rev)
        revision = project.current_revision
        if revision is None or project.status == "SOURCES_READY":
            raise HTTPException(status_code=422, detail="Düzenlenecek bir revizyon henüz yok.")

        if payload.learning_goal is not None:
            _reject_forbidden_terms(payload.learning_goal, "learning_goal")
        if payload.prompt is not None:
            _reject_forbidden_terms(payload.prompt, "prompt")
        if payload.teacher_answer is not None:
            _reject_forbidden_terms(payload.teacher_answer, "teacher_answer")
        for choice in payload.choices or []:
            _reject_forbidden_terms(choice, "choices")

        new_variants = list(revision.variants)
        if payload.item_id:
            found_item = False
            rebuilt = []
            for variant in new_variants:
                if payload.variant_kind and variant.kind != payload.variant_kind:
                    rebuilt.append(variant)
                    continue
                items = []
                for item in variant.items:
                    if item.id == payload.item_id:
                        found_item = True
                        patch_data = {}
                        if payload.prompt is not None:
                            patch_data["prompt"] = payload.prompt
                        if payload.choices is not None:
                            patch_data["choices"] = payload.choices
                        if payload.teacher_answer is not None:
                            patch_data["teacher_answer"] = payload.teacher_answer
                        if payload.is_locked is not None:
                            patch_data["is_locked"] = payload.is_locked
                        try:
                            items.append(GeneratedItem.model_validate({**item.model_dump(), **patch_data}))
                        except ValidationError as exc:
                            raise HTTPException(status_code=422, detail="Soru düzenlemesi geçersiz.") from exc
                    else:
                        items.append(item)
                rebuilt.append(variant.model_copy(update={"items": items}))
            if not found_item:
                raise NotFoundError(f"Item not found: {payload.item_id}")
            new_variants = rebuilt

        now = utc_now_iso()
        next_rev = project.rev + 1
        content_edited = any(value is not None for value in (payload.prompt, payload.choices, payload.teacher_answer))
        findings = [
            f for f in revision.findings
            if not (content_edited and f.item_id == payload.item_id)
            and not (payload.learning_goal is not None and f.code == "FORBIDDEN_TERM_GOAL")
        ]
        updated_revision = revision.model_copy(
            update={
                "rev": next_rev,
                "learning_goal": payload.learning_goal or revision.learning_goal,
                "variants": new_variants,
                "findings": findings,
                "updated_at": now,
            }
        )
        updated_project = project.model_copy(
            update={
                "rev": next_rev,
                "status": "IN_REVIEW",
                "approved_rev": None,
                "approved_at": None,
                "learning_goal": updated_revision.learning_goal,
                "current_revision": updated_revision,
                "updated_at": now,
            }
        )
        summary, findings = run_deterministic_checks(updated_project)
        updated_revision = updated_revision.model_copy(update={"checks": summary, "findings": findings})
        updated_project = updated_project.model_copy(update={"current_revision": updated_revision})
        answer_keys = None
        if content_edited and payload.item_id:
            # The edited item's teacher answer is authoritative; old AI explanations/rubrics may no longer apply.
            answer_keys = {
                kind: [AnswerKeyEntry.model_validate(entry) for entry in entries if entry["item_id"] != payload.item_id]
                for kind, entries in store.get_answer_keys(project_id).items()
            }
        store.save_project(updated_project, answer_keys=answer_keys, expected_rev=project.rev)
        return updated_revision

    @router.post("/projects/{project_id}/checks", response_model=ChecksResponse)
    def run_checks(project_id: str, payload: BaseRevOnlyRequest) -> ChecksResponse:
        project = _editable_project(project_id, payload.base_rev)
        summary, findings = run_deterministic_checks(project)
        next_rev = project.rev + 1
        now = utc_now_iso()
        revision = project.current_revision
        if revision is not None:
            revision = revision.model_copy(
                update={
                    "rev": next_rev,
                    "checks": summary,
                    "findings": findings,
                    "updated_at": now,
                }
            )
        updated = project.model_copy(
            update={
                "rev": next_rev,
                "status": "IN_REVIEW" if project.status == "APPROVED" else project.status,
                "approved_rev": None,
                "approved_at": None,
                "current_revision": revision,
                "updated_at": now,
            }
        )
        store.save_project(updated, expected_rev=project.rev)
        return ChecksResponse(rev=next_rev, checks=summary, findings=findings)

    @router.post("/projects/{project_id}/findings/{finding_id}/review")
    def review_finding(
        project_id: str,
        finding_id: str,
        payload: ReviewFindingRequest,
    ):
        project = _editable_project(project_id, payload.base_rev)
        revision = project.current_revision
        if revision is None:
            raise NotFoundError("No active revision.")

        now = utc_now_iso()
        updated_finding = None
        new_findings = []
        for f in revision.findings:
            if f.id == finding_id:
                updated_finding = f.model_copy(
                    update={
                        "status": payload.status,
                        "review_rationale": payload.rationale.strip(),
                        "reviewed_at": now,
                    }
                )
                new_findings.append(updated_finding)
            else:
                new_findings.append(f)

        if updated_finding is None:
            raise NotFoundError(f"Finding not found: {finding_id}")

        open_blocking = sum(1 for f in new_findings if f.status == "OPEN" and f.severity == "blocking")
        open_non_blocking = sum(1 for f in new_findings if f.status == "OPEN" and f.severity != "blocking")
        updated_summary = revision.checks.model_copy(
            update={
                "pending_teacher_review_count": open_non_blocking,
                "failed_count": open_blocking,
            }
        )
        next_rev = project.rev + 1
        updated_project = project.model_copy(
            update={
                "rev": next_rev,
                "status": "IN_REVIEW" if project.status == "APPROVED" else project.status,
                "approved_rev": None,
                "approved_at": None,
                "current_revision": revision.model_copy(
                    update={
                        "rev": next_rev,
                        "findings": new_findings,
                        "checks": updated_summary,
                        "updated_at": now,
                    }
                ),
                "updated_at": now,
            }
        )
        store.save_project(updated_project, expected_rev=project.rev)
        return updated_finding

    @router.post("/projects/{project_id}/approve", response_model=ProjectModel)
    def approve_project(project_id: str, payload: BaseRevOnlyRequest) -> ProjectModel:
        project = _editable_project(project_id, payload.base_rev)
        revision = project.current_revision
        if revision is None or not revision.variants or project.status not in {"IN_REVIEW", "APPROVED"}:
            raise HTTPException(
                status_code=422,
                detail="Onaylamak için önce içerik üretilmiş olmalıdır.",
            )
        summary, findings = run_deterministic_checks(project)
        revision = revision.model_copy(update={"checks": summary, "findings": findings})
        open_blocking = [f for f in findings if f.status == "OPEN" and f.severity == "blocking"]
        if open_blocking:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"{len(open_blocking)} adet açık engelleyici (blocking) bulgu varken "
                    "çalışma onaylanamaz."
                ),
            )
        now = utc_now_iso()
        next_rev = project.rev + 1
        updated = project.model_copy(
            update={
                "rev": next_rev,
                "status": "APPROVED",
                "approved_rev": next_rev,
                "approved_at": now,
                "current_revision": revision.model_copy(update={"rev": next_rev, "updated_at": now}),
                "updated_at": now,
            }
        )
        return store.save_project(updated, expected_rev=project.rev)

    @router.post(
        "/projects/{project_id}/exports",
        response_model=ExportArtifactModel,
        status_code=201,
    )
    def create_export(
        project_id: str,
        payload: CreateExportRequest,
        request: Request,
    ) -> ExportArtifactModel:
        project = _editable_project(project_id, payload.base_rev)
        if project.status != "APPROVED" or project.approved_rev != project.rev:
            raise HTTPException(status_code=422, detail="Çıktı için güncel çalışma öğretmen tarafından onaylanmalıdır.")
        if not payload.preview_confirmed:
            raise HTTPException(
                status_code=422,
                detail="Çıktı oluşturmadan önce baskı önizleme onayı verilmelidir.",
            )
        answer_keys = store.get_answer_keys(project_id)
        try:
            filename, file_path, page_count = generate_export_pdf(
                export_dir=exports_dir,
                project=project,
                kind=payload.kind,
                variant_kind=payload.variant_kind,
                answer_keys=answer_keys,
            )
        except DocumentError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        export_id = f"exp-{uuid.uuid4().hex[:8]}"
        base_url = str(request.base_url).rstrip("/")
        artifact = ExportArtifactModel(
            id=export_id,
            project_id=project_id,
            rev=project.rev,
            kind=payload.kind,
            variant_kind=payload.variant_kind,
            copy_count=payload.copy_count,
            page_count=page_count,
            download_url=f"{base_url}/api/v1/projects/{project_id}/exports/{export_id}/download",
            filename=filename,
            created_at=utc_now_iso(),
        )
        store.save_export(artifact, file_path)
        return artifact

    @router.get("/projects/{project_id}/exports/{export_id}/download")
    def download_export(project_id: str, export_id: str) -> FileResponse:
        artifact, file_path = store.get_export(project_id, export_id)
        if not file_path.exists():
            raise NotFoundError(f"Export file missing on disk: {artifact.filename}")
        return FileResponse(
            path=str(file_path),
            media_type="application/pdf",
            filename=artifact.filename,
        )

    app.include_router(router)
    return app


app = create_app()

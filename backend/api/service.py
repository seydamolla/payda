"""Application service orchestrating checks, findings, approvals, and AI jobs."""

from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Callable
from pathlib import Path

from backend.ai import (
    AnswerKeyEntry,
    ContentGenerator,
    GenerationRequest,
    OllamaClient,
    OllamaConnectionError,
    OllamaError,
    SourceBlockInput,
    find_forbidden_terms,
)

from .schemas import (
    CheckSummaryModel,
    FindingModel,
    GenerateProjectRequest,
    JobModel,
    ProjectModel,
    RevisionModel,
)
from .store import NotFoundError, PaydaStore, RevisionConflictError, utc_now_iso


_GROUNDING_STOP_STEMS = {
    "soru", "sorun", "ceva", "yanı", "hang", "nede", "nası",
    "nedi", "bulu", "hesa", "yazı", "seçi", "veri", "önce", "sonr",
}


def _grounding_tokens(text: str) -> set[str]:
    folded = text.translate(str.maketrans({"İ": "i", "I": "ı"})).casefold()
    stems = {
        word[:4]
        for word in re.findall(r"[^\W\d_]{4,}", folded)
        if word[:4] not in _GROUNDING_STOP_STEMS
    }
    digits = set(re.findall(r"\d+", folded))
    return stems | digits


def run_deterministic_checks(project: ProjectModel) -> tuple[CheckSummaryModel, list[FindingModel]]:
    """Run deterministic quality, terminology, grounding, and support checks."""
    revision = project.current_revision
    now = utc_now_iso()
    if revision is None:
        return (
            CheckSummaryModel(
                passed_count=0,
                pending_teacher_review_count=0,
                failed_count=1,
                last_run_at=now,
            ),
            [
                FindingModel(
                    id=f"fnd-{uuid.uuid4().hex[:8]}",
                    code="NO_REVISION",
                    message="Henüz üretilmiş bir revizyon bulunmuyor.",
                    severity="blocking",
                    status="OPEN",
                )
            ],
        )

    existing_by_key = {
        (f.code, f.item_id, f.variant_kind): f
        for f in revision.findings
        if f.status != "OPEN"
    }

    findings: list[FindingModel] = []
    passed = 0
    pending_review = 0
    failed = 0

    def _add_finding(
        code: str,
        message: str,
        severity: str,
        *,
        item_id: str | None = None,
        variant_kind: str | None = None,
    ) -> None:
        prior = existing_by_key.get((code, item_id, variant_kind))
        if prior is not None and code not in {"MISSING_SOURCE_REF", "INVALID_SOURCE_REF", "QUESTION_COUNT_MISMATCH"}:
            findings.append(prior)
            return
        findings.append(
            FindingModel(
                id=f"fnd-{uuid.uuid4().hex[:8]}",
                code=code,
                message=message,
                severity=severity,  # type: ignore[arg-type]
                status="OPEN",
                item_id=item_id,
                variant_kind=variant_kind,  # type: ignore[arg-type]
            )
        )

    # Check 1: Teacher confirmation of source blocks
    included_blocks = [b for src in project.sources for b in src.blocks if b.included]
    if included_blocks and all(b.teacher_confirmed for b in included_blocks):
        passed += 1
    else:
        pending_review += 1
        _add_finding(
            "UNCONFIRMED_SOURCE_BLOCKS",
            "Dahil edilen kaynak bloklarda öğretmen onayı eksik; kaynak doğrulamasını kontrol edin.",
            "warning",
        )

    # Check 2: Forbidden terminology across goal and items
    term_violations = 0
    goal_hits = find_forbidden_terms(revision.learning_goal)
    if goal_hits:
        term_violations += 1
        _add_finding(
            "FORBIDDEN_TERM_GOAL",
            f"Öğrenme hedefinde yasaklı ifade tespit edildi: {', '.join(goal_hits)}",
            "blocking",
        )

    for variant in revision.variants:
        intro_hits = find_forbidden_terms(" ".join((variant.material_intro, variant.second_language_note or "")))
        if intro_hits:
            term_violations += 1
            _add_finding(
                "FORBIDDEN_TERM_INTRO", f"Anlatımda yasaklı ifade: {', '.join(intro_hits)}",
                "blocking", variant_kind=variant.kind,
            )
        for item in variant.items:
            combined = " ".join(
                [
                    item.prompt,
                    item.teacher_answer or "",
                    *(item.choices or []),
                    *(item.hints or []),
                    *(item.step_guides or []),
                ]
            )
            hits = find_forbidden_terms(combined)
            if hits:
                term_violations += 1
                _add_finding(
                    "FORBIDDEN_TERM_ITEM",
                    f"Soru metninde yasaklı ifade tespit edildi: {', '.join(hits)}",
                    "blocking",
                    item_id=item.id,
                    variant_kind=variant.kind,
                )
    if term_violations == 0:
        passed += 1
    else:
        failed += term_violations

    # Check 3: Source reference grounding and question count consistency
    valid_refs = {
        (src.id, b.id) for src in project.sources for b in src.blocks
        if b.included and b.source_id == src.id
    }
    valid_block_texts = {
        (src.id, b.id): b.text for src in project.sources for b in src.blocks
        if b.included and b.source_id == src.id
    }
    count_mismatches = 0
    invalid_refs = 0
    for variant in revision.variants:
        if len(variant.items) != project.question_count:
            count_mismatches += 1
            _add_finding(
                "QUESTION_COUNT_MISMATCH",
                f"Beklenen {project.question_count} soru yerine {len(variant.items)} soru bulunuyor.",
                "blocking",
                variant_kind=variant.kind,
            )
        for item in variant.items:
            if not item.source_refs:
                invalid_refs += 1
                _add_finding(
                    "MISSING_SOURCE_REF",
                    "Soru herhangi bir kaynak bloğa bağlanmamış.",
                    "blocking",
                    item_id=item.id,
                    variant_kind=variant.kind,
                )
            elif any((ref.source_id, ref.block_id) not in valid_refs for ref in item.source_refs):
                invalid_refs += 1
                _add_finding(
                    "INVALID_SOURCE_REF",
                    "Soru geçersiz, dışlanmış veya farklı bir kaynağa ait blok referansı içeriyor.",
                    "blocking",
                    item_id=item.id,
                    variant_kind=variant.kind,
                )
            else:
                item_tokens = _grounding_tokens(f"{item.prompt} {item.teacher_answer or ''}")
                cited_tokens = _grounding_tokens(
                    " ".join(valid_block_texts[(ref.source_id, ref.block_id)] for ref in item.source_refs)
                )
                if item_tokens and cited_tokens and item_tokens.isdisjoint(cited_tokens):
                    pending_review += 1
                    _add_finding(
                        "WEAK_SOURCE_REF",
                        "Soru metni ile bağlanan kaynak bloğu arasında ortak kavram veya sayı bulunamadı; kaynak eşleşmesini kontrol edin.",
                        "warning",
                        item_id=item.id,
                        variant_kind=variant.kind,
                    )
    if count_mismatches == 0:
        passed += 1
    else:
        failed += count_mismatches
    if invalid_refs == 0:
        passed += 1
    else:
        failed += invalid_refs

    # Check 4: Requested support fields present
    missing_supports = 0
    for variant in revision.variants:
        if variant.supports.hints and any(not i.hints for i in variant.items):
            missing_supports += 1
            _add_finding(
                "MISSING_HINTS",
                "İpucu desteği açık olmasına rağmen bazı sorularda ipucu eksik.",
                "warning",
                variant_kind=variant.kind,
            )
        if variant.supports.step_by_step and any(not i.step_guides for i in variant.items):
            missing_supports += 1
            _add_finding(
                "MISSING_STEP_GUIDES",
                "İşlem basamakları açık olmasına rağmen bazı sorularda adım rehberi eksik.",
                "warning",
                variant_kind=variant.kind,
            )
    if missing_supports == 0:
        passed += 1
    else:
        pending_review += missing_supports

    # Check 5: Teacher answer presence for teacher_key separation
    missing_answers = sum(
        1 for v in revision.variants for i in v.items if not (i.teacher_answer or "").strip()
    )
    if missing_answers == 0:
        passed += 1
    else:
        pending_review += missing_answers
        _add_finding(
            "MISSING_TEACHER_ANSWER",
            f"{missing_answers} soruda öğretmen cevap anahtarı alanı boş.",
            "warning",
        )

    findings.extend(f for f in revision.findings if f.code in {"AI_QUALITY_CHECK", "CONCEPT_EXTRACTION_WARNING"})
    open_blocking = sum(1 for f in findings if f.status == "OPEN" and f.severity == "blocking")
    open_non_blocking = sum(1 for f in findings if f.status == "OPEN" and f.severity != "blocking")
    summary = CheckSummaryModel(
        passed_count=passed,
        pending_teacher_review_count=open_non_blocking,
        failed_count=open_blocking,
        last_run_at=now,
    )
    return summary, findings


class PaydaBackendService:
    """Connects FastAPI routes to SQLite storage and the local AI engine."""

    def __init__(
        self,
        store: PaydaStore,
        export_dir: Path,
        generator_factory: Callable[[], ContentGenerator] | None = None,
        run_jobs_in_thread: bool = True,
    ) -> None:
        self.store = store
        self.export_dir = export_dir
        self.export_dir.mkdir(parents=True, exist_ok=True)
        self._generator_factory = generator_factory or (lambda: ContentGenerator(client=OllamaClient()))
        self._run_jobs_in_thread = run_jobs_in_thread

    def enqueue_generation_job(
        self,
        project: ProjectModel,
        payload: GenerateProjectRequest,
    ) -> JobModel:
        now = utc_now_iso()
        job = JobModel(
            id=f"job-{uuid.uuid4().hex[:10]}",
            project_id=project.id,
            status="QUEUED",
            progress_percent=10,
            stage_message="Üretim kuyruğa alındı…",
            created_at=now,
            updated_at=now,
        )
        updated_project = project.model_copy(
            update={
                "rev": project.rev + 1,
                "status": "GENERATING",
                "learning_goal": payload.learning_goal,
                "support_preferences": payload.support_preferences,
                "approved_rev": None,
                "approved_at": None,
                "updated_at": now,
            }
        )
        self.store.save_project(updated_project, expected_rev=project.rev)
        self.store.save_job(job)

        if self._run_jobs_in_thread:
            worker = threading.Thread(
                target=self._execute_generation_job,
                args=(job.id, project.id, payload, project.status),
                daemon=True,
            )
            worker.start()
        else:
            self._execute_generation_job(job.id, project.id, payload, project.status)
        return self.store.get_job(job.id)

    def _execute_generation_job(
        self,
        job_id: str,
        project_id: str,
        payload: GenerateProjectRequest,
        previous_status: str,
    ) -> None:
        job = self.store.get_job(job_id)
        self.store.save_job(
            job.model_copy(
                update={
                    "status": "RUNNING",
                    "progress_percent": 35,
                    "stage_message": "Yerel AI modeli içerik ve soruları hazırlıyor…",
                    "updated_at": utc_now_iso(),
                }
            )
        )
        try:
            project = self.store.get_project(project_id)
            blocks = [
                SourceBlockInput(
                    id=b.id,
                    source_id=b.source_id,
                    order=b.order,
                    text=b.text,
                    page_number=b.page_number,
                    included=b.included,
                    teacher_confirmed=b.teacher_confirmed,
                )
                for src in project.sources
                for b in src.blocks
                if b.included
            ]
            if not blocks:
                raise ValueError("Üretim için dahil edilmiş en az bir kaynak blok eklemelisiniz.")

            locked_items = {}
            existing_keys = self.store.get_answer_keys(project.id)
            existing_answer_keys = {}
            if project.current_revision and previous_status != "SOURCES_READY":
                for variant in project.current_revision.variants:
                    locked_items[variant.kind] = variant.items
                    existing_answer_keys[variant.kind] = [
                        AnswerKeyEntry.model_validate(entry) for entry in existing_keys.get(variant.kind, [])
                    ]

            ai_request = GenerationRequest(
                project_id=project.id,
                subject=project.subject,
                grade_level=project.grade_level,
                output_language=project.output_language,
                estimated_minutes=project.estimated_minutes,
                question_count=project.question_count,
                learning_goal=payload.learning_goal,
                source_blocks=blocks,
                support_preferences=payload.support_preferences,
                regenerate_item_id=payload.regenerate_item_id,
                target_variant_kind=payload.variant_kind,
                locked_items=locked_items,
                existing_answer_keys=existing_answer_keys,
            )

            generator = self._generator_factory()
            ai_output = generator.generate(ai_request)

            now = utc_now_iso()
            next_rev = project.rev + 1

            # Merge regenerated single variant while keeping untouched variants intact.
            merged_variants = list(ai_output.variants)
            if project.current_revision and previous_status != "SOURCES_READY" and not payload.regenerate_item_id:
                old_variants = {variant.kind: variant for variant in project.current_revision.variants}
                # No draft was generated for a fully locked variant. Keep its existing instructional text.
                merged_variants = [
                    old_variants[v.kind].model_copy(update={
                        "supports": v.supports,
                        "items": v.items,
                        "estimated_pages": v.estimated_pages,
                        "second_language_note": old_variants[v.kind].second_language_note if v.supports.second_language else None,
                    })
                    if v.kind in old_variants and all(item.is_locked for item in v.items) else v
                    for v in merged_variants
                ]
            if payload.variant_kind and project.current_revision and previous_status != "SOURCES_READY":
                existing_others = [
                    v for v in project.current_revision.variants if v.kind != payload.variant_kind
                ]
                merged_variants = existing_others + merged_variants
                merged_variants.sort(key=lambda v: 0 if v.kind == "standard" else 1)

            merged_keys = dict(ai_output.teacher_answer_keys)
            if payload.variant_kind:
                for k, entries in existing_keys.items():
                    if k != payload.variant_kind:
                        merged_keys[k] = [AnswerKeyEntry.model_validate(e) for e in entries]  # type: ignore[index]

            revision = RevisionModel(
                rev=next_rev,
                learning_goal=payload.learning_goal,
                variants=merged_variants,
                findings=[
                    FindingModel(
                        id=f.id,
                        item_id=f.item_id,
                        variant_kind=f.variant_kind,
                        code=f.code,
                        message=f.message,
                        severity=f.severity,
                        status=f.status,
                    )
                    for f in ai_output.findings
                ],
                updated_at=now,
            )
            updated_project = project.model_copy(
                update={
                    "rev": next_rev,
                    "status": "IN_REVIEW",
                    "learning_goal": payload.learning_goal,
                    "support_preferences": payload.support_preferences,
                    "current_revision": revision,
                    "updated_at": now,
                }
            )
            summary, checked_findings = run_deterministic_checks(updated_project)
            updated_project = updated_project.model_copy(
                update={
                    "current_revision": revision.model_copy(
                        update={"checks": summary, "findings": checked_findings}
                    )
                }
            )
            self.store.save_project(updated_project, answer_keys=merged_keys, expected_rev=project.rev)
            self.store.save_job(
                job.model_copy(
                    update={
                        "status": "SUCCEEDED",
                        "progress_percent": 100,
                        "stage_message": f"Üretim tamamlandı (rev {next_rev}).",
                        "result_rev": next_rev,
                        "updated_at": now,
                    }
                )
            )
        except OllamaConnectionError as exc:
            self._fail_job(
                project_id,
                job,
                "Yerel Ollama servisine erişilemiyor (http://127.0.0.1:11434). "
                f"Lütfen Ollama'yı başlatın. ({exc})",
                previous_status,
            )
        except (OllamaError, ValueError, RuntimeError, NotFoundError) as exc:
            self._fail_job(project_id, job, str(exc)[:400], previous_status)

    def _fail_job(self, project_id: str, job: JobModel, message: str, previous_status: str) -> None:
        now = utc_now_iso()
        try:
            project = self.store.get_project(project_id)
            if project.status == "GENERATING":
                fallback_status = "IN_REVIEW" if previous_status in {"APPROVED", "IN_REVIEW"} else "SOURCES_READY"
                self.store.save_project(
                    project.model_copy(update={"status": fallback_status, "rev": project.rev + 1, "updated_at": now}),
                    expected_rev=project.rev,
                )
        except (NotFoundError, RevisionConflictError):
            pass
        self.store.save_job(
            job.model_copy(
                update={
                    "status": "FAILED",
                    "progress_percent": 100,
                    "stage_message": "Üretim başarısız oldu.",
                    "error_message": message,
                    "updated_at": now,
                }
            )
        )

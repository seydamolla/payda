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
    GenerationOutput,
    CloudClient,
    CloudConnectionError,
    CloudError,
    SourceBlockInput,
    find_forbidden_terms,
)
from backend.quality.grounding import _anchors, relevant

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
    "soru", "ceva", "yanı", "hang", "nede", "nası",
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
        if prior is not None and code not in {
            "MISSING_SOURCE_REF", "INVALID_SOURCE_REF", "UNCONFIRMED_SOURCE_BLOCKS", "QUESTION_COUNT_MISMATCH"
        }:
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
    confirmed = {
        (src.id, block.id): block.text
        for src in project.sources
        for block in src.blocks
        if src.project_id == project.id and block.included and block.teacher_confirmed
        and block.text.strip() and block.source_id == src.id
    }
    if included_blocks and len(confirmed) == len(included_blocks):
        passed += 1
    else:
        failed += 1
        _add_finding(
            "UNCONFIRMED_SOURCE_BLOCKS",
            "Dahil edilen kaynak bloklarda öğretmen onayı eksik; kaynak doğrulamasını kontrol edin.",
            "blocking",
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
                code = "MISSING_SOURCE_REF"
                message = "Soru herhangi bir kaynak bloğa bağlanmamış."
            elif any(
                (ref.source_id, ref.block_id) not in confirmed
                or (ref.excerpt is not None and (
                    not ref.excerpt.strip() or ref.excerpt not in confirmed[ref.source_id, ref.block_id]
                ))
                for ref in item.source_refs
            ):
                code = "INVALID_SOURCE_REF"
                message = "Sorunun kaynak bağlantısı veya alıntısı doğrulanamadı."
            else:
                item_text = f"{item.prompt} {item.teacher_answer or ''}"
                if len(item.source_refs) > 1 and any(
                    _anchors(evidence) and not relevant(item_text, evidence)
                    for ref in item.source_refs
                    for evidence in (ref.excerpt if ref.excerpt is not None else confirmed[ref.source_id, ref.block_id],)
                ):
                    code = "INVALID_SOURCE_REF"
                    message = "Sorunun kaynak bağlantısı, alıntısı veya içerik ilişkisi doğrulanamadı."
                else:
                    cited_text = " ".join(
                        ref.excerpt if ref.excerpt is not None else confirmed[(ref.source_id, ref.block_id)]
                        for ref in item.source_refs
                    )
                    item_tokens = _grounding_tokens(item_text)
                    cited_tokens = _grounding_tokens(cited_text)
                    if (
                        (item_tokens and cited_tokens and item_tokens.isdisjoint(cited_tokens))
                        or (_anchors(item_text) and _anchors(cited_text) and not relevant(item_text, cited_text))
                    ):
                        pending_review += 1
                        _add_finding(
                            "WEAK_SOURCE_REF",
                            "Soru metni ile bağlanan kaynak bloğu arasında ortak kavram veya sayı bulunamadı; kaynak eşleşmesini kontrol edin.",
                            "warning",
                            item_id=item.id,
                            variant_kind=variant.kind,
                        )
                    continue
            invalid_refs += 1
            _add_finding(code, message, "blocking", item_id=item.id, variant_kind=variant.kind)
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
    """Connects FastAPI routes to SQLite storage and the cloud AI services."""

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
        self._generator_factory = generator_factory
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
                    "stage_message": "İçerik ve sorular hazırlanıp denetleniyor…",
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

            requested = [payload.variant_kind] if payload.variant_kind else list(payload.support_preferences)
            fully_locked = {
                kind for kind in requested
                if not payload.regenerate_item_id
                and locked_items.get(kind)
                and len(locked_items[kind]) == project.question_count
                and all(item.is_locked for item in locked_items[kind])
            }
            if fully_locked:
                ai_request.support_preferences = {
                    kind: payload.support_preferences[kind] for kind in requested if kind not in fully_locked
                }
            if ai_request.support_preferences:
                if self._generator_factory:
                    ai_output = self._generator_factory().generate(ai_request)
                else:
                    with CloudClient() as client:
                        ai_output = ContentGenerator(client=client).generate(ai_request)
            else:
                ai_output = GenerationOutput(variants=[], teacher_answer_keys={})

            now = utc_now_iso()
            next_rev = project.rev + 1

            # Fully locked variants never reach the model. Keep their text and items
            # while respecting changes to the requested supports.
            merged_variants = list(ai_output.variants)
            if project.current_revision and previous_status != "SOURCES_READY":
                for variant in project.current_revision.variants:
                    if variant.kind in fully_locked:
                        supports = payload.support_preferences[variant.kind]
                        merged_variants.append(variant.model_copy(update={
                            "supports": supports,
                            "second_language_note": variant.second_language_note if supports.second_language else None,
                        }))
                    elif payload.variant_kind and variant.kind != payload.variant_kind:
                        merged_variants.append(variant)
                merged_variants.sort(key=lambda v: 0 if v.kind == "standard" else 1)

            # Match by variant and item ID, even when the stored order differs.
            # A previously edited item may have no rubric. Never invent one.
            merged_keys = {}
            for variant in merged_variants:
                kind = variant.kind
                previous = {key.item_id: key for key in existing_answer_keys.get(kind, [])}
                fresh = {key.item_id: key for key in ai_output.teacher_answer_keys.get(kind, [])}
                keys = []
                for item in variant.items:
                    preserved = (
                        item.is_locked
                        or (payload.variant_kind is not None and kind != payload.variant_kind)
                        or (payload.regenerate_item_id is not None and item.id != payload.regenerate_item_id)
                    )
                    key = (previous if preserved else fresh).get(item.id)
                    if key is not None:
                        keys.append(key)
                merged_keys[kind] = keys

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
        except CloudConnectionError:
            self._fail_job(
                project_id,
                job,
                "Bulut hizmetine ulaşılamadı. Bağlantıyı kontrol edin.",
                previous_status,
            )
        except (CloudError, ValueError, RuntimeError, NotFoundError) as exc:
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

"""Adaptive educational content, question, and answer-key generator for PAYDA V4."""

from __future__ import annotations

import math
import uuid

from .concept_extractor import ConceptExtractor
from .model_manager import ModelManager
from .ollama_client import OllamaClient, OllamaGenerateResult
from .prompt_engine import PromptEngine, find_forbidden_terms
from .retry_manager import RetryManager
from .schemas import (
    AnswerKeyEntry,
    ConceptExtractionResult,
    EvaluationCriterion,
    GeneratedItem,
    GeneratedVariant,
    GenerationFinding,
    GenerationOutput,
    GenerationRequest,
    GenerationTelemetry,
    LLMItemDraft,
    LLMVariantDraft,
    OllamaRuntimeOptions,
    SourceBlockInput,
    SourceRef,
    VariantKind,
    VariantSupportConfig,
)


class ContentGenerator:
    """High-level local AI service producing mobile-compatible PAYDA V4 variants."""

    def __init__(
        self,
        client: OllamaClient | None = None,
        model_manager: ModelManager | None = None,
        prompt_engine: PromptEngine | None = None,
        retry_manager: RetryManager | None = None,
        concept_extractor: ConceptExtractor | None = None,
    ) -> None:
        self.client = client or OllamaClient()
        self.model_manager = model_manager or ModelManager(self.client)
        self.prompt_engine = prompt_engine or PromptEngine()
        self.retry_manager = retry_manager or RetryManager(max_attempts=3)
        self.concept_extractor = concept_extractor or ConceptExtractor(
            self.client,
            prompt_engine=self.prompt_engine,
            retry_manager=self.retry_manager,
        )

    @staticmethod
    def _estimate_item_pages(item: GeneratedItem, supports: VariantSupportConfig) -> float:
        base = 0.28
        if item.choices:
            base += 0.08
        if item.step_guides:
            base += 0.1
        if item.hints:
            base += 0.06
        if item.glossary_terms:
            base += 0.06
        if supports.wide_spacing:
            base *= 1.25
        return round(base, 2)

    @staticmethod
    def _validate_variant_draft(
        draft: LLMVariantDraft,
        expected_count: int,
        supports: VariantSupportConfig,
        valid_block_ids: set[str],
    ) -> list[str]:
        issues: list[str] = []
        if len(draft.items) != expected_count:
            issues.append(
                f"Tam olarak {expected_count} soru üretilmeliydi, ancak {len(draft.items)} soru geldi."
            )

        if draft.material_intro:
            hits = find_forbidden_terms(draft.material_intro)
            if hits:
                issues.append(f"Giriş metninde yasaklı ifade: {', '.join(hits)}")
        if draft.second_language_note:
            hits = find_forbidden_terms(draft.second_language_note)
            if hits:
                issues.append(f"İkinci dil notunda yasaklı ifade: {', '.join(hits)}")

        for idx, item in enumerate(draft.items, start=1):
            all_texts = [item.prompt, item.teacher_answer, item.explanation, *item.hints, *item.step_guides]
            for text in all_texts:
                hits = find_forbidden_terms(text)
                if hits:
                    issues.append(f"Soru {idx} yasaklı ifade içeriyor: {', '.join(hits)}")
                    break

            if item.question_type == "multiple_choice" and (not item.choices or len(item.choices) < 3):
                issues.append(f"Soru {idx} çoktan seçmeli olmasına rağmen yeterli seçenek içermiyor.")

            rubric_sum = sum(c.points for c in item.rubric)
            if rubric_sum != item.total_points:
                issues.append(
                    f"Soru {idx} rubrik puan toplamı ({rubric_sum}) total_points ({item.total_points}) ile eşit değil."
                )

            if supports.step_by_step and not item.step_guides:
                issues.append(f"Soru {idx} için işlem basamakları (step_guides) eksik.")
            if supports.hints and not item.hints:
                issues.append(f"Soru {idx} için ipucu (hints) eksik.")
            if supports.glossary and not item.glossary_terms:
                issues.append(f"Soru {idx} için kavram sözlüğü (glossary_terms) eksik.")

            bad_refs = [bid for bid in item.source_block_ids if bid not in valid_block_ids]
            if bad_refs:
                issues.append(
                    f"Soru {idx} geçersiz source_block_ids içeriyor: {', '.join(bad_refs)}"
                )

        if supports.second_language and not (draft.second_language_note or "").strip():
            issues.append("İkinci dil desteği açık olmasına rağmen second_language_note boş.")

        return issues

    @staticmethod
    def _build_source_refs(
        item_draft: LLMItemDraft,
        block_map: dict[str, SourceBlockInput],
        fallback_block: SourceBlockInput,
    ) -> list[SourceRef]:
        refs: list[SourceRef] = []
        seen: set[str] = set()
        for bid in item_draft.source_block_ids:
            if bid in block_map and bid not in seen:
                blk = block_map[bid]
                refs.append(
                    SourceRef(
                        source_id=blk.source_id,
                        block_id=blk.id,
                        excerpt=blk.text.strip()[:160],
                    )
                )
                seen.add(bid)
        if not refs:
            refs.append(
                SourceRef(
                    source_id=fallback_block.source_id,
                    block_id=fallback_block.id,
                    excerpt=fallback_block.text.strip()[:160],
                )
            )
        return refs

    def _convert_draft_to_variant(
        self,
        *,
        variant_kind: VariantKind,
        supports: VariantSupportConfig,
        draft: LLMVariantDraft,
        block_map: dict[str, SourceBlockInput],
        fallback_block: SourceBlockInput,
        locked_items: list[GeneratedItem],
        regenerate_item_id: str | None = None,
    ) -> tuple[GeneratedVariant, list[AnswerKeyEntry]]:
        items: list[GeneratedItem] = []
        answer_keys: list[AnswerKeyEntry] = []

        if regenerate_item_id and locked_items:
            # Keep locked and untouched items intact, swapping only the regenerated slot.
            replacement_draft = draft.items[0]
            for existing in locked_items:
                if existing.id == regenerate_item_id and not existing.is_locked:
                    new_item = self._materialize_item(
                        item_id=existing.id,
                        order=existing.order,
                        draft=replacement_draft,
                        supports=supports,
                        block_map=block_map,
                        fallback_block=fallback_block,
                    )
                    items.append(new_item)
                    answer_keys.append(self._materialize_answer_key(existing.id, replacement_draft))
                else:
                    items.append(existing)
                    answer_keys.append(
                        AnswerKeyEntry(
                            item_id=existing.id,
                            answer=existing.teacher_answer or "Mevcut onaylı cevap korundu.",
                            explanation="Kilitli veya değiştirilmeyen soru.",
                            total_points=10,
                            rubric=[
                                EvaluationCriterion(
                                    criterion="Önceki madde korundu",
                                    points=10,
                                    expected_evidence="Öğretmen incelemesiyle doğrulanan yanıt.",
                                )
                            ],
                        )
                    )
        else:
            # Preserve locked items verbatim, appending newly generated items up to target order.
            order_cursor = 1
            for existing in locked_items:
                if existing.is_locked:
                    items.append(existing.model_copy(update={"order": order_cursor}))
                    answer_keys.append(
                        AnswerKeyEntry(
                            item_id=existing.id,
                            answer=existing.teacher_answer or "Mevcut onaylı cevap korundu.",
                            explanation="Kilitli soru olduğu için önceki yanıt korundu.",
                            total_points=10,
                            rubric=[
                                EvaluationCriterion(
                                    criterion="Kilitli madde korundu",
                                    points=10,
                                    expected_evidence="Öğretmen incelemesiyle doğrulanan yanıt.",
                                )
                            ],
                        )
                    )
                    order_cursor += 1
            for item_draft in draft.items:
                item_id = f"{variant_kind}-{uuid.uuid4().hex[:8]}"
                new_item = self._materialize_item(
                    item_id=item_id,
                    order=order_cursor,
                    draft=item_draft,
                    supports=supports,
                    block_map=block_map,
                    fallback_block=fallback_block,
                )
                items.append(new_item)
                answer_keys.append(self._materialize_answer_key(item_id, item_draft))
                order_cursor += 1

        total_pages = max(1, math.ceil(sum(i.estimated_pages or 0.3 for i in items)))
        label = "Standart" if variant_kind == "standard" else "Destekli"
        variant = GeneratedVariant(
            id=f"var-{variant_kind}-{uuid.uuid4().hex[:8]}",
            kind=variant_kind,
            label=label,
            supports=supports,
            items=items,
            estimated_pages=float(total_pages),
        )
        return variant, answer_keys

    def _materialize_item(
        self,
        *,
        item_id: str,
        order: int,
        draft: LLMItemDraft,
        supports: VariantSupportConfig,
        block_map: dict[str, SourceBlockInput],
        fallback_block: SourceBlockInput,
    ) -> GeneratedItem:
        item = GeneratedItem(
            id=item_id,
            order=order,
            prompt=draft.prompt.strip(),
            choices=draft.choices,
            teacher_answer=draft.teacher_answer.strip(),
            hints=draft.hints if supports.hints and draft.hints else None,
            step_guides=draft.step_guides if supports.step_by_step and draft.step_guides else None,
            glossary_terms=(
                draft.glossary_terms if supports.glossary and draft.glossary_terms else None
            ),
            source_refs=self._build_source_refs(draft, block_map, fallback_block),
            is_locked=False,
        )
        return item.model_copy(update={"estimated_pages": self._estimate_item_pages(item, supports)})

    @staticmethod
    def _materialize_answer_key(item_id: str, draft: LLMItemDraft) -> AnswerKeyEntry:
        rubric_total = sum(c.points for c in draft.rubric)
        total_points = rubric_total if rubric_total > 0 else draft.total_points
        return AnswerKeyEntry(
            item_id=item_id,
            answer=draft.teacher_answer.strip(),
            explanation=draft.explanation.strip(),
            total_points=total_points,
            rubric=draft.rubric,
        )

    def generate(
        self,
        request: GenerationRequest,
        *,
        model: str | None = None,
        run_concept_analysis: bool = True,
        options: OllamaRuntimeOptions | None = None,
    ) -> GenerationOutput:
        """Generate adapted Standard/Supported variants, teacher keys, and findings."""
        included_blocks = [b for b in request.source_blocks if b.included]
        if not included_blocks:
            raise ValueError("Üretim için en az bir dahil edilmiş (included=True) kaynak blok gereklidir.")

        findings: list[GenerationFinding] = []
        if not any(b.teacher_confirmed for b in included_blocks):
            findings.append(
                GenerationFinding(
                    id=f"fnd-{uuid.uuid4().hex[:8]}",
                    code="UNCONFIRMED_SOURCE_BLOCKS",
                    message=(
                        "Dahil edilen kaynak blokların hiçbiri öğretmen tarafından onaylanmamış; "
                        "üretilen soruları incelemeden onaylamayın."
                    ),
                    severity="warning",
                )
            )

        selected_model = model or self.model_manager.select_best_available_model()
        runtime_opts = options or self.model_manager.build_runtime_options(temperature=0.25)
        block_map = {b.id: b for b in included_blocks}
        fallback_block = included_blocks[0]
        telemetry_list: list[GenerationTelemetry] = []

        concept_result: ConceptExtractionResult | None = None
        if run_concept_analysis and not request.regenerate_item_id:
            concept_result, concept_tel, concept_warnings = self.concept_extractor.extract(
                model=selected_model,
                subject=request.subject,
                grade_level=request.grade_level,
                source_blocks=included_blocks,
                output_language=request.output_language,
                options=runtime_opts,
            )
            telemetry_list.append(concept_tel)
            for warn in concept_warnings:
                findings.append(
                    GenerationFinding(
                        id=f"fnd-{uuid.uuid4().hex[:8]}",
                        code="CONCEPT_EXTRACTION_WARNING",
                        message=warn,
                        severity="warning",
                    )
                )

        target_kinds: list[VariantKind]
        if request.target_variant_kind:
            target_kinds = [request.target_variant_kind]
        else:
            target_kinds = [k for k in ("standard", "supported") if k in request.support_preferences]

        system_prompt = self.prompt_engine.build_system_prompt(request.output_language)
        variants: list[GeneratedVariant] = []
        teacher_answer_keys: dict[VariantKind, list[AnswerKeyEntry]] = {}
        material_intros: dict[VariantKind, str] = {}
        second_language_notes: dict[VariantKind, str] = {}

        for kind in target_kinds:
            supports = request.support_preferences[kind]
            existing_items = request.locked_items.get(kind, [])

            if request.regenerate_item_id:
                target_item = next(
                    (i for i in existing_items if i.id == request.regenerate_item_id),
                    None,
                )
                if target_item and target_item.is_locked:
                    raise ValueError(
                        f"Kilitli soru yeniden üretilemez (item_id={request.regenerate_item_id})."
                    )
                expected_count = 1
                locked_prompts = [
                    i.prompt for i in existing_items if i.id != request.regenerate_item_id
                ]
            else:
                locked_only = [i for i in existing_items if i.is_locked]
                expected_count = max(1, request.question_count - len(locked_only))
                locked_prompts = [i.prompt for i in locked_only]

            def _invoke_variant(
                _attempt: int,
                repair_feedback: str | None,
                *,
                _kind: VariantKind = kind,
                _expected: int = expected_count,
                _locked: list[str] = locked_prompts,
            ) -> tuple[LLMVariantDraft, OllamaGenerateResult]:
                prompt = self.prompt_engine.build_variant_generation_prompt(
                    request=request,
                    variant_kind=_kind,
                    concept_analysis=concept_result,
                    question_count_override=_expected,
                    locked_prompts=_locked,
                    repair_feedback=repair_feedback,
                )
                return self.client.generate_structured(
                    model=selected_model,
                    prompt=prompt,
                    response_model=LLMVariantDraft,
                    system=system_prompt,
                    options=runtime_opts,
                )

            draft, tel, residual_issues = self.retry_manager.run_with_repair(
                model=selected_model,
                operation_name=f"generate_variant_{kind}",
                call_fn=_invoke_variant,
                validator_fn=lambda d, _exp=expected_count, _sup=supports: self._validate_variant_draft(
                    d,
                    _exp,
                    _sup,
                    set(block_map.keys()),
                ),
            )
            telemetry_list.append(tel)

            if draft.material_intro.strip():
                material_intros[kind] = draft.material_intro.strip()
            if draft.second_language_note and draft.second_language_note.strip():
                second_language_notes[kind] = draft.second_language_note.strip()

            variant, keys = self._convert_draft_to_variant(
                variant_kind=kind,
                supports=supports,
                draft=draft,
                block_map=block_map,
                fallback_block=fallback_block,
                locked_items=existing_items,
                regenerate_item_id=request.regenerate_item_id,
            )
            variants.append(variant.model_copy(update={
                "material_intro": draft.material_intro.strip(),
                "second_language_note": draft.second_language_note if supports.second_language else None,
            }))
            teacher_answer_keys[kind] = keys

            for issue in residual_issues:
                findings.append(
                    GenerationFinding(
                        id=f"fnd-{uuid.uuid4().hex[:8]}",
                        variant_kind=kind,
                        code="AI_QUALITY_CHECK",
                        message=issue,
                        severity="blocking" if "yasaklı ifade" in issue.lower() else "warning",
                    )
                )

        return GenerationOutput(
            concept_analysis=concept_result,
            material_intros=material_intros,
            second_language_notes=second_language_notes,
            variants=variants,
            teacher_answer_keys=teacher_answer_keys,
            findings=findings,
            telemetry=telemetry_list,
        )

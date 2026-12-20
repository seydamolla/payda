"""Adaptive educational content, question, and answer-key generator for PAYDA V4."""

from __future__ import annotations

import math
from decimal import Decimal
import json
import re
import uuid

from ..quality.semantic_checker import _content_words, _overlap
from .source_tools import select_blocks
from .concept_extractor import ConceptExtractor
from .model_manager import ModelManager, select_model
from .cloud_client import CloudClient, CloudGenerateResult
from .prompt_engine import PromptEngine, find_forbidden_terms
from .retry_manager import RetryManager
from .review import review_questions
from .schemas import (
    AnswerKeyEntry,
    ConceptExtractionResult,
    GeneratedItem,
    GeneratedVariant,
    GenerationFinding,
    GenerationOutput,
    GenerationRequest,
    GenerationTelemetry,
    LLMItemDraft,
    LLMVariantDraft,
    RuntimeOptions,
    SourceBlockInput,
    SourceRef,
    VariantKind,
    VariantSupportConfig,
)


_NUMBER = r"\d{1,12}(?:[.,]\d{1,6})?"
_EXPR = rf"({_NUMBER})\s*([+×*xX÷/−-])\s*({_NUMBER})"
_SYMBOLS = str.maketrans({"×": "*", "x": "*", "X": "*", "÷": "/", "−": "-"})


def _numeric_fact(item, text):
    """Accept a bare equation only if the same ordered operation and result are supported."""
    question = re.sub(r"^\s*(?:Soru\s*)?\d+[:.)]\s+", "", item.prompt, flags=re.I)
    match = re.fullmatch(
        rf"\s*(?:(?:hesaplayınız|hesapla|işlem)\s*:?\s*)?{_EXPR}\s*=?\s*\??\s*", question, re.I
    )
    if not match:
        return None
    answer = str(item.teacher_answer).strip()
    if not re.fullmatch(_NUMBER, answer):
        return None

    def parts(m):
        return Decimal(m[1].replace(",", ".")), m[2].translate(_SYMBOLS), Decimal(m[3].replace(",", "."))

    a, op, b = parts(match)
    key = Decimal(answer.replace(",", "."))
    if not {"+": a+b == key, "-": a-b == key, "*": a*b == key,
            "/": b != 0 and key*b == a}[op]:
        return None
    for line in text.splitlines():
        if len(line.strip()) > 280:
            continue
        formula = re.fullmatch(rf"\s*{_EXPR}\s*=\s*({_NUMBER})\s*[.;]?\s*", line)
        if formula and parts(formula) == (a, op, b) and Decimal(formula[4].replace(",", ".")) == key:
            return line.strip()
    return None


def _unsupported_blocks(item: LLMItemDraft, blocks: dict[str, SourceBlockInput]) -> list[str]:
    """Require evidence independently. Lexical overlap is a filter, not proof of meaning."""
    evidence = re.sub(r"^\s*(?:Soru\s*)?\d+\s*[:.)]\s+", "", item.prompt, flags=re.I) + " " + item.teacher_answer
    numbers = re.compile(r"\b\d+(?:[.,/]\d+)?\b")
    words = [w for w in _content_words(evidence) if w.isalpha()]
    values = set(numbers.findall(evidence))
    unsupported = []
    for bid in dict.fromkeys(item.source_block_ids):
        block = blocks.get(bid)
        if block and block.included and block.teacher_confirmed:
            common = _overlap(words, _content_words(block.text))
            shared_values = values.intersection(numbers.findall(block.text))
            if common >= 2 or (common and shared_values) or _numeric_fact(item, block.text):
                continue
        unsupported.append(bid)
    return unsupported


def _has_source_evidence(item, blocks):
    return bool(item.source_block_ids) and not _unsupported_blocks(item, blocks)


def _excerpt(item, text):
    """Select a contiguous quote near the strongest match, not the first paragraph."""
    tokens = _content_words(item.prompt + " " + item.teacher_answer)
    if formula := _numeric_fact(item, text):
        return formula
    best, score = "", 0
    for line in text.splitlines():
        words = list(re.finditer(r"\S+", line))
        end = 0
        for start, word in enumerate(words):
            end = max(start, end)
            while end < len(words) and words[end].end() - word.start() <= 280:
                end += 1
            if start == end:
                continue
            span = line[word.start():words[end-1].end()]
            overlap = _overlap(tokens, _content_words(span))
            if overlap > score:
                best, score = span, overlap
            if end == len(words):
                break
    return best


class ContentGenerator:
    """High-level cloud AI service producing mobile-compatible PAYDA V4 variants."""

    def __init__(
        self,
        client: CloudClient | None = None,
        model_manager: ModelManager | None = None,
        prompt_engine: PromptEngine | None = None,
        retry_manager: RetryManager | None = None,
        concept_extractor: ConceptExtractor | None = None,
    ) -> None:
        self.client = client or CloudClient()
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
        block_map: dict[str, SourceBlockInput],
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

            bad_refs = [bid for bid in item.source_block_ids if bid not in block_map]
            if not item.source_block_ids:
                issues.append(f"Soru {idx} için source_block_ids boş.")
            elif bad_refs:
                issues.append(
                    f"Soru {idx} geçersiz source_block_ids içeriyor: {', '.join(bad_refs)}"
                )

            elif unsupported := _unsupported_blocks(item, block_map):
                issues.append(f"Soru {idx}: source_block_ids için onay veya içerik bağı eksik: {', '.join(unsupported)}.")

        if supports.second_language and not (draft.second_language_note or "").strip():
            issues.append("İkinci dil desteği açık olmasına rağmen second_language_note boş.")

        return issues

    @staticmethod
    def _build_source_refs(
        item_draft: LLMItemDraft,
        block_map: dict[str, SourceBlockInput],
    ) -> list[SourceRef]:
        # A partially invalid citation must not become a verified reference by filtering.
        if not _has_source_evidence(item_draft, block_map):
            return []
        refs: list[SourceRef] = []
        seen: set[str] = set()
        for bid in item_draft.source_block_ids:
            if bid in block_map and bid not in seen:
                blk = block_map[bid]
                refs.append(
                    SourceRef(
                        source_id=blk.source_id,
                        block_id=blk.id,
                        excerpt=_excerpt(item_draft, blk.text),
                    )
                )
                seen.add(bid)
        return refs

    def _convert_draft_to_variant(
        self,
        *,
        variant_kind: VariantKind,
        supports: VariantSupportConfig,
        draft: LLMVariantDraft | None,
        block_map: dict[str, SourceBlockInput],
        locked_items: list[GeneratedItem],
        existing_answer_keys: list[AnswerKeyEntry],
        regenerate_item_id: str | None = None,
    ) -> tuple[GeneratedVariant, list[AnswerKeyEntry]]:
        items: list[GeneratedItem] = []
        answer_keys: list[AnswerKeyEntry] = []
        key_map = {entry.item_id: entry for entry in existing_answer_keys}

        if regenerate_item_id and draft is not None:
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
                    )
                    items.append(new_item)
                    answer_keys.append(self._materialize_answer_key(existing.id, replacement_draft))
                else:
                    items.append(existing)
                    if existing.id in key_map:
                        answer_keys.append(key_map[existing.id])
        else:
            # Preserve locked items verbatim, appending newly generated items up to target order.
            order_cursor = 1
            for existing in locked_items:
                if existing.is_locked:
                    items.append(existing.model_copy(update={"order": order_cursor}))
                    if existing.id in key_map:
                        answer_keys.append(key_map[existing.id])
                    order_cursor += 1
            for item_draft in draft.items if draft else []:
                item_id = f"{variant_kind}-{uuid.uuid4().hex[:8]}"
                new_item = self._materialize_item(
                    item_id=item_id,
                    order=order_cursor,
                    draft=item_draft,
                    supports=supports,
                    block_map=block_map,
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
            source_refs=self._build_source_refs(draft, block_map),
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
        options: RuntimeOptions | None = None,
    ) -> GenerationOutput:
        """Generate adapted Standard/Supported variants, teacher keys, and findings."""
        included_blocks = [b for b in request.source_blocks if b.included and b.text.strip()]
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

        target_kinds: list[VariantKind]
        if request.target_variant_kind:
            target_kinds = [request.target_variant_kind]
        else:
            target_kinds = [k for k in ("standard", "supported") if k in request.support_preferences]

        needs_generation = bool(request.regenerate_item_id) or any(
            sum(item.is_locked for item in request.locked_items.get(kind, [])) < request.question_count
            for kind in target_kinds
        )
        selected_model = model or (self.model_manager.select_best_available_model(purpose="generation") if needs_generation else "")
        runtime_opts = options or (self.model_manager.build_runtime_options(temperature=0.55) if needs_generation else None)
        block_map = {b.id: b for b in included_blocks}
        if len(block_map) != len(included_blocks):
            raise ValueError("Kaynak blok kimlikleri benzersiz olmalı.")
        if needs_generation and sum(len(b.text) for b in included_blocks) > 6000:
            included_blocks = select_blocks(self.client, included_blocks, request.learning_goal)
            request = request.model_copy(update={"source_blocks": included_blocks})
            block_map = {b.id: b for b in included_blocks}
        telemetry_list: list[GenerationTelemetry] = []

        concept_result: ConceptExtractionResult | None = None
        if needs_generation and run_concept_analysis and not request.regenerate_item_id:
            concept_result, concept_tel, concept_warnings = self.concept_extractor.extract(
                model=select_model(self.client, purpose="analysis"),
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
                if target_item is None:
                    raise ValueError(f"Yeniden üretilecek soru bulunamadı (item_id={request.regenerate_item_id}).")
                if target_item.is_locked:
                    raise ValueError(
                        f"Kilitli soru yeniden üretilemez (item_id={request.regenerate_item_id})."
                    )
                expected_count = 1
                locked_prompts = [
                    i.prompt for i in existing_items if i.id != request.regenerate_item_id
                ]
            else:
                locked_only = [i for i in existing_items if i.is_locked]
                expected_count = max(0, request.question_count - len(locked_only))
                locked_prompts = [i.prompt for i in locked_only]

            if expected_count == 0:
                variant, keys = self._convert_draft_to_variant(
                    variant_kind=kind,
                    supports=supports,
                    draft=None,
                    block_map=block_map,
                    locked_items=existing_items,
                    existing_answer_keys=request.existing_answer_keys.get(kind, []),
                )
                variants.append(variant)
                teacher_answer_keys[kind] = keys
                continue

            def _invoke_variant(
                _attempt: int,
                repair_feedback: str | None,
                *,
                _kind: VariantKind = kind,
                _expected: int = expected_count,
                _locked: list[str] = locked_prompts,
            ) -> tuple[LLMVariantDraft, CloudGenerateResult]:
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
                    purpose="generation",
                )

            draft, tel, residual_issues = self.retry_manager.run_with_repair(
                model=selected_model,
                operation_name=f"generate_variant_{kind}",
                call_fn=_invoke_variant,
                validator_fn=lambda d, _exp=expected_count, _sup=supports: self._validate_variant_draft(
                    d,
                    _exp,
                    _sup,
                    block_map,
                ),
                approval_fn=lambda d: review_questions(
                    self.client, [item.model_dump(mode="json") for item in d.items],
                    source=json.dumps({
                        "subject": request.subject, "grade_level": request.grade_level,
                        "learning_goal": request.learning_goal, "output_language": request.output_language,
                        "blocks": {block.id: block.text for block in included_blocks},
                    }, ensure_ascii=False),
                ),
            )
            telemetry_list.append(tel)
            if len(draft.items) != expected_count:
                raise ValueError("Model istenen sayıda soru üretmedi. Yeniden deneyin.")

            if draft.material_intro.strip():
                material_intros[kind] = draft.material_intro.strip()
            if draft.second_language_note and draft.second_language_note.strip():
                second_language_notes[kind] = draft.second_language_note.strip()

            variant, keys = self._convert_draft_to_variant(
                variant_kind=kind,
                supports=supports,
                draft=draft,
                block_map=block_map,
                locked_items=existing_items,
                existing_answer_keys=request.existing_answer_keys.get(kind, []),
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
                        severity=(
                            "blocking"
                            if "yasaklı ifade" in issue.lower()
                            or "source_block_ids" in issue
                            or "soru üretilmeliydi" in issue.lower()
                            else "warning"
                        ),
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

"""Source text concept extraction, topic analysis, and learning goal suggestion."""

from __future__ import annotations

from .cloud_client import CloudClient, CloudGenerateResult
from .prompt_engine import PromptEngine, find_forbidden_terms
from .retry_manager import RetryManager
from .source_tools import select_blocks
from .schemas import (
    ConceptExtractionResult,
    GenerationTelemetry,
    RuntimeOptions,
    OutputLanguage,
    SourceBlockInput,
)


class ConceptExtractor:
    """Extracts structured concepts, topic metadata, and Bloom learning goals."""

    def __init__(
        self,
        client: CloudClient,
        prompt_engine: PromptEngine | None = None,
        retry_manager: RetryManager | None = None,
    ) -> None:
        self.client = client
        self.prompt_engine = prompt_engine or PromptEngine()
        self.retry_manager = retry_manager or RetryManager(max_attempts=3)

    def _validate_extraction(
        self,
        result: ConceptExtractionResult,
        valid_block_ids: set[str],
    ) -> list[str]:
        issues: list[str] = []
        texts_to_scan = [
            result.analysis.detected_topic,
            result.analysis.summary,
            *[c.term for c in result.concepts],
            *[c.definition for c in result.concepts],
            *[g.statement for g in result.suggested_learning_goals],
        ]
        for txt in texts_to_scan:
            hits = find_forbidden_terms(txt)
            if hits:
                issues.append(f"Yasaklı ifade tespit edildi: {', '.join(hits)}")
                break

        for concept in result.concepts:
            if not concept.source_block_ids:
                issues.append(f"Kavram '{concept.term}' için kaynak bloğu eksik. Kaynağı kontrol edin.")
                continue
            unknown = [bid for bid in concept.source_block_ids if bid not in valid_block_ids]
            if unknown:
                issues.append(
                    f"Kavram '{concept.term}' geçersiz kaynak blok kimliği içeriyor: {', '.join(unknown)}"
                )
        return issues

    def extract(
        self,
        *,
        model: str,
        subject: str,
        grade_level: int,
        source_blocks: list[SourceBlockInput],
        output_language: OutputLanguage = "tr",
        options: RuntimeOptions | None = None,
    ) -> tuple[ConceptExtractionResult, GenerationTelemetry, list[str]]:
        included = [b for b in source_blocks if b.included and b.text.strip()]
        if not included:
            raise ValueError("En az bir dahil edilmiş (included=True) kaynak blok gereklidir.")

        valid_block_ids = {b.id for b in included}
        if len(valid_block_ids) != len(included):
            raise ValueError("Kaynak blok kimlikleri benzersiz olmalı.")
        included = select_blocks(self.client, included, subject, allow_unmatched=True)
        valid_block_ids = {b.id for b in included}
        system_prompt = self.prompt_engine.build_system_prompt(output_language)
        base_prompt = self.prompt_engine.build_concept_extraction_prompt(
            subject=subject,
            grade_level=grade_level,
            output_language=output_language,
            blocks=included,
        )

        def _invoke(
            _attempt: int,
            repair_feedback: str | None,
        ) -> tuple[ConceptExtractionResult, CloudGenerateResult]:
            prompt = base_prompt
            if repair_feedback:
                prompt = f"{base_prompt}\n\nÖnceki Hatalar (Düzelt):\n{repair_feedback}"
            return self.client.generate_structured(
                model=model,
                prompt=prompt,
                response_model=ConceptExtractionResult,
                system=system_prompt,
                options=options,
                purpose="analysis",
            )

        result, telemetry, warnings = self.retry_manager.run_with_repair(
            model=model,
            operation_name="concept_extraction",
            call_fn=_invoke,
            validator_fn=lambda res: self._validate_extraction(res, valid_block_ids),
        )

        # Never infer a citation from paragraph order after repair fails.
        for concept in result.concepts:
            concept.source_block_ids = [
                bid for bid in dict.fromkeys(concept.source_block_ids) if bid in valid_block_ids
            ]

        return result, telemetry, warnings

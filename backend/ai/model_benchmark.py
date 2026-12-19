"""Benchmarking suite for comparing local Ollama models on Turkish education tasks.

Measures latency, tokens/sec, JSON/schema validity, Turkish linguistic signals,
concept coverage, rubric completeness, forbidden-term violations, and RAM/VRAM deltas
across multiple subjects (Matematik, Fen Bilimleri, Türkçe, Sosyal Bilgiler).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .model_manager import ModelManager, query_memory_snapshot
from .ollama_client import OllamaClient, OllamaError, extract_json_payload
from .prompt_engine import PromptEngine, find_forbidden_terms
from .schemas import (
    BenchmarkCaseResult,
    GenerationRequest,
    LLMVariantDraft,
    ModelBenchmarkSummary,
    OllamaRuntimeOptions,
    SourceBlockInput,
    VariantSupportConfig,
)

_TURKISH_CHARS = set("çğıöşüÇĞİÖŞÜ")
_COMMON_TR_WORDS = {
    "ve",
    "ile",
    "bir",
    "bu",
    "için",
    "olarak",
    "kaç",
    "nedir",
    "nasıl",
    "öğrenci",
    "göre",
    "verilen",
    "adım",
    "soru",
    "sonuç",
}


def score_turkish_quality(text: str) -> float:
    """Heuristic 0-100 score checking Turkish diacritics, vocabulary, and length."""
    cleaned = text.strip()
    if not cleaned:
        return 0.0

    words = [w.strip(".,!?;:()[]\"'").lower() for w in cleaned.split() if w.strip()]
    if len(words) < 8:
        return 25.0

    tr_char_ratio = sum(1 for ch in cleaned if ch in _TURKISH_CHARS) / max(1, len(cleaned))
    diacritic_score = min(40.0, (tr_char_ratio / 0.025) * 40.0)

    tr_word_hits = sum(1 for w in words if w in _COMMON_TR_WORDS)
    vocab_score = min(35.0, (tr_word_hits / 4.0) * 35.0)

    sentence_endings = sum(1 for ch in cleaned if ch in ".?!")
    structure_score = min(25.0, (sentence_endings / 2.0) * 25.0)

    return round(min(100.0, diacritic_score + vocab_score + structure_score), 1)


def score_concept_coverage(text: str, expected_keywords: list[str]) -> float:
    """Percentage of expected subject keywords appearing in generated output."""
    if not expected_keywords:
        return 100.0
    lowered = text.lower()
    hits = sum(1 for kw in expected_keywords if kw.lower() in lowered)
    return round((hits / len(expected_keywords)) * 100.0, 1)


class ModelBenchmark:
    """Runs repeatable offline multi-subject benchmarks across local models."""

    def __init__(
        self,
        client: OllamaClient | None = None,
        model_manager: ModelManager | None = None,
        prompt_engine: PromptEngine | None = None,
    ) -> None:
        self.client = client or OllamaClient()
        self.model_manager = model_manager or ModelManager(self.client)
        self.prompt_engine = prompt_engine or PromptEngine()

    def run_case(
        self,
        *,
        model: str,
        case: dict[str, Any],
        options: OllamaRuntimeOptions | None = None,
    ) -> BenchmarkCaseResult:
        block = SourceBlockInput(
            id=f"blk-{case['case_id']}",
            source_id=f"src-{case['case_id']}",
            order=1,
            text=case["source_text"],
            included=True,
            teacher_confirmed=True,
        )
        request = GenerationRequest(
            project_id=f"bench-{case['case_id']}",
            subject=case["subject"],
            grade_level=case["grade_level"],
            output_language="tr",
            estimated_minutes=15,
            question_count=2,
            learning_goal=case["learning_goal"],
            source_blocks=[block],
            support_preferences={
                "supported": VariantSupportConfig(
                    short_sentences=True,
                    wide_spacing=True,
                    step_by_step=True,
                    hints=True,
                    glossary=True,
                    second_language=False,
                )
            },
        )
        system_prompt = self.prompt_engine.build_system_prompt("tr")
        user_prompt = self.prompt_engine.build_variant_generation_prompt(
            request=request,
            variant_kind="supported",
        )
        runtime_opts = options or self.model_manager.build_runtime_options(
            temperature=0.2,
            num_predict=1536,
        )

        before = query_memory_snapshot()
        json_valid = False
        schema_valid = False
        forbidden_hits: list[str] = []
        tr_score = 0.0
        coverage_score = 0.0
        rubric_complete = False
        latency_ms = 0.0
        tps = 0.0
        prompt_tokens = 0
        eval_tokens = 0
        error_msg: str | None = None

        try:
            raw = self.client.generate(
                model=model,
                prompt=user_prompt,
                system=system_prompt,
                options=runtime_opts,
                json_schema=LLMVariantDraft.model_json_schema(),
            )
            latency_ms = raw.duration_ms
            tps = raw.tokens_per_second
            prompt_tokens = raw.prompt_tokens
            eval_tokens = raw.eval_tokens

            extracted = extract_json_payload(raw.content)
            parsed = json.loads(extracted)
            json_valid = True

            draft = LLMVariantDraft.model_validate(parsed)
            schema_valid = True

            combined_parts = [draft.material_intro]
            rubric_ok = True
            for item in draft.items:
                combined_parts.extend(
                    [item.prompt, item.teacher_answer, item.explanation, *item.hints, *item.step_guides]
                )
                if not item.rubric or sum(c.points for c in item.rubric) != item.total_points:
                    rubric_ok = False
            combined_text = "\n".join(combined_parts)
            forbidden_hits = find_forbidden_terms(combined_text)
            tr_score = score_turkish_quality(combined_text)
            coverage_score = score_concept_coverage(
                combined_text,
                list(case.get("expected_keywords", [])),
            )
            rubric_complete = rubric_ok and len(draft.items) == request.question_count
        except (OllamaError, json.JSONDecodeError, ValidationError) as exc:
            error_msg = f"{type(exc).__name__}: {str(exc)[:240]}"

        after = query_memory_snapshot()
        ram_before = float(before["ram_used_gb"] or 0.0)
        ram_after = float(after["ram_used_gb"] or 0.0)
        ram_delta_mb = round((ram_after - ram_before) * 1024.0, 1)

        vram_before = before["vram_used_mb"] if isinstance(before["vram_used_mb"], int) else None
        vram_after = after["vram_used_mb"] if isinstance(after["vram_used_mb"], int) else None
        vram_delta = (
            vram_after - vram_before
            if isinstance(vram_before, int) and isinstance(vram_after, int)
            else None
        )

        success = json_valid and schema_valid and not forbidden_hits and rubric_complete
        return BenchmarkCaseResult(
            case_id=case["case_id"],
            subject=case["subject"],
            grade_level=case["grade_level"],
            model=model,
            success=success,
            json_valid=json_valid,
            schema_valid=schema_valid,
            forbidden_term_hits=forbidden_hits,
            turkish_quality_score=tr_score,
            concept_coverage_score=coverage_score,
            rubric_complete=rubric_complete,
            latency_ms=latency_ms,
            tokens_per_second=tps,
            prompt_tokens=prompt_tokens,
            eval_tokens=eval_tokens,
            ram_used_before_gb=ram_before,
            ram_used_after_gb=ram_after,
            ram_peak_delta_mb=ram_delta_mb,
            vram_used_before_mb=vram_before,
            vram_used_after_mb=vram_after,
            vram_peak_delta_mb=vram_delta,
            error=error_msg,
        )

    def benchmark_model(
        self,
        model: str,
        cases: list[dict[str, Any]] | None = None,
        options: OllamaRuntimeOptions | None = None,
    ) -> ModelBenchmarkSummary:
        target_cases = cases or self.prompt_engine.build_benchmark_cases()
        results = [self.run_case(model=model, case=c, options=options) for c in target_cases]
        count = len(results)
        vram_deltas = [r.vram_peak_delta_mb for r in results if r.vram_peak_delta_mb is not None]

        return ModelBenchmarkSummary(
            model=model,
            cases_run=count,
            cases_passed=sum(1 for r in results if r.success),
            json_valid_rate=round(sum(1 for r in results if r.json_valid) / max(1, count), 3),
            avg_latency_ms=round(sum(r.latency_ms for r in results) / max(1, count), 1),
            avg_tokens_per_second=round(
                sum(r.tokens_per_second for r in results) / max(1, count), 2
            ),
            avg_turkish_quality_score=round(
                sum(r.turkish_quality_score for r in results) / max(1, count), 1
            ),
            avg_concept_coverage_score=round(
                sum(r.concept_coverage_score for r in results) / max(1, count), 1
            ),
            forbidden_term_violations=sum(len(r.forbidden_term_hits) for r in results),
            max_ram_delta_mb=round(max((r.ram_peak_delta_mb for r in results), default=0.0), 1),
            max_vram_delta_mb=max(vram_deltas) if vram_deltas else None,
            results=results,
        )

    def compare_models(
        self,
        models: list[str],
        cases: list[dict[str, Any]] | None = None,
    ) -> list[ModelBenchmarkSummary]:
        summaries: list[ModelBenchmarkSummary] = []
        for model_name in models:
            summaries.append(self.benchmark_model(model=model_name, cases=cases))
        return summaries

    @staticmethod
    def format_markdown_report(summaries: list[ModelBenchmarkSummary]) -> str:
        lines = [
            "# PAYDA V4 Local Model Benchmark Report",
            "",
            "| Model | Passed | JSON Rate | Avg Latency (ms) | Tokens/s | TR Score | Concept % | Forbidden Hits | Max RAM Delta (MB) | Max VRAM Delta (MB) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for s in summaries:
            vram_txt = str(s.max_vram_delta_mb) if s.max_vram_delta_mb is not None else "N/A"
            lines.append(
                f"| `{s.model}` | {s.cases_passed}/{s.cases_run} | {s.json_valid_rate * 100:.0f}% | "
                f"{s.avg_latency_ms:.1f} | {s.avg_tokens_per_second:.2f} | "
                f"{s.avg_turkish_quality_score:.1f} | {s.avg_concept_coverage_score:.1f}% | "
                f"{s.forbidden_term_violations} | {s.max_ram_delta_mb:.1f} | {vram_txt} |"
            )
        return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PAYDA V4 offline Ollama benchmark runner")
    parser.add_argument(
        "--models",
        nargs="+",
        help="Model names to benchmark (defaults to locally installed Ollama models).",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to save full JSON benchmark report.",
    )
    args = parser.parse_args(argv)

    with OllamaClient() as client:
        manager = ModelManager(client)
        if not client.is_available():
            print("Local Ollama daemon is not reachable at http://127.0.0.1:11434", file=sys.stderr)
            return 1

        models = args.models or manager.list_installed_models()
        if not models:
            print("No locally installed Ollama models found.", file=sys.stderr)
            return 1

        bench = ModelBenchmark(client=client, model_manager=manager)
        summaries = bench.compare_models(models)
        print(bench.format_markdown_report(summaries))

        if args.output_json:
            args.output_json.parent.mkdir(parents=True, exist_ok=True)
            args.output_json.write_text(
                json.dumps([s.model_dump() for s in summaries], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

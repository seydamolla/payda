"""Offline unit tests for PAYDA V4 Local AI Engine (backend/ai)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from backend.ai import (
    ConceptExtractor,
    ContentGenerator,
    GeneratedItem,
    GenerationRequest,
    HardwareProfile,
    ModelBenchmark,
    ModelManager,
    OllamaClient,
    OllamaGenerateResult,
    OllamaOfflineSecurityError,
    OllamaResponseError,
    PromptEngine,
    RetryExhaustedError,
    RetryManager,
    SourceBlockInput,
    VariantSupportConfig,
    find_forbidden_terms,
)
from backend.ai.model_benchmark import score_concept_coverage, score_turkish_quality
from backend.ai.ollama_client import extract_json_payload
from backend.ai.schemas import SourceRef


def _make_source_blocks(confirmed: bool = True) -> list[SourceBlockInput]:
    return [
        SourceBlockInput(
            id="blk-1",
            source_id="src-1",
            order=1,
            text=(
                "Bir fırında sabah yapılan tepsinin 3/8'i öğlene kadar satılmıştır. "
                "Öğleden sonra aynı tepsiden 2/8 daha satılmıştır. Geriye kaçta kaçı kalmıştır?"
            ),
            included=True,
            teacher_confirmed=confirmed,
        )
    ]


def _sample_concept_json(block_id: str = "blk-1") -> str:
    return json.dumps(
        {
            "analysis": {
                "subject": "Matematik",
                "detected_topic": "Eşit paydalı kesirlerde toplama ve çıkarma",
                "subtopics": ["Kesir modelleri", "Günlük yaşam problemleri"],
                "estimated_difficulty": "intermediate",
                "language": "tr",
                "summary": "Tepside satılan ve kalan payların eşit paydalı kesirlerle bulunması.",
                "prerequisites": ["Bütün-parça ilişkisi"],
            },
            "concepts": [
                {
                    "term": "Payda",
                    "definition": "Bütünün kaç eş parçaya bölündüğünü gösteren sayıdır.",
                    "importance": "core",
                    "source_block_ids": [block_id],
                }
            ],
            "suggested_learning_goals": [
                {
                    "statement": "Öğrenci eşit paydalı kesirlerle verilen kalan miktar problemini çözer.",
                    "bloom_level": "apply",
                    "measurable_indicator": "Toplam satılan ve kalan kesri doğru ifade eder.",
                }
            ],
        },
        ensure_ascii=False,
    )


def _sample_variant_json(
    *,
    count: int = 2,
    block_id: str = "blk-1",
    with_supports: bool = True,
    forbidden_word: str = "",
    second_language_note: str | None = "Read carefully and show each step.",
    rubric_mismatch: bool = False,
) -> str:
    items: list[dict[str, Any]] = []
    for idx in range(1, count + 1):
        prompt = f"Soru {idx}: Tepsinin satılan ve kalan kesrini bulunuz. {forbidden_word}".strip()
        items.append(
            {
                "prompt": prompt,
                "question_type": "step_problem",
                "choices": None,
                "hints": ["Önce satılan payları birleştirin."] if with_supports else [],
                "step_guides": (
                    ["1. Satılan kesirleri toplayın.", "2. Bütünden (8/8) çıkarın."]
                    if with_supports
                    else []
                ),
                "glossary_terms": (
                    [{"term": "Payda", "definition": "Bütünün bölündüğü eş parça sayısı."}]
                    if with_supports
                    else []
                ),
                "source_block_ids": [block_id],
                "teacher_answer": "3/8 + 2/8 = 5/8 satıldı; 8/8 - 5/8 = 3/8 kaldı.",
                "explanation": "Paydalar eşit olduğu için paylar doğrudan toplanır ve çıkarılır.",
                "total_points": 10,
                "rubric": [
                    {
                        "criterion": "Satılan toplam kesri bulma",
                        "points": 5,
                        "expected_evidence": "5/8 sonucunu gösterir.",
                    },
                    {
                        "criterion": "Kalan kesri hesaplama",
                        "points": 3 if rubric_mismatch else 5,
                        "expected_evidence": "3/8 sonucunu gösterir.",
                    },
                ],
            }
        )
    return json.dumps(
        {
            "material_intro": "Bu çalışmada verilen kesir durumlarını adım adım inceleyeceğiz.",
            "second_language_note": second_language_note,
            "items": items,
        },
        ensure_ascii=False,
    )


def _mock_ollama_client(responses: list[str]) -> OllamaClient:
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5-coder:7b"}]})
        if request.url.path == "/api/generate":
            content = queue.pop(0) if queue else "{}"
            return httpx.Response(
                200,
                json={
                    "model": "qwen2.5-coder:7b",
                    "response": content,
                    "prompt_eval_count": 120,
                    "eval_count": 180,
                    "eval_duration": 3_000_000_000,
                    "load_duration": 100_000_000,
                    "total_duration": 3_500_000_000,
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport, base_url="http://127.0.0.1:11434")
    return OllamaClient(http_client=http_client)


def test_ollama_client_blocks_remote_url_and_offline_pull() -> None:
    with pytest.raises(OllamaOfflineSecurityError):
        OllamaClient(base_url="https://api.example.com")

    client = _mock_ollama_client([])
    with pytest.raises(OllamaOfflineSecurityError):
        client.pull_model("qwen2.5:7b")


def test_extract_json_payload_handles_fences_and_surrounding_text() -> None:
    raw = 'İşte çıktı:\n```json\n{"ok": true}\n```\nBitti.'
    assert json.loads(extract_json_payload(raw)) == {"ok": True}


def test_model_manager_recommends_for_rtx_4060_and_low_ram() -> None:
    hw = HardwareProfile(
        gpu_available=True,
        gpu_name="NVIDIA GeForce RTX 4060 Laptop GPU",
        vram_total_mb=8188,
        vram_free_mb=8000,
        cuda_version="13.5",
        driver_version="621.47",
        ram_total_gb=15.71,
        ram_available_gb=3.5,
        cpu_logical_cores=28,
    )
    manager = ModelManager()
    recs = manager.recommend_models(hardware=hw, installed_models=["qwen2.5-coder:7b"])
    assert recs[0].model_name == "qwen2.5-coder:7b"
    assert recs[0].role == "installed_local"
    assert any(r.family == "qwen" and r.role == "primary" for r in recs)

    opts = manager.build_runtime_options(hardware=hw)
    assert manager.build_runtime_options(hardware=hw, low_memory=False).num_ctx == 4096
    assert opts.num_ctx == 3072
    assert opts.num_gpu == 99
    assert opts.keep_alive == "3m"

    best = manager.select_best_available_model(
        hardware=hw,
        installed_models=["qwen2.5-coder:7b", "qwen2.5:7b-instruct-q4_K_M"],
    )
    assert best == "qwen2.5:7b-instruct-q4_K_M"


def test_terminology_guard_matches_mobile_rules() -> None:
    hits = find_forbidden_terms("Bu kolay BEP etkinliği F90 için %100 doğru sonuç verir.")
    assert "kolay" in hits
    assert "BEP" in hits
    assert "tanı kodu (ICD/F-kodu)" in hits
    assert "yüzde yüz doğru" in hits
    assert find_forbidden_terms("Paydaları eşit kesirleri modelleyerek toplayalım.") == []


def test_retry_manager_repairs_invalid_output_and_raises_when_exhausted() -> None:
    retry = RetryManager(max_attempts=3, base_backoff_seconds=0.0, sleep_fn=lambda _: None)
    seen_feedback: list[str | None] = []

    def flaky_call(attempt: int, feedback: str | None) -> tuple[str, OllamaGenerateResult]:
        seen_feedback.append(feedback)
        meta = OllamaGenerateResult(
            model="test",
            content="ok",
            duration_ms=50.0,
            prompt_tokens=10,
            eval_tokens=20,
            eval_duration_ns=500_000_000,
            load_duration_ns=0,
            total_duration_ns=500_000_000,
        )
        if attempt == 1:
            raise OllamaResponseError("bad json")
        return ("kolay soru" if attempt == 2 else "uygun soru", meta)

    value, telemetry, warnings = retry.run_with_repair(
        model="test",
        operation_name="flaky",
        call_fn=flaky_call,
        validator_fn=lambda txt: ["yasaklı"] if "kolay" in txt else [],
    )
    assert value == "uygun soru"
    assert telemetry.total_attempts == 3
    assert warnings == []
    assert seen_feedback[0] is None
    assert "bad json" in (seen_feedback[1] or "")
    assert "yasaklı" in (seen_feedback[2] or "")

    with pytest.raises(RetryExhaustedError):
        retry.run_with_repair(
            model="test",
            operation_name="always_fail",
            call_fn=lambda _a, _f: (_ for _ in ()).throw(OllamaResponseError("boom")),
        )


def test_concept_extractor_normalizes_invalid_block_ids() -> None:
    client = _mock_ollama_client([_sample_concept_json(block_id="blk-missing"), _sample_concept_json(block_id="blk-1")])
    extractor = ConceptExtractor(
        client=client,
        retry_manager=RetryManager(max_attempts=2, base_backoff_seconds=0.0, sleep_fn=lambda _: None),
    )
    res, telemetry, warnings = extractor.extract(
        model="qwen2.5-coder:7b",
        subject="Matematik",
        grade_level=5,
        source_blocks=_make_source_blocks(),
    )
    assert res.analysis.detected_topic.startswith("Eşit paydalı")
    assert res.concepts[0].source_block_ids == ["blk-1"]
    assert telemetry.total_attempts == 2
    assert warnings == []


def test_content_generator_full_flow_and_student_safe_stripping() -> None:
    client = _mock_ollama_client(
        [
            _sample_concept_json(block_id="blk-1"),
            _sample_variant_json(count=2, with_supports=False, second_language_note=None),
            _sample_variant_json(count=2, with_supports=True, forbidden_word="kolay"),
            _sample_variant_json(count=2, with_supports=True, rubric_mismatch=False),
        ]
    )
    generator = ContentGenerator(
        client=client,
        retry_manager=RetryManager(max_attempts=3, base_backoff_seconds=0.0, sleep_fn=lambda _: None),
    )
    req = GenerationRequest(
        project_id="proj-1",
        subject="Matematik",
        grade_level=5,
        output_language="tr",
        estimated_minutes=20,
        question_count=2,
        learning_goal="Öğrenci eşit paydalı kesir problemlerini adım adım çözer.",
        source_blocks=_make_source_blocks(confirmed=True),
        support_preferences={
            "standard": VariantSupportConfig(),
            "supported": VariantSupportConfig(
                short_sentences=True,
                wide_spacing=True,
                step_by_step=True,
                hints=True,
                glossary=True,
                second_language=True,
            ),
        },
        second_language="en",
    )

    output = generator.generate(req, model="qwen2.5-coder:7b")
    assert len(output.variants) == 2
    assert output.concept_analysis is not None
    assert "supported" in output.second_language_notes

    # Confirmed inputs are not flagged
    assert not any(f.code == "UNCONFIRMED_SOURCE_BLOCKS" for f in output.findings)

    # Supported variant repaired after forbidden word "kolay"
    supported = next(v for v in output.variants if v.kind == "supported")
    assert len(supported.items) == 2
    assert supported.items[0].hints
    assert supported.items[0].step_guides
    assert supported.items[0].glossary_terms
    assert supported.items[0].source_refs[0].block_id == "blk-1"

    # Student-safe serialization never exposes teacher_answer
    student_payload = supported.to_student_safe_dict()
    for item in student_payload["items"]:  # type: ignore[index]
        assert "teacher_answer" not in item

    # Teacher answer keys remain cleanly separated and rubric-summed
    assert len(output.teacher_answer_keys["supported"]) == 2
    assert output.teacher_answer_keys["supported"][0].total_points == 10


def test_content_generator_preserves_locked_items_on_regeneration() -> None:
    locked = GeneratedItem(
        id="std-locked-1",
        order=1,
        prompt="Kilitli soru metni.",
        teacher_answer="Kilitli cevap.",
        source_refs=[SourceRef(source_id="src-1", block_id="blk-1")],
        is_locked=True,
    )
    unlocked = GeneratedItem(
        id="std-open-2",
        order=2,
        prompt="Yenilenecek eski soru.",
        teacher_answer="Eski cevap.",
        source_refs=[SourceRef(source_id="src-1", block_id="blk-1")],
        is_locked=False,
    )

    client = _mock_ollama_client([_sample_variant_json(count=1, with_supports=False)])
    generator = ContentGenerator(client=client)

    # Attempting to regenerate a locked item must raise
    with pytest.raises(ValueError, match="Kilitli soru"):
        generator.generate(
            GenerationRequest(
                subject="Matematik",
                grade_level=5,
                question_count=2,
                learning_goal="Öğrenci kesirleri karşılaştırır ve toplar.",
                source_blocks=_make_source_blocks(),
                support_preferences={"standard": VariantSupportConfig()},
                regenerate_item_id="std-locked-1",
                target_variant_kind="standard",
                locked_items={"standard": [locked, unlocked]},
            ),
            model="qwen2.5-coder:7b",
        )

    output = generator.generate(
        GenerationRequest(
            subject="Matematik",
            grade_level=5,
            question_count=2,
            learning_goal="Öğrenci kesirleri karşılaştırır ve toplar.",
            source_blocks=_make_source_blocks(),
            support_preferences={"standard": VariantSupportConfig()},
            regenerate_item_id="std-open-2",
            target_variant_kind="standard",
            locked_items={"standard": [locked, unlocked]},
        ),
        model="qwen2.5-coder:7b",
    )
    items = output.variants[0].items
    assert items[0].prompt == "Kilitli soru metni."
    assert items[0].is_locked is True
    assert items[1].id == "std-open-2"
    assert items[1].prompt != "Yenilenecek eski soru."


def test_model_benchmark_multi_subject_and_report() -> None:
    cases = PromptEngine.build_benchmark_cases()[:2]
    client = _mock_ollama_client(
        [
            _sample_variant_json(count=2, block_id=f"blk-{cases[0]['case_id']}"),
            _sample_variant_json(count=2, block_id=f"blk-{cases[1]['case_id']}"),
        ]
    )
    bench = ModelBenchmark(client=client)
    summaries = bench.compare_models(["qwen2.5-coder:7b"], cases=cases)
    assert len(summaries) == 1
    assert summaries[0].cases_run == 2
    assert summaries[0].json_valid_rate == 1.0
    assert summaries[0].forbidden_term_violations == 0

    report = bench.format_markdown_report(summaries)
    assert "qwen2.5-coder:7b" in report
    assert score_turkish_quality("Öğrenci verilen kesir problemini adım adım ve düzenli biçimde çözer.") > 40
    assert score_concept_coverage("Kesir ve payda hesabı ile kalan tepsi", ["kesir", "payda", "tepsi"]) == 100.0


@pytest.mark.parametrize("refs", [[], ["missing"]])
def test_unlinked_concepts_stay_unlinked(refs):
    raw = json.loads(_sample_concept_json())
    for c in raw["concepts"]:
        c["source_block_ids"] = refs
    extractor = ConceptExtractor(client=_mock_ollama_client([json.dumps(raw)] * 2),
                                 retry_manager=RetryManager(max_attempts=2, sleep_fn=lambda _: None))
    out, telemetry, warnings = extractor.extract(
        model="test", subject="Matematik", grade_level=5, source_blocks=_make_source_blocks())
    assert telemetry.total_attempts == 2
    assert all(c.source_block_ids == [] for c in out.concepts)
    assert len(warnings) >= len(out.concepts)


def test_unconfirmed_source_warns_and_never_becomes_a_verified_reference():
    raw = _sample_variant_json(count=1, with_supports=False)
    gen = ContentGenerator(client=_mock_ollama_client([raw] * 2),
                           retry_manager=RetryManager(max_attempts=2, sleep_fn=lambda _: None))
    request = GenerationRequest(subject="Matematik", grade_level=5, learning_goal="Kesirleri toplama",
        question_count=1, source_blocks=_make_source_blocks(confirmed=False),
        support_preferences={"standard": VariantSupportConfig()})
    result = gen.generate(request, model="test", run_concept_analysis=False)
    assert any(f.code == "UNCONFIRMED_SOURCE_BLOCKS" for f in result.findings)
    assert not result.variants[0].items[0].source_refs
    assert any(f.severity == "blocking" for f in result.findings)

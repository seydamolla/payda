"""Pydantic v2 schemas for PAYDA V4 Local AI Engine.

Aligned directly with mobile/src/domain/models.ts so generated variants,
items, source references, support configurations, and findings can be
consumed by the mobile client without schema drift.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

OutputLanguage = Literal["tr", "en", "de", "fr", "ar"]
VariantKind = Literal["standard", "supported"]
SupportOptionKey = Literal[
    "short_sentences",
    "wide_spacing",
    "step_by_step",
    "hints",
    "glossary",
    "second_language",
]
FindingSeverity = Literal["info", "warning", "blocking"]
FindingStatus = Literal["OPEN", "RESOLVED", "ACKNOWLEDGED"]
QuestionType = Literal["multiple_choice", "open_ended", "short_answer", "step_problem"]


class VariantSupportConfig(BaseModel):
    """Mirrors VariantSupportConfig in mobile/src/domain/models.ts."""

    model_config = ConfigDict(extra="forbid")

    short_sentences: bool = False
    wide_spacing: bool = False
    step_by_step: bool = False
    hints: bool = False
    glossary: bool = False
    second_language: bool = False


class GlossaryTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=1, max_length=120)
    definition: str = Field(min_length=1, max_length=400)


class SourceBlockInput(BaseModel):
    """Input source block passed into the AI engine."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    order: int = Field(ge=0, default=1)
    text: str = Field(min_length=1)
    page_number: int | None = Field(default=None, ge=1)
    included: bool = True
    teacher_confirmed: bool = False


class SourceRef(BaseModel):
    """Mirrors SourceRef in mobile/src/domain/models.ts."""

    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1)
    block_id: str = Field(min_length=1)
    excerpt: str | None = Field(default=None, max_length=280)


class EvaluationCriterion(BaseModel):
    """Teacher-only rubric criterion for evaluating a student response."""

    model_config = ConfigDict(extra="forbid")

    criterion: str = Field(min_length=1, max_length=240)
    points: int = Field(ge=1, le=100)
    expected_evidence: str = Field(min_length=1, max_length=400)


class AnswerKeyEntry(BaseModel):
    """Teacher-only answer and evaluation rubric for a generated item."""

    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1)
    answer: str = Field(min_length=1, max_length=1200)
    explanation: str = Field(min_length=1, max_length=1500)
    total_points: int = Field(ge=1, le=100)
    rubric: list[EvaluationCriterion] = Field(min_length=1)


class GeneratedItem(BaseModel):
    """Mirrors Item in mobile/src/domain/models.ts with optional teacher answer."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    order: int = Field(ge=1)
    prompt: str = Field(min_length=1, max_length=1500)
    choices: list[str] | None = None
    teacher_answer: str | None = Field(
        default=None,
        description="Teacher-only answer/explanation. Never rendered in student_pdf or board views.",
    )
    hints: list[str] | None = None
    step_guides: list[str] | None = None
    glossary_terms: list[GlossaryTerm] | None = None
    source_refs: list[SourceRef] = Field(default_factory=list)
    is_locked: bool = False
    estimated_pages: float | None = Field(default=None, gt=0)

    def to_student_safe_dict(self) -> dict[str, object]:
        """Serialize item without teacher_answer for student_pdf and board views."""
        return self.model_dump(exclude={"teacher_answer"}, exclude_none=True)


class GeneratedVariant(BaseModel):
    """Mirrors Variant in mobile/src/domain/models.ts."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    kind: VariantKind
    label: str = Field(min_length=1, max_length=120)
    supports: VariantSupportConfig
    material_intro: str = ""
    second_language_note: str | None = None
    items: list[GeneratedItem] = Field(min_length=1)
    estimated_pages: float = Field(gt=0)

    def to_student_safe_dict(self) -> dict[str, object]:
        """Return student-safe copy with all teacher answers stripped."""
        data = self.model_dump(exclude={"items"})
        data["items"] = [item.to_student_safe_dict() for item in self.items]
        return data


class ExtractedConcept(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=1, max_length=120)
    definition: str = Field(min_length=1, max_length=400)
    importance: Literal["core", "supporting"] = "core"
    source_block_ids: list[str] = Field(default_factory=list)


class SubjectTopicAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1, max_length=120)
    detected_topic: str = Field(min_length=1, max_length=200)
    subtopics: list[str] = Field(default_factory=list, max_length=10)
    estimated_difficulty: Literal["foundational", "intermediate", "advanced"] = "intermediate"
    language: OutputLanguage = "tr"
    summary: str = Field(min_length=1, max_length=800)
    prerequisites: list[str] = Field(default_factory=list, max_length=8)


class LearningGoalSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement: str = Field(min_length=10, max_length=400)
    bloom_level: Literal["remember", "understand", "apply", "analyze", "evaluate", "create"]
    measurable_indicator: str = Field(min_length=5, max_length=300)


class ConceptExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis: SubjectTopicAnalysis
    concepts: list[ExtractedConcept] = Field(min_length=1, max_length=20)
    suggested_learning_goals: list[LearningGoalSuggestion] = Field(min_length=1, max_length=5)


class LLMItemDraft(BaseModel):
    """Raw structured item schema requested from Ollama JSON output."""

    model_config = ConfigDict(extra="ignore")

    prompt: str = Field(min_length=5, max_length=1500)
    question_type: QuestionType = "open_ended"
    choices: list[str] | None = None
    hints: list[str] = Field(default_factory=list)
    step_guides: list[str] = Field(default_factory=list)
    glossary_terms: list[GlossaryTerm] = Field(default_factory=list)
    source_block_ids: list[str] = Field(default_factory=list)
    teacher_answer: str = Field(min_length=1, max_length=1200)
    explanation: str = Field(min_length=1, max_length=1500)
    total_points: int = Field(ge=1, le=100, default=10)
    rubric: list[EvaluationCriterion] = Field(min_length=1)

    @field_validator("choices")
    @classmethod
    def _clean_choices(cls, value: list[str] | None) -> list[str] | None:
        if not value:
            return None
        cleaned = [c.strip() for c in value if c and c.strip()]
        return cleaned or None


class LLMVariantDraft(BaseModel):
    """Structured batch response expected from Ollama for a single variant."""

    model_config = ConfigDict(extra="ignore")

    material_intro: str = Field(default="", max_length=1200)
    second_language_note: str | None = Field(default=None, max_length=800)
    items: list[LLMItemDraft] = Field(min_length=1)


class GenerationRequest(BaseModel):
    """Input payload for generating adapted material, items, and answer keys."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(default="proj-local", min_length=1)
    subject: str = Field(min_length=1, max_length=120)
    grade_level: int = Field(ge=1, le=12)
    output_language: OutputLanguage = "tr"
    estimated_minutes: int = Field(ge=5, le=180, default=25)
    question_count: int = Field(ge=1, le=40, default=4)
    learning_goal: str = Field(min_length=5, max_length=800)
    source_blocks: list[SourceBlockInput] = Field(min_length=1)
    support_preferences: dict[VariantKind, VariantSupportConfig]
    second_language: OutputLanguage | None = "en"
    regenerate_item_id: str | None = None
    target_variant_kind: VariantKind | None = None
    locked_items: dict[VariantKind, list[GeneratedItem]] = Field(default_factory=dict)
    existing_answer_keys: dict[VariantKind, list[AnswerKeyEntry]] = Field(default_factory=dict)


class GenerationFinding(BaseModel):
    """Diagnostic warning aligned with mobile Finding interface."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    item_id: str | None = None
    variant_kind: VariantKind | None = None
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    severity: FindingSeverity = "warning"
    status: FindingStatus = "OPEN"


class GenerationTelemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    total_attempts: int = Field(ge=1)
    total_duration_ms: float = Field(ge=0)
    eval_tokens: int = Field(ge=0, default=0)
    prompt_tokens: int = Field(ge=0, default=0)
    tokens_per_second: float = Field(ge=0, default=0.0)


class GenerationOutput(BaseModel):
    """Complete output of PAYDA V4 Local AI Engine for one generation run."""

    model_config = ConfigDict(extra="forbid")

    concept_analysis: ConceptExtractionResult | None = None
    material_intros: dict[VariantKind, str] = Field(default_factory=dict)
    second_language_notes: dict[VariantKind, str] = Field(default_factory=dict)
    variants: list[GeneratedVariant]
    teacher_answer_keys: dict[VariantKind, list[AnswerKeyEntry]]
    findings: list[GenerationFinding] = Field(default_factory=list)
    telemetry: list[GenerationTelemetry] = Field(default_factory=list)


class HardwareProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gpu_available: bool
    gpu_name: str | None = None
    vram_total_mb: int | None = None
    vram_free_mb: int | None = None
    cuda_version: str | None = None
    driver_version: str | None = None
    ram_total_gb: float
    ram_available_gb: float
    cpu_logical_cores: int


class ModelRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_name: str
    family: Literal["qwen", "gemma", "other"]
    size_hint_gb: float
    turkish_rating: Literal["strong", "good", "fair"]
    role: Literal["primary", "fast_fallback", "installed_local"]
    reason: str
    recommended_num_ctx: int = Field(ge=1024, le=16384)
    recommended_num_gpu: int = Field(ge=0)
    recommended_keep_alive: str = "5m"


class OllamaRuntimeOptions(BaseModel):
    """Tuning parameters sent to Ollama /api/generate or /api/chat."""

    model_config = ConfigDict(extra="forbid")

    temperature: float = Field(ge=0.0, le=2.0, default=0.3)
    top_p: float = Field(ge=0.0, le=1.0, default=0.9)
    num_ctx: int = Field(ge=512, le=32768, default=4096)
    num_predict: int = Field(ge=128, le=8192, default=2048)
    num_gpu: int | None = Field(default=None, ge=0)
    num_thread: int | None = Field(default=None, ge=1)
    num_batch: int | None = Field(default=None, ge=32, le=2048)
    keep_alive: str = "5m"
    seed: int | None = None

    def to_ollama_options(self) -> dict[str, int | float]:
        opts: dict[str, int | float] = {
            "temperature": self.temperature,
            "top_p": self.top_p,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict,
        }
        if self.num_gpu is not None:
            opts["num_gpu"] = self.num_gpu
        if self.num_thread is not None:
            opts["num_thread"] = self.num_thread
        if self.num_batch is not None:
            opts["num_batch"] = self.num_batch
        if self.seed is not None:
            opts["seed"] = self.seed
        return opts


class BenchmarkCaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    subject: str
    grade_level: int
    model: str
    success: bool
    json_valid: bool
    schema_valid: bool
    forbidden_term_hits: list[str] = Field(default_factory=list)
    turkish_quality_score: float = Field(ge=0.0, le=100.0)
    concept_coverage_score: float = Field(ge=0.0, le=100.0)
    rubric_complete: bool = False
    latency_ms: float = Field(ge=0.0)
    tokens_per_second: float = Field(ge=0.0)
    prompt_tokens: int = Field(ge=0, default=0)
    eval_tokens: int = Field(ge=0, default=0)
    ram_used_before_gb: float = Field(ge=0.0, default=0.0)
    ram_used_after_gb: float = Field(ge=0.0, default=0.0)
    ram_peak_delta_mb: float = 0.0
    vram_used_before_mb: int | None = None
    vram_used_after_mb: int | None = None
    vram_peak_delta_mb: int | None = None
    error: str | None = None


class ModelBenchmarkSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    cases_run: int
    cases_passed: int
    json_valid_rate: float
    avg_latency_ms: float
    avg_tokens_per_second: float
    avg_turkish_quality_score: float
    avg_concept_coverage_score: float
    forbidden_term_violations: int
    max_ram_delta_mb: float
    max_vram_delta_mb: int | None = None
    results: list[BenchmarkCaseResult]

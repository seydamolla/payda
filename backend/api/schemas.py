"""Pydantic v2 API schemas matching mobile/src/domain/models.ts and endpoints.ts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.ai.schemas import (
    FindingSeverity,
    FindingStatus,
    GeneratedItem,
    GeneratedVariant,
    OutputLanguage,
    VariantKind,
    VariantSupportConfig,
)

ProjectStatus = Literal["DRAFT", "SOURCES_READY", "GENERATING", "IN_REVIEW", "APPROVED"]
SourceKind = Literal["text", "image", "pdf"]
JobStatus = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
ExportKind = Literal["student_pdf", "board", "teacher_key"]
ContrastPreset = Literal["normal", "high", "document"]


class BlockModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    source_id: str
    order: int
    text: str
    page_number: int | None = None
    included: bool = True
    teacher_confirmed: bool = False


class SourceModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    project_id: str
    kind: SourceKind
    filename: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    page_count: int | None = None
    contrast_preset: ContrastPreset | None = None
    blocks: list[BlockModel] = Field(default_factory=list)
    created_at: str


class FindingModel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    item_id: str | None = None
    variant_kind: VariantKind | None = None
    code: str
    message: str
    severity: FindingSeverity
    status: FindingStatus = "OPEN"
    review_rationale: str | None = None
    reviewed_at: str | None = None


class CheckSummaryModel(BaseModel):
    passed_count: int = 0
    pending_teacher_review_count: int = 0
    failed_count: int = 0
    last_run_at: str | None = None


class RevisionModel(BaseModel):
    rev: int
    learning_goal: str
    variants: list[GeneratedVariant] = Field(default_factory=list)
    findings: list[FindingModel] = Field(default_factory=list)
    checks: CheckSummaryModel = Field(default_factory=CheckSummaryModel)
    updated_at: str


class ProjectModel(BaseModel):
    id: str
    rev: int = 0
    status: ProjectStatus = "DRAFT"
    subject: str
    grade_level: int
    output_language: OutputLanguage = "tr"
    estimated_minutes: int = 25
    question_count: int = 4
    learning_goal: str = ""
    support_preferences: dict[VariantKind, VariantSupportConfig]
    sources: list[SourceModel] = Field(default_factory=list)
    current_revision: RevisionModel | None = None
    approved_rev: int | None = None
    approved_at: str | None = None
    created_at: str
    updated_at: str


class JobModel(BaseModel):
    id: str
    project_id: str
    status: JobStatus
    progress_percent: int = Field(ge=0, le=100, default=0)
    stage_message: str | None = None
    error_message: str | None = None
    result_rev: int | None = None
    created_at: str
    updated_at: str


class ExportArtifactModel(BaseModel):
    id: str
    project_id: str
    rev: int
    kind: ExportKind
    variant_kind: VariantKind | None = None
    copy_count: int | None = None
    page_count: int
    download_url: str
    filename: str
    created_at: str


def default_support_preferences() -> dict[VariantKind, VariantSupportConfig]:
    return {
        "standard": VariantSupportConfig(),
        "supported": VariantSupportConfig(
            short_sentences=True,
            wide_spacing=True,
            step_by_step=True,
            hints=True,
            glossary=False,
            second_language=False,
        ),
    }


class CreateProjectRequest(BaseModel):
    base_rev: int = 0
    subject: str = Field(min_length=1, max_length=120)
    grade_level: int = Field(ge=1, le=12)
    output_language: OutputLanguage = "tr"
    estimated_minutes: int = Field(ge=5, le=180)
    question_count: int = Field(ge=1, le=40)
    learning_goal: str = ""
    support_preferences: dict[VariantKind, VariantSupportConfig] | None = None


class AddTextSourceRequest(BaseModel):
    base_rev: int
    kind: Literal["text"] = "text"
    text: str = Field(min_length=1)


class SyncDraftRequest(BaseModel):
    operation_id: str | None = Field(default=None, min_length=1, max_length=128)
    base_rev: int = Field(ge=0)
    project_snapshot: ProjectModel


class BlockUpdateInput(BaseModel):
    id: str
    text: str = Field(min_length=1)
    order: int = Field(ge=0)
    included: bool = True
    teacher_confirmed: bool = False


class UpdateSourceBlocksRequest(BaseModel):
    base_rev: int
    blocks: list[BlockUpdateInput] = Field(min_length=1)


class GenerateProjectRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    base_rev: int
    learning_goal: str = Field(min_length=5, max_length=800)
    support_preferences: dict[VariantKind, VariantSupportConfig]
    regenerate_item_id: str | None = None
    variant_kind: VariantKind | None = None


class GenerateAcceptedResponse(BaseModel):
    job_id: str
    status: JobStatus


class PatchRevisionRequest(BaseModel):
    base_rev: int
    learning_goal: str | None = None
    variant_kind: VariantKind | None = None
    item_id: str | None = None
    prompt: str | None = None
    choices: list[str] | None = None
    teacher_answer: str | None = None
    is_locked: bool | None = None


class BaseRevOnlyRequest(BaseModel):
    base_rev: int


class ReviewFindingRequest(BaseModel):
    base_rev: int
    status: Literal["RESOLVED", "ACKNOWLEDGED"]
    rationale: str = Field(min_length=1, max_length=500)


class CreateExportRequest(BaseModel):
    base_rev: int
    kind: ExportKind
    variant_kind: VariantKind | None = None
    copy_count: int | None = Field(default=1, ge=0, le=200)
    preview_confirmed: bool


class ChecksResponse(BaseModel):
    rev: int
    checks: CheckSummaryModel
    findings: list[FindingModel]


__all__ = [
    "AddTextSourceRequest",
    "BaseRevOnlyRequest",
    "BlockModel",
    "BlockUpdateInput",
    "ChecksResponse",
    "CheckSummaryModel",
    "ContrastPreset",
    "CreateExportRequest",
    "CreateProjectRequest",
    "ExportArtifactModel",
    "ExportKind",
    "FindingModel",
    "GenerateAcceptedResponse",
    "GenerateProjectRequest",
    "GeneratedItem",
    "JobModel",
    "JobStatus",
    "PatchRevisionRequest",
    "ProjectModel",
    "ProjectStatus",
    "ReviewFindingRequest",
    "RevisionModel",
    "SourceKind",
    "SourceModel",
    "UpdateSourceBlocksRequest",
    "default_support_preferences",
]

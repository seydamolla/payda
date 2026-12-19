from datetime import datetime
from typing import Literal, Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Supports(Input):
    short_sentences: bool = False
    wide_spacing: bool = False
    step_by_step: bool = False
    hints: bool = False
    glossary: bool = False
    second_language: bool = False


class Preferences(Input):
    standard: Supports = Field(default_factory=Supports)
    supported: Supports = Field(default_factory=lambda: Supports(step_by_step=True))


class ProjectFields(Input):
    subject: str = Field(min_length=1, max_length=160, examples=["Coğrafya"])
    grade_level: int = Field(ge=1, le=12, strict=True, examples=[7])
    output_language: Literal["tr", "en", "de", "fr", "ar"]
    estimated_minutes: int = Field(ge=5, le=180, strict=True, examples=[20])
    question_count: int = Field(ge=1, le=40, strict=True, examples=[3])
    learning_goal: str = Field(default="", max_length=2000)
    support_preferences: Preferences = Field(default_factory=Preferences)


class CreateProject(ProjectFields):
    base_rev: int = Field(ge=0, le=0, strict=True, examples=[0])


class Mutation(Input):
    base_rev: int = Field(ge=0, le=2**63 - 2, strict=True)


class AddText(Mutation):
    kind: Literal["text"]
    text: str = Field(min_length=1, max_length=50000)


class BlockEdit(Input):
    id: UUID
    text: str = Field(min_length=1, max_length=50000)
    order: int = Field(ge=0, strict=True)
    included: bool = Field(strict=True)
    teacher_confirmed: bool = Field(strict=True)


class Block(BlockEdit):
    source_id: UUID


class EditSource(Mutation):
    blocks: list[BlockEdit] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_blocks(self):
        for key in ("id", "order"):
            if len({getattr(b, key) for b in self.blocks}) != len(self.blocks):
                raise ValueError("Bloklar ve sıra numaraları benzersiz olmalı.")
        if sum(len(b.text) for b in self.blocks) > 50000:
            raise ValueError("Kaynak en fazla 50.000 karakter olabilir.")
        return self


class Source(Input):
    id: UUID
    project_id: UUID
    kind: Literal["text"]
    blocks: list[Block]
    created_at: datetime


PlanText = Annotated[str, Field(min_length=1, max_length=180)]


class PlanOptions(Input):
    skill: str | None = Field(None, min_length=1, max_length=240)
    concepts: list[PlanText] = Field(default_factory=list, max_length=12)
    protected_facts: list[PlanText] = Field(default_factory=list, max_length=12)


class PedagogicalPlan(PlanOptions):
    learning_goal: str
    source_numbers: list[str]


class Generate(Mutation):
    plan: PlanOptions | None = None
    learning_goal: str = Field(min_length=1, max_length=2000)
    support_preferences: Preferences
    regenerate_item_id: UUID | None = None
    variant_kind: Literal["standard", "supported"] | None = None


class Accepted(Input):
    job_id: UUID
    status: Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]


class Job(Input):
    id: UUID
    project_id: UUID
    status: Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
    progress_percent: int
    attempts: int
    stage_message: str
    error_message: str | None = None
    result_rev: int | None = None
    created_at: datetime
    updated_at: datetime


class SourceRef(Input):
    source_id: UUID
    block_id: UUID
    excerpt: str


class Item(Input):
    family_id: UUID | None = None
    id: UUID
    order: int
    prompt: str
    teacher_answer: str
    source_refs: list[SourceRef]
    choices: list[str] | None = None
    is_locked: bool


class Variant(Input):
    id: UUID
    kind: Literal["standard", "supported"]
    label: str
    supports: Supports
    items: list[Item]
    estimated_pages: int


class Finding(Input):
    id: UUID
    code: str
    severity: str
    message: str
    status: str
    review_rationale: str | None = None
    reviewed_at: datetime | None = None
    item_id: UUID | None = None
    variant_kind: Literal["standard", "supported"] | None = None


class Checks(Input):
    passed_count: int
    failed_count: int
    pending_teacher_review_count: int
    last_run_at: datetime


class Revision(Input):
    pedagogical_plan: PedagogicalPlan | None = None
    rev: int
    learning_goal: str
    updated_at: datetime
    variants: list[Variant]
    findings: list[Finding]
    checks: Checks


class Project(ProjectFields):
    id: UUID
    rev: int
    status: Literal["DRAFT", "SOURCES_READY", "GENERATING", "IN_REVIEW", "APPROVED"]
    approved_rev: int | None = None
    approved_at: datetime | None = None
    current_revision: Revision | None = None
    sources: list[Source]
    created_at: datetime
    updated_at: datetime


class Problem(BaseModel):
    type: str
    status: int
    title: str
    detail: str
    instance: str
    current_rev: int | None = None


class EditRevision(Mutation):
    learning_goal: str | None = Field(None, min_length=1, max_length=2000)
    variant_kind: Literal["standard", "supported"] | None = None
    item_id: UUID | None = None
    prompt: str | None = Field(None, min_length=3, max_length=600)
    teacher_answer: str | None = Field(None, min_length=1, max_length=2500)
    choices: list[str] | None = Field(None, max_length=12)
    is_locked: bool | None = Field(None, strict=True)


class Decision(Mutation):
    status: Literal["RESOLVED", "ACKNOWLEDGED"]
    rationale: str = Field(min_length=1, max_length=1500)


class Report(Input):
    rev: int
    findings: list[Finding]
    checks: Checks

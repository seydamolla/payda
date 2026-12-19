from datetime import datetime
from typing import Literal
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


class Project(ProjectFields):
    id: UUID
    rev: int
    status: Literal["DRAFT", "SOURCES_READY"]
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

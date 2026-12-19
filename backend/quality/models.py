from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Id = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
PLAIN = r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+$"
Text = Annotated[str, StringConstraints(min_length=1, max_length=1000, pattern=PLAIN)]
Paragraph = Annotated[str, StringConstraints(min_length=1, max_length=12000, pattern=PLAIN)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Question(Model):
    id: Id
    prompt: Text
    source_id: Id
    skill: Text
    hint: Text | None = None
    kind: Literal["short", "open"] = "short"


class Activity(Model):
    title: str = Field(min_length=1, max_length=120, pattern=PLAIN)
    subject: str = Field(min_length=1, max_length=80, pattern=PLAIN)
    instruction: Text
    adapted_text: Paragraph
    questions: list[Question] = Field(min_length=1, max_length=30)
    answers: dict[Id, Text] = Field(max_length=30)


class Context(Model):
    sources: dict[Id, Paragraph] = Field(min_length=1, max_length=20)
    goal: Text
    concepts: list[Text] = Field(default_factory=list, max_length=50)
    protected: list[Text] = Field(default_factory=list, max_length=50)
    language: Text = "tr"
    genre: Text = "prose"
    supports: list[Literal["short_sentences", "wide_spacing", "steps", "visual", "language"]] = Field(default_factory=list, max_length=5)

from dataclasses import asdict, dataclass
from typing import Literal


@dataclass(frozen=True)
class Issue:
    severity: Literal["BLOCKED", "REVIEW"]
    code: str
    path: str
    message: str
    suggestion: str
    source: str = ""
    actual: str = ""
    source_id: str = ""
    question_id: str = ""
    expected: str = ""
    source_line: int | None = None


@dataclass
class Report:
    issues: list[Issue]
    readability: dict

    @property
    def status(self):
        if any(i.severity == "BLOCKED" for i in self.issues):
            return "BLOCKED"
        return "REVIEW" if self.issues else "READY"

    def feedback(self):
        return [asdict(i) for i in self.issues]

    def to_dict(self):
        return {"version": "1", "status": self.status, "issues": self.feedback(),
                "readability": self.readability}

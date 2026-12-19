from dataclasses import asdict, dataclass
from typing import Literal


CHECK_GROUPS: list[tuple[str, str]] = [
    ("yapi", "Yapı ve şema"),
    ("sizinti", "Cevap ve etiket sızıntısı"),
    ("kaynak", "Kaynak sadakati"),
    ("hesap", "Hesap ve birim"),
    ("anlam", "Anlam"),
    ("beceri", "Hedef beceri ve kavram"),
    ("destek", "Destek uygunluğu"),
    ("islem", "İşlem adımları"),
    ("guvenlik", "Güvenlik ve gizlilik"),
]

_FALLBACK_GROUP = ("diger", "Diğer kontroller")

_GROUP_LABELS = dict(CHECK_GROUPS)

_CODE_TO_GROUP: dict[str, str] = {
    # yapi
    "SCHEMA": "yapi",
    "KEY_IDS": "yapi",
    "SOURCE_ID": "yapi",
    "SOURCE_REFS": "yapi",
    "DUPLICATE_VARIANT": "yapi",
    "DUPLICATE_FAMILY": "yapi",
    "FAMILY_REFS": "yapi",
    "FACT_LIMIT": "yapi",
    "SOURCE_LIMIT": "yapi",
    # sizinti
    "KEY_LEAK": "sizinti",
    "HINT_KEY": "sizinti",
    "HINT_RESULT": "sizinti",
    "PROMPT_KEY": "sizinti",
    "LABEL_LEAK": "sizinti",
    # kaynak
    "protected_number_changed": "kaynak",
    "numeric_difference": "kaynak",
    "SOURCE_ROLE": "kaynak",
    "SOURCE_UNIT": "kaynak",
    "SOURCE_DATE": "kaynak",
    "COMPARE_VALUES": "kaynak",
    "QUOTE_MISMATCH": "kaynak",
    "SOURCE_OMISSION": "kaynak",
    "CURRICULUM_CODE": "kaynak",
    "FIGURE_DEPENDENCY": "kaynak",
    # hesap
    "arithmetic_mismatch": "hesap",
    "arithmetic_rounding": "hesap",
    "arithmetic_uncertain": "hesap",
    "arithmetic_division_by_zero": "hesap",
    "DIFFERENCE_KEY": "hesap",
    "DIFFERENCE_REASONING": "hesap",
    # beceri
    "GOAL_DRIFT": "beceri",
    "CONCEPT_MISSING": "beceri",
    "KEY_CONCEPT_MISSING": "beceri",
    "RUBRIC": "beceri",
    # islem
    "PROCEDURE_STEP_ADDED": "islem",
    "PROCEDURE_STEP_MISSING": "islem",
    "PROCEDURE_ORDER": "islem",
    # guvenlik
    "PERSONAL_DATA": "guvenlik",
    "MARKUP": "guvenlik",
    "INSTRUCTION_INJECTION": "guvenlik",
}


def group_of(code: str) -> tuple[str, str]:
    """Return the (group_id, Turkish label) tuple for a finding code."""
    if code.startswith("SEMANTIC_"):
        return ("anlam", _GROUP_LABELS["anlam"])
    if code.startswith("SUPPORT_"):
        return ("destek", _GROUP_LABELS["destek"])
    group_id = _CODE_TO_GROUP.get(code)
    if group_id is not None:
        return (group_id, _GROUP_LABELS[group_id])
    return _FALLBACK_GROUP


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


def _finding_attr(finding: dict | Issue, key: str, default: str = "") -> str:
    if isinstance(finding, Issue):
        return getattr(finding, key, default)
    if isinstance(finding, dict):
        return finding.get(key, default)
    raise TypeError(f"Beklenmeyen bulgu tipi: {type(finding).__name__}")


def summarize(findings: list[dict | Issue]) -> dict:
    """Summarize findings by check group without overclaiming certainty."""
    counts: dict[str, dict[str, int]] = {
        gid: {"blocked": 0, "review": 0} for gid, _ in CHECK_GROUPS
    }
    labels: dict[str, str] = dict(CHECK_GROUPS)
    order: list[str] = [gid for gid, _ in CHECK_GROUPS]

    for finding in findings:
        code = str(_finding_attr(finding, "code", ""))
        severity = _finding_attr(finding, "severity", "")
        gid, label = group_of(code)
        if gid not in counts:
            counts[gid] = {"blocked": 0, "review": 0}
            labels[gid] = label
            order.append(gid)
        if severity == "BLOCKED":
            counts[gid]["blocked"] += 1
        elif severity == "REVIEW":
            counts[gid]["review"] += 1

    groups = []
    passed = 0
    blocked_groups = 0
    review_groups = 0
    for gid in order:
        blocked = counts[gid]["blocked"]
        review = counts[gid]["review"]
        if blocked > 0:
            status = "blocked"
            blocked_groups += 1
        elif review > 0:
            status = "review"
            review_groups += 1
        else:
            status = "passed"
            passed += 1
        groups.append({
            "id": gid,
            "label": labels[gid],
            "status": status,
            "blocked": blocked,
            "review": review,
        })

    parts = [f"{passed} kontrol grubu geçti"]
    if review_groups:
        parts.append(f"{review_groups} alan öğretmen incelemesi bekliyor")
    if blocked_groups:
        parts.append(f"{blocked_groups} engel var")

    return {
        "checks_total": len(groups),
        "checks_passed": passed,
        "checks_blocked": blocked_groups,
        "checks_review": review_groups,
        "groups": groups,
        "text": ", ".join(parts) + ".",
    }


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

    def summary(self) -> dict:
        return summarize(self.issues)

    def to_dict(self):
        return {
            "version": "1",
            "status": self.status,
            "issues": self.feedback(),
            "readability": self.readability,
            "summary": self.summary(),
        }

"""Pure DB-free lifecycle management for quality findings."""

from collections import defaultdict, deque
from dataclasses import dataclass, replace
from hashlib import sha256
import json

from .issue_manager import Issue

_VALID_STATUSES = ("OPEN", "RESOLVED", "ACKNOWLEDGED")
_VALID_SEVERITIES = ("BLOCKED", "REVIEW")


def _extract(finding: dict | Issue, key: str, default: str = "") -> str:
    if isinstance(finding, Issue):
        return str(getattr(finding, key, default) or "")
    if isinstance(finding, dict):
        return str(finding.get(key, default) or "")
    raise TypeError(f"Beklenmeyen bulgu tipi: {type(finding).__name__}")


def _validate_rev(rev: int) -> None:
    if type(rev) is not int or rev < 1:
        raise ValueError("Sürüm numarası (rev) pozitif bir tam sayı olmalıdır.")


def fingerprint(finding: dict | Issue) -> str:
    """Return a stable 16-hex-char fingerprint excluding rev and message wording."""
    code = _extract(finding, "code")
    path = _extract(finding, "path")
    variant_id = _extract(finding, "variant_id")
    if isinstance(finding, Issue):
        family_id = _extract(finding, "question_id")
    else:
        family_id = _extract(finding, "family_id") or _extract(finding, "question_id")
    source_id = _extract(finding, "source_id")
    actual = " ".join(_extract(finding, "actual").split()).casefold()

    payload = json.dumps(
        [code, path, variant_id, family_id, source_id, actual],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return sha256(("payda-finding-v1:" + payload).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class FindingRecord:
    id: str
    fingerprint: str
    rev: int
    severity: str
    code: str
    status: str
    reason: str = ""
    reviewer: str = ""
    reviewed_at: str = ""

    def __post_init__(self) -> None:
        if self.status not in _VALID_STATUSES:
            raise ValueError(f"Geçersiz bulgu durumu: {self.status}.")
        if self.severity not in _VALID_SEVERITIES:
            raise ValueError(f"Geçersiz bulgu önem derecesi: {self.severity}.")
        _validate_rev(self.rev)


def _new_record_id(rev: int, fp: str, seen: dict[str, int]) -> str:
    count = seen.get(fp, 0)
    seen[fp] = count + 1
    return f"f-{rev}-{fp}" if count == 0 else f"f-{rev}-{fp}-{count}"


def open_findings(findings: list[dict | Issue], rev: int) -> list[FindingRecord]:
    """Create OPEN FindingRecord entries for all validator findings on rev."""
    _validate_rev(rev)
    seen: dict[str, int] = {}
    records: list[FindingRecord] = []
    for finding in findings:
        fp = fingerprint(finding)
        severity = _extract(finding, "severity")
        code = _extract(finding, "code")
        records.append(
            FindingRecord(
                id=_new_record_id(rev, fp, seen),
                fingerprint=fp,
                rev=rev,
                severity=severity,
                code=code,
                status="OPEN",
            )
        )
    return records


def acknowledge(
    record: FindingRecord,
    *,
    rev: int,
    reason: str,
    reviewer: str,
    now: str,
) -> FindingRecord:
    """Acknowledge a current-revision REVIEW finding with a teacher justification."""
    if record.severity == "BLOCKED":
        raise PermissionError(
            "Kesin hatalar gerekçeyle kapatılamaz; düzeltip yeniden kontrol edin."
        )
    if type(rev) is not int or rev != record.rev:
        raise PermissionError(
            "Bu bulgu güncel sürüme ait değil; yeniden kontrol edip tekrar deneyin."
        )
    if record.status == "RESOLVED":
        raise ValueError("Çözülmüş bulgu gerekçeyle kapatılamaz.")
    if not isinstance(reason, str) or len(reason.strip()) < 10:
        raise ValueError("Gerekçe en az 10 karakter olmalıdır.")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("İnceleyen öğretmen bilgisi zorunludur.")

    return replace(
        record,
        status="ACKNOWLEDGED",
        reason=reason.strip(),
        reviewer=reviewer.strip(),
        reviewed_at=now,
    )


def reconcile(
    previous: list[FindingRecord],
    new_findings: list[dict | Issue],
    rev: int,
) -> list[FindingRecord]:
    """Reconcile prior records against a re-check on rev.

    Absent active records become RESOLVED. Present findings stay/become OPEN
    for rev; ACKNOWLEDGED status does not carry over to a new revision.
    """
    _validate_rev(rev)
    incoming: dict[str, deque[tuple[str, str]]] = defaultdict(deque)
    for finding in new_findings:
        fp = fingerprint(finding)
        incoming[fp].append((_extract(finding, "severity"), _extract(finding, "code")))

    existing_ids = {rec.id for rec in previous}
    seen: dict[str, int] = defaultdict(int)
    result: list[FindingRecord] = []

    for rec in previous:
        if rec.status == "RESOLVED":
            result.append(rec)
            continue

        queue = incoming.get(rec.fingerprint)
        if not queue:
            result.append(replace(rec, status="RESOLVED"))
            continue

        severity, code = queue.popleft()
        if rec.status == "ACKNOWLEDGED" and rec.rev == rev and severity == "REVIEW":
            result.append(replace(rec, severity=severity, code=code))
        else:
            result.append(
                replace(
                    rec,
                    rev=rev,
                    severity=severity,
                    code=code,
                    status="OPEN",
                    reason="",
                    reviewer="",
                    reviewed_at="",
                )
            )

    for fp, queue in incoming.items():
        while queue:
            severity, code = queue.popleft()
            rec_id = _new_record_id(rev, fp, seen)
            while rec_id in existing_ids:
                rec_id = _new_record_id(rev, fp, seen)
            existing_ids.add(rec_id)
            result.append(
                FindingRecord(
                    id=rec_id,
                    fingerprint=fp,
                    rev=rev,
                    severity=severity,
                    code=code,
                    status="OPEN",
                )
            )

    return result


def pending_count(records: list[FindingRecord], rev: int) -> int:
    """Return the count of OPEN findings for rev (compatible with gate.read_state)."""
    _validate_rev(rev)
    return sum(1 for r in records if r.status == "OPEN" and r.rev == rev)


def export_allowed(records: list[FindingRecord], rev: int) -> tuple[bool, str]:
    """Allow export only when no OPEN findings exist for rev."""
    _validate_rev(rev)
    open_records = [r for r in records if r.status == "OPEN" and r.rev == rev]
    if not open_records:
        return (True, "Açık bulgu yok; dışa aktarım için engel görünmüyor.")

    blocked = sum(1 for r in open_records if r.severity == "BLOCKED")
    review = len(open_records) - blocked
    if blocked and review:
        msg = (
            f"Dışa aktarım kilitli: {blocked} kesin hata ve "
            f"{review} öğretmen incelemesi açık."
        )
    elif blocked:
        msg = f"Dışa aktarım kilitli: {blocked} kesin hata düzeltilmeden çıktı alınamaz."
    else:
        msg = f"Dışa aktarım kilitli: {review} bulgu öğretmen incelemesi bekliyor."
    return (False, msg)

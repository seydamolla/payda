from dataclasses import FrozenInstanceError
import pytest

from backend.quality.findings import (
    FindingRecord,
    acknowledge,
    export_allowed,
    fingerprint,
    open_findings,
    pending_count,
    reconcile,
)
from backend.quality.issue_manager import Issue


SAMPLE_REVIEW = {
    "severity": "REVIEW",
    "code": "SUPPORT_STEPS",
    "path": "variants.guided.instruction",
    "variant_id": "guided",
    "family_id": "",
    "source_id": "B1",
    "actual": "Soruları  yanıtla.",
    "message": "İlk mesaj.",
    "rev": 1,
}

SAMPLE_BLOCKED = {
    "severity": "BLOCKED",
    "code": "protected_number_changed",
    "path": "variants.guided.adapted_text",
    "variant_id": "guided",
    "family_id": "q1",
    "source_id": "B1",
    "actual": "54",
    "message": "Sayı değişmiş.",
    "rev": 1,
}


def test_fingerprint_ignores_rev_and_message_and_normalizes_actual():
    fp1 = fingerprint(SAMPLE_REVIEW)
    other = SAMPLE_REVIEW | {
        "rev": 9,
        "message": "Tamamen farklı açıklama metni.",
        "actual": "  soruları yanıtla.  ",
    }
    fp2 = fingerprint(other)
    assert len(fp1) == 16
    assert all(ch in "0123456789abcdef" for ch in fp1)
    assert fp1 == fp2


def test_fingerprint_changes_on_identity_fields():
    base = fingerprint(SAMPLE_BLOCKED)
    for key, val in [
        ("code", "SOURCE_ROLE"),
        ("path", "variants.standard.adapted_text"),
        ("variant_id", "standard"),
        ("family_id", "q2"),
        ("source_id", "B2"),
        ("actual", "55"),
    ]:
        assert fingerprint(SAMPLE_BLOCKED | {key: val}) != base, key


def test_fingerprint_supports_issue_object():
    issue = Issue("BLOCKED", "KEY_LEAK", "hint", "Sızıntı", "Düzelt", actual="7", source_id="s1", question_id="q1")
    fp = fingerprint(issue)
    assert len(fp) == 16
    as_dict = {
        "severity": "BLOCKED",
        "code": "KEY_LEAK",
        "path": "hint",
        "variant_id": "",
        "family_id": "q1",
        "source_id": "s1",
        "actual": "7",
    }
    assert fp == fingerprint(as_dict)


def test_finding_record_is_frozen():
    rec = open_findings([SAMPLE_REVIEW], rev=1)[0]
    assert isinstance(rec, FindingRecord)
    assert rec.status == "OPEN"
    assert rec.rev == 1
    with pytest.raises(FrozenInstanceError):
        rec.status = "ACKNOWLEDGED"


def test_open_findings_unique_ids_even_for_duplicates():
    records = open_findings([SAMPLE_REVIEW, dict(SAMPLE_REVIEW)], rev=2)
    assert len(records) == 2
    assert records[0].id != records[1].id
    assert all(r.rev == 2 and r.status == "OPEN" for r in records)


def test_acknowledge_review_succeeds():
    rec = open_findings([SAMPLE_REVIEW], rev=3)[0]
    acked = acknowledge(
        rec,
        rev=3,
        reason="Bu etkinlikte sözlü adım anlatımı kullanılacak.",
        reviewer="Ayşe Öğretmen",
        now="2026-12-19T13:50:00Z",
    )
    assert acked.status == "ACKNOWLEDGED"
    assert acked.rev == 3
    assert acked.reason == "Bu etkinlikte sözlü adım anlatımı kullanılacak."
    assert acked.reviewer == "Ayşe Öğretmen"
    assert acked.reviewed_at == "2026-12-19T13:50:00Z"
    assert rec.status == "OPEN"


def test_acknowledge_rejects_blocked_with_exact_message():
    rec = open_findings([SAMPLE_BLOCKED], rev=1)[0]
    with pytest.raises(PermissionError, match="Kesin hatalar gerekçeyle kapatılamaz; düzeltip yeniden kontrol edin."):
        acknowledge(rec, rev=1, reason="Yeterince uzun bir gerekçe.", reviewer="Ali", now="2026-12-19T13:50:00Z")


def test_acknowledge_rejects_stale_rev():
    rec = open_findings([SAMPLE_REVIEW], rev=1)[0]
    with pytest.raises(PermissionError):
        acknowledge(rec, rev=2, reason="Yeterince uzun bir gerekçe.", reviewer="Ali", now="2026-12-19T13:50:00Z")


@pytest.mark.parametrize("reason", ["", "   ", "kısa", "123456789", "  123456789  "])
def test_acknowledge_rejects_short_reason(reason):
    rec = open_findings([SAMPLE_REVIEW], rev=1)[0]
    with pytest.raises(ValueError):
        acknowledge(rec, rev=1, reason=reason, reviewer="Ali", now="2026-12-19T13:50:00Z")


@pytest.mark.parametrize("reviewer", ["", "   "])
def test_acknowledge_rejects_empty_reviewer(reviewer):
    rec = open_findings([SAMPLE_REVIEW], rev=1)[0]
    with pytest.raises(ValueError):
        acknowledge(rec, rev=1, reason="Bu gerekçe on karakterden uzun.", reviewer=reviewer, now="2026-12-19T13:50:00Z")


def test_reconcile_resolves_absent_and_drops_old_ack_on_new_rev():
    r_review, r_blocked = open_findings([SAMPLE_REVIEW, SAMPLE_BLOCKED], rev=1)
    r_review_ack = acknowledge(
        r_review,
        rev=1,
        reason="Sınıf içi yönerge yeterli görüldü.",
        reviewer="Ayşe",
        now="2026-12-19T13:45:00Z",
    )
    new_finding = SAMPLE_REVIEW | {"rev": 2, "message": "Güncel mesaj"}
    brand_new = {
        "severity": "REVIEW",
        "code": "GOAL_DRIFT",
        "path": "variants.standard.items.q1.prompt",
        "variant_id": "standard",
        "family_id": "q1",
        "source_id": "B1",
        "actual": "Farklı",
        "rev": 2,
    }

    updated = reconcile([r_review_ack, r_blocked], [new_finding, brand_new], rev=2)
    by_code = {r.code: r for r in updated}

    assert by_code["protected_number_changed"].status == "RESOLVED"
    assert by_code["SUPPORT_STEPS"].status == "OPEN"
    assert by_code["SUPPORT_STEPS"].rev == 2
    assert by_code["SUPPORT_STEPS"].reason == ""
    assert by_code["SUPPORT_STEPS"].reviewer == ""
    assert by_code["GOAL_DRIFT"].status == "OPEN"
    assert by_code["GOAL_DRIFT"].rev == 2


def test_reconcile_same_rev_keeps_current_review_ack_unless_blocked():
    rec = open_findings([SAMPLE_REVIEW], rev=2)[0]
    acked = acknowledge(
        rec,
        rev=2,
        reason="Bu sürümde öğretmen kabul etti.",
        reviewer="Ayşe",
        now="2026-12-19T13:55:00Z",
    )
    kept = reconcile([acked], [SAMPLE_REVIEW | {"rev": 2}], rev=2)
    assert kept[0].status == "ACKNOWLEDGED"

    escalated = reconcile([acked], [SAMPLE_REVIEW | {"rev": 2, "severity": "BLOCKED"}], rev=2)
    assert escalated[0].status == "OPEN"
    assert escalated[0].severity == "BLOCKED"


def test_export_allowed_and_pending_count():
    r1, r2 = open_findings([SAMPLE_REVIEW, SAMPLE_BLOCKED], rev=2)
    assert pending_count([r1, r2], rev=2) == 2
    allowed, msg = export_allowed([r1, r2], rev=2)
    assert allowed is False
    assert msg

    # Older rev open records do not block rev=3
    assert pending_count([r1, r2], rev=3) == 0
    allowed_3, _ = export_allowed([r1, r2], rev=3)
    assert allowed_3 is True

    # After resolving blocked and acknowledging review, rev=2 allowed
    r1_ack = acknowledge(r1, rev=2, reason="Uygun görüldü ve not alındı.", reviewer="Ayşe", now="2026-12-19T14:00:00Z")
    final = reconcile([r1_ack, r2], [SAMPLE_REVIEW | {"rev": 2}], rev=2)
    assert pending_count(final, rev=2) == 0
    allowed_after, _ = export_allowed(final, rev=2)
    assert allowed_after is True


def test_pending_count_and_export_allowed_reject_invalid_rev():
    import pytest
    for bad_rev in (0, -1, True):
        with pytest.raises(ValueError):
            pending_count([], bad_rev)
        with pytest.raises(ValueError):
            export_allowed([], bad_rev)

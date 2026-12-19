from copy import deepcopy
import pytest

from backend.quality.adapter import validate_variants
from backend.quality.repair import apply_repair, repair_request


CTX = {
    "sources": {
        "B1": "İlk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi.",
        "B2": "Kütüphane cuma günü 16:00'da kapanır.",
        "B3": "Üçüncü hafta 99 kitap iade edildi.",
    },
    "goal": "İki miktarı karşılaştır ve farkı açıkla.",
    "protected": ["32", "45", "99"],
}

JOB = {
    "job_id": "j8",
    "status": "REVIEW",
    "rev": 4,
    "variants": [
        {
            "id": "standard",
            "items": [
                {
                    "family_id": "q1",
                    "source_refs": ["B1"],
                    "prompt": "Hangi hafta daha fazla? Farkı bul ve açıkla.",
                }
            ],
        },
        {
            "id": "guided",
            "items": [
                {
                    "family_id": "q1",
                    "source_refs": ["B1"],
                    "prompt": "Sayıları yaz. Büyük olanı seç. Farkı açıkla.",
                }
            ],
        },
    ],
    "findings": [],
    "teacher_keys": {"q1": "İkinci hafta, 13 kitap fazla."},
}


def test_repair_request_returns_none_when_no_blocked():
    result = validate_variants(JOB, CTX)
    assert result["status"] == "REVIEW"
    assert repair_request(result, JOB, CTX) is None


def test_library_45_to_54_prompt_end_to_end():
    job = deepcopy(JOB)
    job["variants"][1]["items"][0]["prompt"] = "İkinci hafta 54 kitap. Aradaki farkı açıkla."
    result = validate_variants(job, CTX)
    assert result["status"] == "BLOCKED"

    req = repair_request(result, job, CTX, attempt=0)
    assert req is not None
    assert req["action"] == "regenerate"
    assert req["attempt"] == 0
    assert req["regeneration"] == 1
    assert req["max_attempts"] == 2
    assert "job" not in req
    assert "variants" not in req

    # Only guided/q1 targeted; standard/q1 stays untouched
    assert [(t["variant_id"], t["family_id"]) for t in req["targets"]] == [("guided", "q1")]
    assert req["keep_unchanged"] == [{"variant_id": "standard", "family_id": "q1"}]

    # Only B1 included (never B2 or B3) and only relevant protected values
    assert req["source_blocks"] == {"B1": CTX["sources"]["B1"]}
    assert "32" in req["protected_values"]
    assert "45" in req["protected_values"]
    assert "99" not in req["protected_values"]
    assert req["rules"] and all(isinstance(r, str) for r in req["rules"])

    # Rejects editing non-target standard/q1
    with pytest.raises(ValueError):
        apply_repair(
            job,
            {"items": [{"variant_id": "standard", "family_id": "q1", "prompt": "Değişti"}]},
            req,
        )

    # Attempt 1 -> regeneration 2
    req2 = repair_request(result, job, CTX, attempt=1)
    assert req2["action"] == "regenerate"
    assert req2["attempt"] == 1
    assert req2["regeneration"] == 2

    # 3rd attempt (attempt >= 2) -> teacher_edit
    stop = repair_request(result, job, CTX, attempt=2)
    assert stop["action"] == "teacher_edit"
    assert stop["export_locked"] is True
    assert stop["reason"]
    assert stop["findings"]
    assert all(f["severity"] == "BLOCKED" for f in stop["findings"])

    # Valid patch fixes guided/q1 without mutating input job or changing rev
    original_copy = deepcopy(job)
    fixed = apply_repair(
        job,
        {"items": [{"variant_id": "guided", "family_id": "q1", "prompt": "İkinci hafta 45 kitap. Aradaki farkı açıkla."}]},
        req,
    )
    assert job == original_copy
    assert fixed["rev"] == 4
    assert fixed["variants"][0] == job["variants"][0]
    rechecked = validate_variants(fixed, CTX)
    assert rechecked["status"] == "REVIEW"
    assert repair_request(rechecked, fixed, CTX) is None


def test_library_45_to_54_adapted_text_end_to_end():
    ctx_single = {
        "sources": {"B1": CTX["sources"]["B1"]},
        "goal": CTX["goal"],
        "protected": ["32", "45"],
    }
    job = deepcopy(JOB)
    job["variants"][1]["adapted_text"] = ctx_single["sources"]["B1"].replace("45", "54")
    result = validate_variants(job, ctx_single)
    assert result["status"] == "BLOCKED"

    req = repair_request(result, job, ctx_single)
    assert req["action"] == "regenerate"
    assert [(t["variant_id"], t["family_id"]) for t in req["targets"]] == [("guided", "q1")]
    assert req["keep_unchanged"] == [{"variant_id": "standard", "family_id": "q1"}]
    assert req["source_blocks"] == {"B1": ctx_single["sources"]["B1"]}
    assert req["variant_targets"][0]["variant_id"] == "guided"
    assert "adapted_text" in req["variant_targets"][0]["fields"]

    fixed = apply_repair(
        job,
        {"variants": [{"id": "guided", "adapted_text": ctx_single["sources"]["B1"]}]},
        req,
    )
    assert fixed["rev"] == 4
    rechecked = validate_variants(fixed, ctx_single)
    assert rechecked["status"] == "REVIEW"


def test_protected_families_never_targeted():
    job = deepcopy(JOB)
    job["variants"][1]["items"][0]["prompt"] = "İkinci hafta 54 kitap. Aradaki farkı açıkla."
    result = validate_variants(job, CTX)

    req = repair_request(result, job, CTX, protected_families={"q1"})
    assert req["action"] == "teacher_edit"
    assert req["export_locked"] is True
    assert req["teacher_items"]
    assert req["findings"]


def test_teacher_key_and_variant_level_findings():
    job = deepcopy(JOB)
    job["teacher_keys"]["q1"] = "İkinci hafta, 14 kitap fazla."
    job["variants"][1]["instruction"] = "Cevap: 13"
    result = validate_variants(job, CTX)
    assert result["status"] == "BLOCKED"

    req = repair_request(result, job, CTX)
    assert req["action"] == "regenerate"
    assert "q1" in req["teacher_keys"]
    assert req["teacher_keys"]["q1"]["current_key"] == "İkinci hafta, 14 kitap fazla."
    assert any(
        vt["variant_id"] == "guided" and "instruction" in vt["fields"]
        for vt in req["variant_targets"]
    )
    assert req["source_blocks"] == {"B1": CTX["sources"]["B1"]}

    fixed = apply_repair(
        job,
        {
            "teacher_keys": {"q1": "İkinci hafta, 13 kitap fazla."},
            "variants": [{"id": "guided", "instruction": "Soruları dikkatlice yanıtla."}],
        },
        req,
    )
    rechecked = validate_variants(fixed, CTX)
    assert rechecked["status"] == "REVIEW"


def test_variant_level_finding_with_empty_family_id():
    job = deepcopy(JOB)
    job["variants"][1]["instruction"] = "Cevap: 13"
    result = {
        "status": "BLOCKED",
        "findings": [
            {
                "severity": "BLOCKED",
                "code": "KEY_LEAK",
                "path": "variants.guided.instruction",
                "variant_id": "guided",
                "family_id": "",
                "source_refs": [],
                "message": "Yönergede cevap sızıntısı var.",
            }
        ],
    }
    req = repair_request(result, job, CTX)
    assert req["action"] == "regenerate"
    assert any(t["variant_id"] == "guided" and t["family_id"] == "" for t in req["targets"])
    assert req["source_blocks"] == {"B1": CTX["sources"]["B1"]}
    fixed = apply_repair(
        job,
        {"variants": [{"id": "guided", "instruction": "Soruları yanıtla."}]},
        req,
    )
    assert fixed["variants"][1]["instruction"] == "Soruları yanıtla."
    assert fixed["variants"][0] == job["variants"][0]


@pytest.mark.parametrize(
    "bad_patch",
    [
        {"items": [{"variant_id": "standard", "family_id": "q1", "prompt": "Yasak"}]},
        {"items": [{"variant_id": "guided", "family_id": "q1", "source_refs": ["B2"], "prompt": "Ok"}]},
        {"items": [{"variant_id": "guided", "family_id": "q2", "prompt": "Ok"}]},
        {"items": [{"variant_id": "guided", "family_id": "q1", "extra": "bilinmeyen"}]},
        {"status": "REVIEW"},
        {"findings": []},
        {"approved": True},
        {"can_export": True},
        {"rev": 5},
        {"unknown_top": 1},
        {"teacher_keys": {"q1": "Değiştirilemez"}},
        {"variants": [{"id": "guided", "adapted_text": "Hedef dışı alan"}]},
    ],
)
def test_apply_repair_rejects_invalid_patches(bad_patch):
    job = deepcopy(JOB)
    job["variants"][1]["items"][0]["prompt"] = "İkinci hafta 54 kitap. Aradaki farkı açıkla."
    result = validate_variants(job, CTX)
    req = repair_request(result, job, CTX)
    with pytest.raises(ValueError):
        apply_repair(job, bad_patch, req)

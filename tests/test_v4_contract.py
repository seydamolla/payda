from copy import deepcopy

import pytest


CTX = {
    "sources": {"B1": "İlk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi."},
    "goal": "İki miktarı karşılaştır ve farkı açıkla.",
    "protected": ["32", "45"],
}
JOB = {
    "job_id": "j8",
    "status": "REVIEW",
    "rev": 4,
    "variants": [
        {"id": "standard", "items": [{"family_id": "q1", "source_refs": ["B1"],
                                       "prompt": "Hangi hafta daha fazla? Farkı bul ve açıkla."}]},
        {"id": "guided", "items": [{"family_id": "q1", "source_refs": ["B1"],
                                     "prompt": "Sayıları yaz. Büyük olanı seç. Farkı açıkla."}]},
    ],
    "findings": [],
    "teacher_keys": {"q1": "İkinci hafta, 13 kitap fazla."},
}


@pytest.mark.parametrize("field,size", [("title",121),("subject",81)])
def test_display_limits(field, size):
    from backend.quality.adapter import validate_variants
    job = deepcopy(JOB)
    job["variants"][0][field] = "a" * size
    assert validate_variants(job, CTX)["status"] == "BLOCKED"


def test_standard_guided_roundtrip():
    from backend.quality.adapter import validate_variants

    result = validate_variants(JOB, CTX)
    assert result["status"] == "REVIEW"
    assert result["rev"] == 4
    assert result["job_id"] == "j8"
    assert result["variants"] == JOB["variants"]
    assert result["teacher_keys"] == {"q1": "İkinci hafta, 13 kitap fazla."}
    assert not any(issue["severity"] == "BLOCKED" for issue in result["findings"])


def test_multiple_refs_find_second_block_error():
    from backend.quality.adapter import validate_variants

    context = CTX | {"sources": {"B1": "İlk hafta 32 kitap ödünç verildi.",
                                 "B2": "İkinci hafta 45 kitap ödünç verildi.",
                                 "B3": "Üçüncü hafta 54 kitap ödünç verildi."}}
    job = deepcopy(JOB)
    for variant in job["variants"]:
        variant["items"][0]["source_refs"] = ["B1", "B2"]
    job["variants"][1]["items"][0]["prompt"] = "İkinci hafta 54 kitap. Aradaki farkı açıkla."

    result = validate_variants(job, context)
    assert result["variants"][1]["items"][0]["source_refs"] == ["B1", "B2"]
    assert result["status"] == "BLOCKED"
    issue = next(issue for issue in result["findings"] if issue["code"] == "SOURCE_ROLE")
    assert (issue["rev"], issue["variant_id"], issue["family_id"]) == (4, "guided", "q1")
    assert (issue["source_id"], issue["source_line"], issue["expected"]) == ("B2", 1, "45")
    assert issue["path"] == "variants.guided.items.q1.prompt"
    assert result["variants"][0] == job["variants"][0]
    assert not any(i["variant_id"] == "standard" and i["severity"] == "BLOCKED" for i in result["findings"])


def test_adapted_number_locates_affected_item():
    from backend.quality.adapter import validate_variants

    job = deepcopy(JOB)
    job["variants"][1]["adapted_text"] = CTX["sources"]["B1"].replace("45", "54")
    result = validate_variants(job, CTX)
    issue = next(i for i in result["findings"] if i["code"] == "protected_number_changed")
    assert result["status"] == "BLOCKED"
    assert (issue["variant_id"], issue["family_id"], issue["source_id"], issue["source_line"]) == (
        "guided", "q1", "B1", 1)
    assert issue["path"] == "variants.guided.adapted_text"
    assert "adapted" in result["readability"]["guided"]
    assert "adapted" not in result["readability"]["standard"]


@pytest.mark.parametrize("refs,source_words", [(["B1"], 1208), (["B1", "B2"], 2408)])
def test_question_only_large_sources_do_not_create_an_adapted_text(refs, source_words):
    from backend.quality.adapter import validate_variants

    context = CTX | {"sources": {"B1": CTX["sources"]["B1"] + " " + "metin " * 1200,
                                 "B2": "bilgi " * 1200},
                     "concepts": ["kitap"]}
    job = deepcopy(JOB)
    for variant in job["variants"]:
        variant["items"][0]["source_refs"] = refs

    result = validate_variants(job, context)
    assert result["status"] == "REVIEW"
    assert result["variants"] == job["variants"]
    for variant in result["variants"]:
        metrics = result["readability"][variant["id"]]
        assert metrics["source"]["words"] == source_words
        assert "adapted" not in metrics
    assert not any(i["code"] in {"SCHEMA", "CONCEPT_MISSING", "protected_number_changed"}
                   for i in result["findings"])


def test_multiple_refs_keep_global_instruction_leak():
    from backend.quality.adapter import validate_variants

    context = CTX | {"sources": {"B1": "İlk hafta 32 kitap ödünç verildi.",
                                 "B2": "İkinci hafta 45 kitap ödünç verildi."}}
    job = deepcopy(JOB)
    for variant in job["variants"]:
        variant["items"][0]["source_refs"] = ["B1", "B2"]
    job["variants"][1]["instruction"] = "Cevap: 13"

    result = validate_variants(job, context)
    assert any(i["severity"] == "BLOCKED" and i["code"] == "KEY_LEAK" and
               i["path"] == "variants.guided.instruction" for i in result["findings"])


def test_multiple_refs_validate_answer_using_both_blocks():
    from backend.quality.adapter import validate_variants

    context = CTX | {"sources": {"B1": "İlk hafta 32 kitap ödünç verildi.",
                                 "B2": "İkinci hafta 45 kitap ödünç verildi."}}
    job = deepcopy(JOB)
    for variant in job["variants"]:
        variant["items"][0]["source_refs"] = ["B1", "B2"]
    job["teacher_keys"]["q1"] = "İkinci hafta, 14 kitap fazla."

    result = validate_variants(job, context)
    assert result["status"] == "BLOCKED"
    errors = [i for i in result["findings"] if i["code"] == "DIFFERENCE_KEY"]
    assert {error["variant_id"] for error in errors} == {"standard", "guided"}
    assert all(error["family_id"] == "q1" and error["expected"] == "13" and
               error["source_refs"] == ["B1", "B2"] and error["source_id"] == "" for error in errors)


def test_source_line_does_not_match_number_substring():
    from backend.quality.adapter import validate_variants

    context = CTX | {"sources": {"B1": "İlk hafta 145 kitap ödünç verildi.",
                                 "B2": "İkinci hafta 45 kitap ödünç verildi."},
                     "protected": ["145", "45"]}
    job = deepcopy(JOB)
    job["teacher_keys"]["q1"] = "İlk hafta, 100 kitap fazla."
    for variant in job["variants"]:
        variant["items"][0]["source_refs"] = ["B1", "B2"]
    job["variants"][1]["adapted_text"] = "İlk hafta 145 kitap ödünç verildi. İkinci hafta 54 kitap ödünç verildi."

    result = validate_variants(job, context)
    issue = next(i for i in result["findings"] if i["code"] == "protected_number_changed")
    assert (issue["source_id"], issue["source_line"]) == ("B2", 1)


@pytest.mark.parametrize("change", ["no_rev", "bool_rev", "no_refs", "unknown_ref", "empty_refs",
                                    "duplicate_refs", "duplicate_family", "different_family",
                                    "different_refs", "missing_key", "wrong_variant", "extra_key",
                                    "approved", "nested_authority", "source_override", "fake_findings",
                                    "fake_status", "empty_prompt"])
def test_invalid_contract_blocks(change):
    from backend.quality.adapter import validate_variants

    job = deepcopy(JOB)
    context = CTX | {"sources": CTX["sources"] | {"B2": "Başka bir paragraf."}}
    guided = job["variants"][1]
    item = guided["items"][0]
    if change == "no_rev":
        del job["rev"]
    elif change == "bool_rev":
        job["rev"] = True
    elif change == "no_refs":
        del item["source_refs"]
    elif change == "unknown_ref":
        item["source_refs"].append("B9")
    elif change == "empty_refs":
        item["source_refs"] = []
    elif change == "duplicate_refs":
        item["source_refs"].append("B1")
    elif change == "duplicate_family":
        guided["items"].append(deepcopy(item))
    elif change == "different_family":
        item["family_id"] = "q2"
    elif change == "different_refs":
        item["source_refs"] = ["B2"]
    elif change == "missing_key":
        job["teacher_keys"] = {}
    elif change == "wrong_variant":
        guided["id"] = "standard"
    elif change == "extra_key":
        job["teacher_keys"]["q3"] = "Fazlalık"
    elif change == "approved":
        job["approved"] = True
    elif change == "nested_authority":
        item["can_export"] = True
    elif change == "source_override":
        guided["sources"] = {"B1": "İlk hafta 2 kitap."}
    elif change == "fake_findings":
        job["findings"] = [{"status": "RESOLVED"}]
    elif change == "fake_status":
        job["status"] = "APPROVED"
    elif change == "empty_prompt":
        item["prompt"] = "   "

    result = validate_variants(job, context)
    assert result["status"] == "BLOCKED"
    assert any(i["severity"] == "BLOCKED" and i["suggestion"] for i in result["findings"])
    assert "approved" not in result and "can_export" not in result


def test_revalidation_does_not_retain_supplied_status():
    from backend.quality.adapter import validate_variants

    result = validate_variants(JOB | {"status": "BLOCKED"}, CTX)
    assert result["status"] == "REVIEW"

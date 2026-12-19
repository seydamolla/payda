from backend.quality.issue_manager import CHECK_GROUPS, Issue, Report, group_of, summarize
from backend.quality.validator import validate


FORBIDDEN_CLAIMS = ("yüzde yüz", "kesin uygun", "hatasız")


def test_check_groups_order_and_labels():
    assert CHECK_GROUPS == [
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


def test_group_of_mappings():
    expected = {
        "SCHEMA": ("yapi", "Yapı ve şema"),
        "KEY_IDS": ("yapi", "Yapı ve şema"),
        "SOURCE_ID": ("yapi", "Yapı ve şema"),
        "SOURCE_REFS": ("yapi", "Yapı ve şema"),
        "DUPLICATE_VARIANT": ("yapi", "Yapı ve şema"),
        "DUPLICATE_FAMILY": ("yapi", "Yapı ve şema"),
        "FAMILY_REFS": ("yapi", "Yapı ve şema"),
        "FACT_LIMIT": ("yapi", "Yapı ve şema"),
        "SOURCE_LIMIT": ("yapi", "Yapı ve şema"),
        "KEY_LEAK": ("sizinti", "Cevap ve etiket sızıntısı"),
        "HINT_KEY": ("sizinti", "Cevap ve etiket sızıntısı"),
        "HINT_RESULT": ("sizinti", "Cevap ve etiket sızıntısı"),
        "PROMPT_KEY": ("sizinti", "Cevap ve etiket sızıntısı"),
        "LABEL_LEAK": ("sizinti", "Cevap ve etiket sızıntısı"),
        "protected_number_changed": ("kaynak", "Kaynak sadakati"),
        "numeric_difference": ("kaynak", "Kaynak sadakati"),
        "SOURCE_ROLE": ("kaynak", "Kaynak sadakati"),
        "SOURCE_UNIT": ("kaynak", "Kaynak sadakati"),
        "SOURCE_DATE": ("kaynak", "Kaynak sadakati"),
        "COMPARE_VALUES": ("kaynak", "Kaynak sadakati"),
        "QUOTE_MISMATCH": ("kaynak", "Kaynak sadakati"),
        "SOURCE_OMISSION": ("kaynak", "Kaynak sadakati"),
        "CURRICULUM_CODE": ("kaynak", "Kaynak sadakati"),
        "FIGURE_DEPENDENCY": ("kaynak", "Kaynak sadakati"),
        "arithmetic_mismatch": ("hesap", "Hesap ve birim"),
        "arithmetic_rounding": ("hesap", "Hesap ve birim"),
        "arithmetic_uncertain": ("hesap", "Hesap ve birim"),
        "arithmetic_division_by_zero": ("hesap", "Hesap ve birim"),
        "DIFFERENCE_KEY": ("hesap", "Hesap ve birim"),
        "DIFFERENCE_REASONING": ("hesap", "Hesap ve birim"),
        "SEMANTIC_NEGATION": ("anlam", "Anlam"),
        "SEMANTIC_RELATION": ("anlam", "Anlam"),
        "GOAL_DRIFT": ("beceri", "Hedef beceri ve kavram"),
        "CONCEPT_MISSING": ("beceri", "Hedef beceri ve kavram"),
        "KEY_CONCEPT_MISSING": ("beceri", "Hedef beceri ve kavram"),
        "RUBRIC": ("beceri", "Hedef beceri ve kavram"),
        "SUPPORT_STEPS": ("destek", "Destek uygunluğu"),
        "SUPPORT_READING": ("destek", "Destek uygunluğu"),
        "PROCEDURE_STEP_ADDED": ("islem", "İşlem adımları"),
        "PROCEDURE_STEP_MISSING": ("islem", "İşlem adımları"),
        "PROCEDURE_ORDER": ("islem", "İşlem adımları"),
        "PERSONAL_DATA": ("guvenlik", "Güvenlik ve gizlilik"),
        "MARKUP": ("guvenlik", "Güvenlik ve gizlilik"),
        "INSTRUCTION_INJECTION": ("guvenlik", "Güvenlik ve gizlilik"),
        "UNKNOWN_CODE_XYZ": ("diger", "Diğer kontroller"),
    }
    for code, target in expected.items():
        assert group_of(code) == target, code


def test_summarize_all_passed_has_no_forbidden_claims():
    summary = summarize([])
    assert summary["checks_total"] == 9
    assert summary["checks_passed"] == 9
    assert summary["checks_blocked"] == 0
    assert summary["checks_review"] == 0
    assert len(summary["groups"]) == 9
    assert all(g["status"] == "passed" and g["blocked"] == 0 and g["review"] == 0 for g in summary["groups"])
    lowered = summary["text"].casefold()
    for claim in FORBIDDEN_CLAIMS:
        assert claim not in lowered
    assert "9" in summary["text"]


def test_summarize_one_review_group():
    findings = [
        {"severity": "REVIEW", "code": "SUPPORT_STEPS", "path": "instruction", "message": "Adım eksik."},
    ]
    summary = summarize(findings)
    assert summary["checks_total"] == 9
    assert summary["checks_passed"] == 8
    assert summary["checks_review"] == 1
    assert summary["checks_blocked"] == 0
    assert summary["text"] == "8 kontrol grubu geçti, 1 alan öğretmen incelemesi bekliyor."
    destek = next(g for g in summary["groups"] if g["id"] == "destek")
    assert destek == {"id": "destek", "label": "Destek uygunluğu", "status": "review", "blocked": 0, "review": 1}


def test_summarize_blocked_and_review_same_and_different_groups():
    findings = [
        Issue("BLOCKED", "protected_number_changed", "adapted_text", "Sayı değişti.", "Düzelt."),
        Issue("REVIEW", "numeric_difference", "adapted_text", "Fark var.", "Kontrol et."),
        Issue("REVIEW", "SUPPORT_STEPS", "instruction", "Adım eksik.", "Adım ekle."),
        {"severity": "BLOCKED", "code": "CUSTOM_UNKNOWN", "path": "x", "message": "Bilinmeyen."},
    ]
    summary = summarize(findings)
    assert summary["checks_total"] == 10
    assert summary["checks_passed"] == 7
    assert summary["checks_review"] == 1
    assert summary["checks_blocked"] == 2
    kaynak = next(g for g in summary["groups"] if g["id"] == "kaynak")
    assert kaynak["status"] == "blocked"
    assert kaynak["blocked"] == 1
    assert kaynak["review"] == 1
    diger = next(g for g in summary["groups"] if g["id"] == "diger")
    assert diger["status"] == "blocked"
    assert diger["blocked"] == 1
    assert "7 kontrol grubu geçti" in summary["text"]
    assert "1 alan öğretmen incelemesi bekliyor" in summary["text"]
    assert "2 engel var" in summary["text"]
    lowered = summary["text"].casefold()
    for claim in FORBIDDEN_CLAIMS:
        assert claim not in lowered


def test_report_summary_and_to_dict_backward_compatible():
    ctx = {"sources": {"s1": "Ece 5 kg elma aldı."}, "goal": "Toplama", "protected": ["5 kg"]}
    data = {
        "subject": "Matematik",
        "title": "Pazar",
        "instruction": "Soruyu çöz.",
        "adapted_text": ctx["sources"]["s1"],
        "questions": [{"id": "q1", "source_id": "s1", "skill": "Toplama", "prompt": "5 + 2 = ?"}],
        "answers": {"q1": "7"},
    }
    report = validate(data, ctx)
    d = report.to_dict()
    assert d["version"] == "1"
    assert "status" in d
    assert "issues" in d
    assert "readability" in d
    assert "summary" in d
    assert d["summary"] == report.summary()
    assert isinstance(report, Report)
    assert d["summary"]["checks_total"] == 9
    assert (
        d["summary"]["checks_passed"]
        + d["summary"]["checks_blocked"]
        + d["summary"]["checks_review"]
        == d["summary"]["checks_total"]
    )

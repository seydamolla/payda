from copy import deepcopy
from io import BytesIO

import pymupdf
import pytest
from pypdf import PdfReader

from backend.output.answer_key import answer_key_pdf
from backend.output.gate import export_v4, fingerprint_v4
from backend.output.layout import Layout
from backend.output.v4 import (
    board_pdf,
    board_slides,
    package_summary,
    student_package,
    teacher_key_pdf,
    variant_activity,
)


LIBRARY_SOURCE = "Okul kütüphanesinde ilk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi."

LIBRARY_CONTEXT = {
    "sources": {"B1": LIBRARY_SOURCE},
    "goal": "İki miktarı karşılaştır ve farkı açıkla.",
    "protected": ["32", "45"],
}

LIBRARY_HEADER = {
    "title": "Kütüphanede iki hafta",
    "subject": "Matematik",
    "instruction": "Metni oku. İki haftanın verilerini karşılaştır ve yanıtını gerekçelendir.",
    "adapted_text": LIBRARY_SOURCE,
    "source_text": LIBRARY_SOURCE,
}

LIBRARY_JOB = {
    "job_id": "j_lib",
    "rev": 1,
    "status": "REVIEW",
    "findings": [],
    "variants": [
        {
            "id": "standard",
            "items": [
                {
                    "family_id": "q1",
                    "source_refs": ["B1"],
                    "prompt": "Hangi hafta daha fazla kitap ödünç verildi? Aradaki farkı hesapla. Yanıtını iki haftanın sayılarını kullanarak açıkla.",
                }
            ],
        },
        {
            "id": "guided",
            "items": [
                {
                    "family_id": "q1",
                    "source_refs": ["B1"],
                    "prompt": "1. Her haftanın kitap sayısını yaz.\n2. Hangi hafta daha çok kitap ödünç verildi?\n3. İki sayı arasındaki farkı bul.\n4. Nasıl bulduğunu bir cümleyle açıkla.",
                }
            ],
        },
    ],
    "teacher_keys": {
        "q1": {
            "answer": "İkinci hafta daha fazla kitap ödünç verilmiştir. Fark 45 − 32 = 13 kitaptır.",
            "check": "Kontrol için 32 + 13 = 45 işlemi yapılabilir.",
            "accept": "Öğretmen aynı akıl yürütmeyi gösteren farklı cümleleri kabul edebilir.",
            "rubric": [
                {"criterion": "doğru haftayı seçme", "points": 1},
                {"criterion": "farkı hesaplama", "points": 1},
                {"criterion": "sayılara dayalı açıklama", "points": 1},
            ],
        }
    },
}


def _assert_in_margins(pdf_bytes, margin=30.0):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    for page in doc:
        w, h = page.rect.width, page.rect.height
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not span["text"].strip():
                        continue
                    x0, y0, x1, y1 = span["bbox"]
                    assert x0 >= margin - 1.0, f"Left breach: {span['text']!r} x0={x0}"
                    assert x1 <= w - margin + 1.0, f"Right breach: {span['text']!r} x1={x1}"
                    assert y0 >= 0 and y1 <= h


class TestV4LibraryFixture:
    def test_variant_activity_has_shared_title_and_no_private_fields(self):
        std = variant_activity(
            LIBRARY_JOB,
            "standard",
            header_title="Kütüphanede iki hafta",
            subject="Matematik",
            instruction=LIBRARY_HEADER["instruction"],
            adapted_text=LIBRARY_SOURCE,
        )
        assert std.title == "Kütüphanede iki hafta"
        assert not hasattr(std, "answers")
        assert not hasattr(std.questions[0], "family_id")
        assert not hasattr(std.questions[0], "source_refs")

    def test_student_package_no_leaks_no_variant_labels(self):
        plan = [{"variant_id": "standard", "copies": 18}, {"variant_id": "guided", "copies": 6}]
        layouts = {
            "standard": Layout(font_size=11.5, line_spacing=1.5, answer_lines=3),
            "guided": Layout(font_size=13, line_spacing=1.8, answer_lines=5),
        }
        data = student_package(LIBRARY_JOB, plan, header=LIBRARY_HEADER, layouts=layouts)
        pages = PdfReader(BytesIO(data)).pages
        assert len(pages) == 24
        for idx, page in enumerate(pages):
            text = page.extract_text()
            assert "Kütüphanede iki hafta" in text
            assert "13 kitap" not in text
            assert "Standart" not in text
            assert "Adım adım" not in text
            assert "kolay" not in text.casefold()
            assert "BEP" not in text
            assert ("Her haftanın kitap sayısını yaz" in text) == (idx >= 18)
        _assert_in_margins(data)

    def test_student_package_18x1_plus_6x2_equals_30_pages_ordered(self):
        job = deepcopy(LIBRARY_JOB)
        # Expand guided variant to 2 pages naturally
        for i in range(2, 8):
            job["variants"][0]["items"].append(
                {"family_id": f"q{i}", "source_refs": ["B1"], "prompt": f"Ek soru {i}: Açıkla."}
            )
            job["variants"][1]["items"].append(
                {"family_id": f"q{i}", "source_refs": ["B1"], "prompt": f"Ek soru {i}: Açıkla."}
            )
            job["teacher_keys"][f"q{i}"] = {"answer": f"Yanıt {i} kontrol metni.", "rubric": [{"criterion": "açıklama yazma", "points": 1}]}
        # Keep standard 1 page by using compact layout + only 1 question? Instead make guided wide + extra text
        job2 = deepcopy(LIBRARY_JOB)
        job2["variants"][1]["adapted_text"] = " ".join([LIBRARY_SOURCE] * 8)
        plan = [{"variant_id": "standard", "copies": 18}, {"variant_id": "guided", "copies": 6}]
        layouts = {
            "standard": Layout(font_size=11.5, line_spacing=1.3, answer_lines=2),
            "guided": Layout(font_size=16, line_spacing=1.8, answer_lines=8),
        }
        summary = package_summary(job2, plan, header=LIBRARY_HEADER, layouts=layouts, duplex=True)
        assert summary["entries"][0]["pages_per_copy"] == 1
        assert summary["entries"][1]["pages_per_copy"] == 2
        assert summary["total_pages"] == 30
        assert summary["sheets"] == 24

        data = student_package(job2, plan, header=LIBRARY_HEADER, layouts=layouts)
        pages = PdfReader(BytesIO(data)).pages
        assert len(pages) == 30
        for idx in range(18):
            assert "Aradaki farkı hesapla" in pages[idx].extract_text()
        for idx in range(18, 30):
            assert "Aradaki farkı hesapla" not in pages[idx].extract_text()

    def test_teacher_key_pdf_shows_both_variants_and_total_3_points(self):
        data = teacher_key_pdf(LIBRARY_JOB, header=LIBRARY_HEADER)
        text = PdfReader(BytesIO(data)).pages[0].extract_text()
        assert "Öğretmene özel" in text
        assert "Standart yönerge" in text
        assert "Adım adım yönerge" in text
        assert "İkinci hafta daha fazla kitap ödünç verilmiştir" in text
        assert "32 + 13 = 45" in text
        assert "Toplam 3 puan" in text
        assert "doğru haftayı seçme" in text
        assert "farkı hesaplama" in text
        assert "sayılara dayalı açıklama" in text
        assert "farklı cümleleri kabul edebilir" in text
        _assert_in_margins(data)

    def test_answer_key_v1_supports_rubric_dict(self):
        from types import SimpleNamespace

        act = SimpleNamespace(
            title="Kütüphanede iki hafta",
            subject="Matematik",
            questions=[SimpleNamespace(id="q1", prompt="Fark nedir?", kind="open")],
            answers=LIBRARY_JOB["teacher_keys"],
        )
        text = PdfReader(BytesIO(answer_key_pdf(act))).pages[0].extract_text()
        assert "Toplam 3 puan" in text
        assert "32 + 13 = 45" in text

    def test_v4_board_slides_and_pdf_clean(self):
        slides = board_slides(LIBRARY_JOB, "guided", header=LIBRARY_HEADER)
        assert any(s["kind"] == "text" for s in slides)
        assert any(s["title"] == "Görev 1" for s in slides)
        joined = str(slides)
        assert "13 kitap" not in joined
        assert "Standart" not in joined
        assert "Adım adım" not in joined
        data = board_pdf(slides)
        assert len(PdfReader(BytesIO(data)).pages) == len(slides)

    def test_v4_student_package_blocks_leaked_key(self):
        bad_job = deepcopy(LIBRARY_JOB)
        bad_job["variants"][0]["items"][0]["hint"] = "İkinci hafta daha fazla kitap ödünç verilmiştir."
        plan = [{"variant_id": "standard", "copies": 1}]
        with pytest.raises(PermissionError):
            student_package(bad_job, plan, header=LIBRARY_HEADER)

    def test_export_v4_gate_checks_state_and_blocked(self):
        plan = [{"variant_id": "standard", "copies": 1}, {"variant_id": "guided", "copies": 1}]
        digest = fingerprint_v4(LIBRARY_JOB, LIBRARY_CONTEXT, plan, LIBRARY_HEADER)

        for kind in ("student_pdf", "worksheet", "board", "teacher_key"):
            out = export_v4(
                kind,
                LIBRARY_JOB,
                LIBRARY_CONTEXT,
                plan,
                LIBRARY_HEADER,
                requested=1,
                read_state=lambda: (1, 1, digest, 0),
            )
            assert out

            # Stale approval rejected before render
            with pytest.raises(PermissionError):
                export_v4(
                    kind,
                    LIBRARY_JOB,
                    LIBRARY_CONTEXT,
                    plan,
                    LIBRARY_HEADER,
                    requested=1,
                    read_state=lambda: (2, 1, digest, 0),
                )

            # State changes during render rejected after render
            states = iter([(1, 1, digest, 0), (2, 1, digest, 0)])
            with pytest.raises(PermissionError):
                export_v4(
                    kind,
                    LIBRARY_JOB,
                    LIBRARY_CONTEXT,
                    plan,
                    LIBRARY_HEADER,
                    requested=1,
                    read_state=lambda: next(states),
                )

        # BLOCKED validation result refused (changed protected number 45 -> 54)
        bad_job = deepcopy(LIBRARY_JOB)
        bad_job["variants"][1]["adapted_text"] = LIBRARY_SOURCE.replace("45", "54")
        bad_digest = fingerprint_v4(bad_job, LIBRARY_CONTEXT, plan, LIBRARY_HEADER)
        with pytest.raises(PermissionError):
            export_v4(
                "student_pdf",
                bad_job,
                LIBRARY_CONTEXT,
                plan,
                LIBRARY_HEADER,
                requested=1,
                read_state=lambda: (1, 1, bad_digest, 0),
            )


def test_student_package_rejects_adapted_text_label_bypass():
    job = {
        "job_id": "j_bypass",
        "rev": 1,
        "status": "REVIEW",
        "findings": [],
        "variants": [
            {"id": "standard", "items": [{"family_id": "q1", "source_refs": ["B1"], "prompt": "Soru?"}]},
            {"id": "guided", "items": [{"family_id": "q1", "source_refs": ["B1"], "prompt": "Soru?"}]},
        ],
        "teacher_keys": {"q1": "Cevap metni"},
    }
    with pytest.raises(PermissionError):
        student_package(
            job,
            [{"variant_id": "standard", "copies": 1}],
            header={"title": "Başlık", "subject": "Türkçe", "adapted_text": "BEP kolay metin"},
        )


def test_export_v4_validates_header_and_rev_match():
    from backend.output.gate import export_v4, fingerprint_v4

    job = {
        "job_id": "j_gate",
        "rev": 4,
        "status": "REVIEW",
        "findings": [],
        "variants": [
            {"id": "standard", "items": [{"family_id": "q1", "source_refs": ["B1"], "prompt": "Hangi hafta daha fazla? Farkı açıkla."}]},
            {"id": "guided", "items": [{"family_id": "q1", "source_refs": ["B1"], "prompt": "Sayıları yaz. Farkı açıkla."}]},
        ],
        "teacher_keys": {"q1": "İkinci hafta, 13 kitap fazla."},
    }
    ctx = {
        "sources": {"B1": "Okul kütüphanesinde ilk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi."},
        "goal": "İki miktarı karşılaştır ve farkı açıkla.",
        "protected": ["32", "45"],
    }
    plan = [{"variant_id": "standard", "copies": 1}]

    # Smuggled forbidden label via header["title"] must be rejected as BLOCKED.
    bad_header = {"title": "BEP kolay başlık", "subject": "Matematik"}
    bad_digest = fingerprint_v4(job, ctx, plan, bad_header)
    with pytest.raises(PermissionError):
        export_v4(
            "student_pdf", job, ctx, plan, bad_header,
            requested=4, read_state=lambda: (4, 4, bad_digest, 0),
        )

    # Mismatched job["rev"] vs requested must be rejected.
    good_header = {"title": "Kütüphanede iki hafta", "subject": "Matematik"}
    stale_job = {**job, "rev": 3}
    stale_digest = fingerprint_v4(stale_job, ctx, plan, good_header)
    with pytest.raises(PermissionError):
        export_v4(
            "student_pdf", stale_job, ctx, plan, good_header,
            requested=4, read_state=lambda: (4, 4, stale_digest, 0),
        )


def test_v1_gate_export_preserves_open_question_template():
    from backend.output.gate import export, fingerprint

    ctx = {"sources": {"s1": "Güneş doğdu."}, "goal": "Yorumla."}
    data = {
        "title": "Sabah",
        "subject": "Türkçe",
        "instruction": "Açıkla.",
        "adapted_text": "Güneş doğdu.",
        "questions": [{"id": "q1", "source_id": "s1", "skill": "Yorumla.", "prompt": "Ne hissettin?", "kind": "open"}],
        "answers": {"q1": "Farklı gerekçeli yanıtlar kabul edilir."},
    }
    items = [(data, ctx, 1)]
    digest = fingerprint(items)
    pdf_bytes = export("student_pdf", items, requested=1, read_state=lambda: (1, 1, digest, 0))
    text = PdfReader(BytesIO(pdf_bytes)).pages[0].extract_text()
    assert "Gerekçeni yaz" in text

"""V4 multi-variant output orchestration (student package, teacher key, board)."""

from types import SimpleNamespace

from reportlab.platypus import Spacer

from . import board_generator
from .answer_key import build_rubric_table, normalize_key_entry
from .layout import Layout, coerce_layout
from .leak_guard import assert_no_leak
from .pdf_generator import worksheet_batch
from .print_plan import measure_pages, plan_summary
from .worksheet_template import QuestionBlock, paragraph, render_pdf, styles


def _find_variant(job: dict, variant_id: str) -> dict:
    variants = job.get("variants") if isinstance(job, dict) else None
    if not isinstance(variants, list):
        raise ValueError("İş nesnesinde varyant listesi bulunamadı.")
    variant = next((v for v in variants if isinstance(v, dict) and v.get("id") == variant_id), None)
    if variant is None:
        raise ValueError(f"Varyant bulunamadı: {variant_id}")
    return variant


def _source_text(header: dict | None, job: dict | None = None) -> str:
    if isinstance(header, dict):
        if isinstance(header.get("source_text"), str):
            return header["source_text"]
        if isinstance(header.get("sources"), dict):
            return "\n".join(str(v) for v in header["sources"].values())
        if isinstance(header.get("adapted_text"), str):
            return header["adapted_text"]
    if isinstance(job, dict) and isinstance(job.get("source_text"), str):
        return job["source_text"]
    return ""


def _resolve_header_fields(variant: dict, header: dict) -> dict:
    if not isinstance(header, dict) or not header.get("title") or not header.get("subject"):
        raise ValueError("Üst bilgide 'title' ve 'subject' alanları zorunludur.")
    instruction = (
        variant.get("instruction")
        if variant.get("instruction") is not None
        else header.get("instruction", "Soruları yanıtla.")
    )
    adapted_text = (
        variant.get("adapted_text")
        if variant.get("adapted_text") is not None
        else header.get("adapted_text", "")
    )
    return {
        "header_title": header["title"],
        "subject": header["subject"],
        "instruction": instruction,
        "adapted_text": adapted_text,
    }


def _resolve_layout(variant_id: str, layouts) -> Layout:
    if layouts is None:
        return Layout()
    if isinstance(layouts, dict):
        val = layouts.get(variant_id)
        return Layout() if val is None else coerce_layout(val)
    return coerce_layout(layouts)


def _validate_plan(plan: list[dict]):
    if not isinstance(plan, list) or not plan:
        raise ValueError("Baskı planı boş olamaz.")
    for entry in plan:
        if not isinstance(entry, dict) or "variant_id" not in entry or "copies" not in entry:
            raise ValueError("Plan öğesi 'variant_id' ve 'copies' alanlarını içermeli.")
        copies = entry["copies"]
        if type(copies) is not int or copies < 1:
            raise ValueError("Kopya sayısı pozitif bir tam sayı olmalı.")


def variant_activity(job, variant_id, *, header_title, subject, instruction, adapted_text):
    """Create a neutral student projection for a single variant (no variant labels or keys)."""
    variant = _find_variant(job, variant_id)
    questions = [
        SimpleNamespace(
            prompt=item["prompt"],
            hint=item.get("hint"),
            kind=item.get("kind", "short"),
            response_type=item.get("response_type"),
        )
        for item in variant.get("items", ())
    ]
    return SimpleNamespace(
        title=header_title,
        subject=subject,
        instruction=instruction if instruction is not None else variant.get("instruction", ""),
        adapted_text=adapted_text if adapted_text is not None else variant.get("adapted_text", ""),
        questions=questions,
    )


def student_package(job, plan: list[dict], *, header: dict, layouts: dict | None = None,
                    preview: bool = False) -> bytes:
    """Render an ordered student PDF batch across variants after leak checking."""
    _validate_plan(plan)
    src = _source_text(header, job)
    teacher_keys = job.get("teacher_keys", {}) if isinstance(job, dict) else {}
    batch = []
    for entry in plan:
        vid = entry["variant_id"]
        copies = entry["copies"]
        variant = _find_variant(job, vid)
        fields = _resolve_header_fields(variant, header)
        projection = variant_activity(job, vid, **fields)
        assert_no_leak(projection, teacher_keys, source_text=src)
        layout = _resolve_layout(vid, layouts)
        batch.append((projection, copies, layout))
    return worksheet_batch(batch, preview=preview)


def package_summary(job, plan, *, header, layouts=None, duplex=False) -> dict:
    """Measure rendered page counts per variant and compute print/sheet totals."""
    _validate_plan(plan)
    src = _source_text(header, job)
    teacher_keys = job.get("teacher_keys", {}) if isinstance(job, dict) else {}
    measured = {}
    entries = []
    for entry in plan:
        vid = entry["variant_id"]
        copies = entry["copies"]
        variant = _find_variant(job, vid)
        fields = _resolve_header_fields(variant, header)
        projection = variant_activity(job, vid, **fields)
        assert_no_leak(projection, teacher_keys, source_text=src)
        layout = _resolve_layout(vid, layouts)
        cache_key = (vid, layout)
        if cache_key not in measured:
            measured[cache_key] = measure_pages(projection, layout)
        entries.append((vid, measured[cache_key], copies))
    return plan_summary(entries, duplex=duplex)


def teacher_key_pdf(job, *, header, preview: bool = False) -> bytes:
    """Render a single teacher-only key PDF showing both variants and rubrics per family."""
    if not isinstance(header, dict) or not header.get("title") or not header.get("subject"):
        raise ValueError("Üst bilgide 'title' ve 'subject' alanları zorunludur.")
    variants = job.get("variants", [])
    by_id = {v["id"]: v for v in variants if isinstance(v, dict) and "id" in v}
    std_variant = by_id.get("standard")
    guided_variant = by_id.get("guided")
    if std_variant is None or guided_variant is None:
        raise ValueError("Öğretmen anahtarı için 'standard' ve 'guided' varyantları gerekli.")

    std_items = {item["family_id"]: item for item in std_variant.get("items", ())}
    guided_items = {item["family_id"]: item for item in guided_variant.get("items", ())}
    teacher_keys = job.get("teacher_keys", {})

    style = styles(wide=False)
    story = [
        paragraph("Öğretmen cevap anahtarı", style["title"]),
        paragraph(header["subject"], style["subject"]),
        paragraph(header["title"], style["instruction"]),
    ]

    for number, item in enumerate(std_variant.get("items", ()), 1):
        fid = item["family_id"]
        if fid not in teacher_keys:
            raise ValueError(f"Soru ailesi için cevap anahtarı eksik: {fid}")
        entry = normalize_key_entry(teacher_keys[fid])
        std_item = std_items[fid]
        guided_item = guided_items.get(fid)

        parts = [
            paragraph(f"Soru {number} ({fid})", style["subject"]),
            paragraph("Standart yönerge", style["label"]),
            paragraph(std_item["prompt"], style["question"]),
        ]
        if std_item.get("hint"):
            parts.append(paragraph(f"İpucu: {std_item['hint']}", style["hint"]))

        if guided_item is not None:
            parts.append(paragraph("Adım adım yönerge", style["label"]))
            parts.append(paragraph(guided_item["prompt"], style["question"]))
            if guided_item.get("hint"):
                parts.append(paragraph(f"İpucu: {guided_item['hint']}", style["hint"]))

        parts.append(paragraph("Beklenen yanıt", style["label"]))
        parts.append(paragraph(entry["answer"], style["answer"]))
        if entry["check"]:
            parts.append(paragraph(f"Kontrol: {entry['check']}", style["hint"]))
        if entry["accept"]:
            parts.append(paragraph(f"Kabul notu: {entry['accept']}", style["hint"]))
        if entry["rubric"]:
            parts.append(Spacer(1, 4))
            parts.append(build_rubric_table(entry["rubric"], style))
            parts.append(Spacer(1, 12))
        story.append(QuestionBlock(parts))

    return render_pdf(story, "PAYDA Öğretmen Cevap Anahtarı", teacher=True, preview=preview)


def board_slides(job, variant_id, *, header, max_chars=420) -> list[dict]:
    """Build leak-checked classroom board slides for a single V4 variant."""
    variant = _find_variant(job, variant_id)
    fields = _resolve_header_fields(variant, header)
    projection = variant_activity(job, variant_id, **fields)
    src = _source_text(header, job)
    teacher_keys = job.get("teacher_keys", {}) if isinstance(job, dict) else {}
    assert_no_leak(projection, teacher_keys, source_text=src)
    slides = board_generator.board_slides(projection, max_chars=max_chars)
    assert_no_leak(slides, teacher_keys, source_text=src)
    return slides


def board_pdf(slides, *, preview=False) -> bytes:
    """Render landscape classroom board slides to PDF."""
    return board_generator.board_pdf(slides, preview=preview)

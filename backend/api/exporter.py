"""Real PDF exporter for student_pdf, board, and teacher_key outputs.

Uses PyMuPDF (fitz) with Unicode font discovery so Turkish diacritics render
cleanly. Enforces strict separation: student_pdf and board NEVER include
teacher_answer, explanations, or grading rubrics.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pymupdf

from backend.documents.document_parser import processing_slot
from backend.ai.schemas import GeneratedVariant, VariantKind

from .schemas import ExportKind, ProjectModel

_FONT_CANDIDATES = (
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("C:/Windows/Fonts/segoeui.ttf"),
    Path("C:/Windows/Fonts/calibri.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
)


def _find_unicode_font() -> str | None:
    for candidate in _FONT_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    return None


@processing_slot()
def _render_lines_to_pdf(
    output_path: Path,
    title: str,
    subtitle: str,
    lines: list[tuple[str, float, bool]],
    *,
    landscape: bool = False,
) -> int:
    """Render structured text blocks across A4 pages and return page count."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    font_path = _find_unicode_font()
    font_name = "payda_unicode" if font_path else "helv"

    page_w, page_h = (842, 595) if landscape else (595, 842)
    margin = 44
    max_y = page_h - margin

    def _new_page() -> tuple[pymupdf.Page, float]:
        pg = doc.new_page(width=page_w, height=page_h)
        if font_path:
            pg.insert_font(fontname=font_name, fontfile=font_path)
        pg.insert_text(
            pymupdf.Point(margin, margin + 8),
            title,
            fontname=font_name,
            fontsize=15 if not landscape else 20,
            color=(0.08, 0.22, 0.42),
        )
        pg.insert_text(
            pymupdf.Point(margin, margin + 28),
            subtitle,
            fontname=font_name,
            fontsize=10 if not landscape else 12,
            color=(0.35, 0.39, 0.45),
        )
        pg.draw_line(
            pymupdf.Point(margin, margin + 38),
            pymupdf.Point(page_w - margin, margin + 38),
            color=(0.82, 0.85, 0.89),
            width=1,
        )
        return pg, margin + 58

    page, cursor_y = _new_page()

    for text, fontsize, extra_gap in lines:
        if not text:
            cursor_y += fontsize * 0.8
            continue
        usable_w = page_w - 2 * margin
        chars_per_line = max(25, int(usable_w / (fontsize * 0.52)))
        wrapped_line_count = sum(
            max(1, (len(para) + chars_per_line - 1) // chars_per_line)
            for para in text.splitlines()
        )
        est_height = max(fontsize * 1.45, wrapped_line_count * fontsize * 1.45) + 6

        if cursor_y + est_height > max_y:
            page, cursor_y = _new_page()

        rect = pymupdf.Rect(margin, cursor_y, page_w - margin, min(max_y, cursor_y + est_height + 24))
        rc = page.insert_textbox(
            rect,
            text,
            fontname=font_name,
            fontsize=fontsize,
            color=(0.1, 0.12, 0.15),
        )
        if rc < 0:
            # Overflow safety: move block to a fresh page with full height.
            page, cursor_y = _new_page()
            full_rect = pymupdf.Rect(margin, cursor_y, page_w - margin, max_y)
            page.insert_textbox(
                full_rect,
                text,
                fontname=font_name,
                fontsize=fontsize,
                color=(0.1, 0.12, 0.15),
            )
            cursor_y += est_height + (12 if extra_gap else 4)
        else:
            cursor_y += est_height + (10 if extra_gap else 3)

    page_count = max(1, doc.page_count)
    doc.save(str(output_path))
    doc.close()
    return page_count


def _build_student_lines(variant: GeneratedVariant, *, for_board: bool) -> list[tuple[str, float, bool]]:
    base_size = 15.0 if for_board else 11.0
    lines: list[tuple[str, float, bool]] = []
    safe_dict = variant.to_student_safe_dict()
    safe_items = safe_dict.get("items", [])
    assert isinstance(safe_items, list)
    if variant.material_intro:
        lines.append((variant.material_intro, base_size, False))
    if variant.second_language_note:
        lines.append((variant.second_language_note, base_size, False))

    for idx, item in enumerate(safe_items, start=1):
        assert isinstance(item, dict)
        lines.append((f"{idx}. {item['prompt']}", base_size, False))
        choices = item.get("choices")
        if isinstance(choices, list):
            for c_idx, choice in enumerate(choices):
                letter = chr(ord("A") + c_idx)
                lines.append((f"   {letter}) {choice}", base_size - 0.5, False))
        hints = item.get("hints")
        if isinstance(hints, list) and hints:
            lines.append(("   İpucu: " + " | ".join(str(h) for h in hints), base_size - 1.0, False))
        steps = item.get("step_guides")
        if isinstance(steps, list) and steps:
            lines.append(("   İşlem Basamakları:", base_size - 1.0, False))
            for step in steps:
                lines.append((f"     • {step}", base_size - 1.0, False))
        glossary = item.get("glossary_terms")
        if isinstance(glossary, list) and glossary:
            terms = ", ".join(f"{g['term']}: {g['definition']}" for g in glossary if isinstance(g, dict))
            if terms:
                lines.append((f"   Sözlük: {terms}", base_size - 1.2, False))
        if not for_board:
            lines.append(("   Cevap Alanı: _______________________________________________", 10.0, variant.supports.wide_spacing))
        lines.append(("", 8.0 if not variant.supports.wide_spacing else 14.0, True))
    return lines


def _build_teacher_key_lines(
    project: ProjectModel,
    answer_keys: dict[str, list[dict[str, Any]]],
) -> list[tuple[str, float, bool]]:
    lines: list[tuple[str, float, bool]] = []
    revision = project.current_revision
    if not revision:
        return [("Henüz üretilmiş revizyon bulunmuyor.", 11.0, True)]

    for variant in revision.variants:
        lines.append((f"Sürüm: {variant.label} ({variant.kind})", 13.0, True))
        key_map = {
            str(entry["item_id"]): entry
            for entry in answer_keys.get(variant.kind, [])
            if isinstance(entry, dict) and entry.get("item_id")
        }
        for idx, item in enumerate(variant.items, start=1):
            lines.append((f"{idx}. Soru: {item.prompt}", 10.5, False))
            entry = key_map.get(item.id)
            answer_text = (entry or {}).get("answer") or item.teacher_answer or "Belirtilmedi"
            lines.append((f"   Cevap: {answer_text}", 10.5, False))
            explanation = (entry or {}).get("explanation")
            if explanation:
                lines.append((f"   Açıklama: {explanation}", 9.5, False))
            rubric = (entry or {}).get("rubric")
            if isinstance(rubric, list) and rubric:
                total = (entry or {}).get("total_points", 0)
                lines.append((f"   Değerlendirme Ölçütleri (Toplam: {total} puan):", 9.5, False))
                for crit in rubric:
                    if isinstance(crit, dict):
                        lines.append(
                            (
                                f"     • {crit.get('criterion', '')} ({crit.get('points', 0)}p): "
                                f"{crit.get('expected_evidence', '')}",
                                9.0,
                                False,
                            )
                        )
            lines.append(("", 6.0, True))
    return lines


def generate_export_pdf(
    *,
    export_dir: Path,
    project: ProjectModel,
    kind: ExportKind,
    variant_kind: VariantKind | None,
    answer_keys: dict[str, list[dict[str, Any]]],
) -> tuple[str, Path, int]:
    """Generate a PDF file for the requested export kind and return (filename, path, page_count)."""
    revision = project.current_revision
    if revision is None or not revision.variants:
        raise ValueError("Çıktı oluşturmak için önce içerik üretilmiş olmalıdır.")

    selected_variant_kind: VariantKind = variant_kind or "standard"
    variant = next(
        (v for v in revision.variants if v.kind == selected_variant_kind),
        revision.variants[0],
    )
    export_tag = uuid.uuid4().hex[:6]

    if kind == "teacher_key":
        filename = f"payda-{project.id}-rev{project.rev}-cevap-anahtari-{export_tag}.pdf"
        out_path = export_dir / filename
        lines = _build_teacher_key_lines(project, answer_keys)
        page_count = _render_lines_to_pdf(
            out_path,
            title=f"PAYDA V4 • Öğretmen Cevap Anahtarı ({project.subject} - {project.grade_level}. Sınıf)",
            subtitle=f"Öğrenme Hedefi: {revision.learning_goal} • rev {project.rev}",
            lines=lines,
            landscape=False,
        )
        return filename, out_path, page_count

    for_board = kind == "board"
    suffix = "tahta" if for_board else f"ogrenci-{variant.kind}"
    filename = f"payda-{project.id}-rev{project.rev}-{suffix}-{export_tag}.pdf"
    out_path = export_dir / filename
    lines = _build_student_lines(variant, for_board=for_board)
    page_count = _render_lines_to_pdf(
        out_path,
        title=f"PAYDA V4 • {project.subject} ({project.grade_level}. Sınıf) — {variant.label}",
        subtitle=(
            f"Tahta Görünümü (Cevap anahtarı içermez) • rev {project.rev}"
            if for_board
            else f"Öğrenci Çalışma Kağıdı • Tahmini Süre: {project.estimated_minutes} dk • rev {project.rev}"
        ),
        lines=lines,
        landscape=for_board,
    )
    return filename, out_path, page_count

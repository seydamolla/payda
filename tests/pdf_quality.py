"""PDF and board QA checks using PyMuPDF (fitz) for PAYDA eval_v2 sources."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import fitz

from backend.output.answer_key import answer_key_pdf
from backend.output.board_generator import board_content
from backend.output.pdf_generator import worksheet_batch, worksheet_pdf
from backend.quality.models import Activity

ROOT = Path(__file__).parents[1]
DEFAULT_DATASET = ROOT / "examples" / "eval_v2.json"
DEFAULT_LIBRARY = ROOT / "examples" / "library.json"
DEFAULT_REPORT = ROOT / "docs" / "eval-report.md"

A4_WIDTH = 595.28
A4_HEIGHT = 841.89
A4_TOL = 1.0
MIN_MARGIN_PT = 30.0
TURKISH_GLYPHS = "çğıöşüÇĞİÖŞÜ"
FORBIDDEN_STUDENT_TERMS = ("öğretmen", "ölçüt", "cevap anahtarı")


def _norm(text: str) -> str:
    folded = unicodedata.normalize("NFC", text).casefold().replace("\u0307", "")
    return " ".join(folded.split())


def _ns(activity: dict[str, Any]) -> Activity:
    return Activity.model_validate(activity)


def _non_source_answer_tokens(activity: dict[str, Any], source_text: str) -> list[str]:
    norm_src = _norm(source_text)
    tokens: list[str] = []
    for q in activity["questions"]:
        answer = activity["answers"].get(q["id"], "")
        norm_ans = _norm(answer)
        if len(norm_ans.split()) >= 2 and norm_ans not in norm_src:
            tokens.append(answer)
        for num in re.findall(r"\b\d{2,}\b", answer):
            if not re.search(rf"\b{re.escape(num)}\b", source_text):
                tokens.append(num)
    return tokens


def _check_pdf(
    pdf_bytes: bytes,
    *,
    label: str,
    activity: dict[str, Any],
    source_text: str,
    is_student: bool,
) -> dict[str, Any]:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    page_texts: list[str] = []
    used_font_names: set[str] = set()
    page_count = len(doc)

    # Map basefont suffix -> embedded status across pages
    all_font_entries: list[tuple] = []
    for page_idx, page in enumerate(doc, 1):
        w, h = page.rect.width, page.rect.height
        if abs(w - A4_WIDTH) > A4_TOL or abs(h - A4_HEIGHT) > A4_TOL:
            failures.append({
                "check": "a4_size",
                "doc": label,
                "page": page_idx,
                "detail": f"{w:.2f}x{h:.2f}pt (expected {A4_WIDTH}x{A4_HEIGHT} +/- {A4_TOL}pt)",
            })

        font_entries = page.get_fonts(full=True)
        all_font_entries.extend(font_entries)

        text_dict = page.get_text("dict")
        page_texts.append(page.get_text("text"))
        for block in text_dict.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "")
                    if not text.strip():
                        continue
                    fname = span.get("font", "")
                    used_font_names.add(fname)
                    if not fname:
                        failures.append({
                            "check": "font_name",
                            "doc": label,
                            "page": page_idx,
                            "detail": f"Empty font name on span {text!r}",
                        })
                    x0, y0, x1, y1 = span["bbox"]
                    margins = {
                        "left": round(x0, 2),
                        "right": round(w - x1, 2),
                        "top": round(y0, 2),
                        "bottom": round(h - y1, 2),
                    }
                    min_edge = min(margins.values())
                    if min_edge < MIN_MARGIN_PT:
                        failures.append({
                            "check": "margin_30pt",
                            "doc": label,
                            "page": page_idx,
                            "detail": f"Span {text!r} margin={margins} (< {MIN_MARGIN_PT}pt)",
                        })

    # Verify every font actually used by text spans is embedded in the PDF.
    embedded_bases = set()
    unembedded_resources = set()
    for entry in all_font_entries:
        ext = entry[1]
        basefont = entry[3] or ""
        stripped = basefont.split("+", 1)[-1] if "+" in basefont else basefont
        if not basefont:
            failures.append({"check": "font_embedded", "doc": label, "detail": f"Empty font resource {entry}"})
        elif ext and ext != "n/a":
            embedded_bases.add(stripped)
        else:
            unembedded_resources.add(basefont)

    for used in sorted(used_font_names):
        if used not in embedded_bases:
            failures.append({
                "check": "font_embedded",
                "doc": label,
                "detail": f"Used font {used!r} is not embedded (embedded={sorted(embedded_bases)})",
            })
    for unused in sorted(unembedded_resources):
        if unused not in used_font_names:
            warnings.append({
                "check": "unused_unembedded_font_resource",
                "doc": label,
                "detail": f"PDF lists unembedded unused font resource {unused!r}",
            })

    full_text_nfc = unicodedata.normalize("NFC", "\n".join(page_texts))
    full_norm = _norm(full_text_nfc)

    # Turkish glyph preservation check against the fields rendered on this PDF type
    if is_student:
        expected_text = " ".join(
            [activity["title"], activity["subject"], activity["instruction"], activity["adapted_text"]]
            + [q["prompt"] + " " + (q.get("hint") or "") for q in activity["questions"]]
        )
    else:
        expected_text = " ".join(
            [activity["title"], activity["subject"]]
            + [q["prompt"] for q in activity["questions"]]
            + list(activity["answers"].values())
        )
    expected_nfc = unicodedata.normalize("NFC", expected_text)
    missing_glyphs = [ch for ch in TURKISH_GLYPHS if ch in expected_nfc and ch not in full_text_nfc]
    if missing_glyphs:
        failures.append({
            "check": "turkish_glyphs",
            "doc": label,
            "detail": f"Missing Turkish glyphs in extracted PDF text: {missing_glyphs}",
        })

    # Student-only leak checks
    if is_student:
        for term in FORBIDDEN_STUDENT_TERMS:
            if term in full_norm:
                failures.append({
                    "check": "forbidden_student_term",
                    "doc": label,
                    "detail": f"Forbidden teacher term {term!r} found in student PDF",
                })
        for token in _non_source_answer_tokens(activity, source_text):
            norm_tok = _norm(token)
            pattern = rf"\b{re.escape(norm_tok)}\b" if norm_tok.isdigit() else re.escape(norm_tok)
            if re.search(pattern, full_norm):
                failures.append({
                    "check": "answer_leak_pdf",
                    "doc": label,
                    "detail": f"Non-source answer {token!r} found in student PDF",
                })

    # Every question prompt appears on exactly one page
    for q in activity["questions"]:
        norm_prompt = _norm(q["prompt"])
        pages_with_prompt = [i for i, pt in enumerate(page_texts, 1) if norm_prompt in _norm(pt)]
        if len(pages_with_prompt) != 1:
            failures.append({
                "check": "prompt_single_page",
                "doc": label,
                "detail": f"Question {q['id']} prompt appeared on pages {pages_with_prompt} (expected 1)",
            })

    doc.close()
    return {
        "label": label,
        "pages": page_count,
        "used_fonts": sorted(used_font_names),
        "embedded_fonts": sorted(embedded_bases),
        "failures": failures,
        "warnings": warnings,
    }


def _check_board(
    board: dict[str, Any],
    *,
    label: str,
    activity: dict[str, Any],
    source_text: str,
) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    blob = _norm(json.dumps(board, ensure_ascii=False))
    for term in FORBIDDEN_STUDENT_TERMS:
        if term in blob:
            failures.append({
                "check": "forbidden_student_term",
                "doc": label,
                "detail": f"Forbidden teacher term {term!r} found in board JSON",
            })
    for token in _non_source_answer_tokens(activity, source_text):
        norm_tok = _norm(token)
        pattern = rf"\b{re.escape(norm_tok)}\b" if norm_tok.isdigit() else re.escape(norm_tok)
        if re.search(pattern, blob):
            failures.append({
                "check": "answer_leak_board",
                "doc": label,
                "detail": f"Non-source answer {token!r} found in board JSON",
            })
    if "answers" in board:
        failures.append({
            "check": "board_schema_leak",
            "doc": label,
            "detail": "Board JSON unexpectedly contains 'answers' key",
        })
    return failures


def _check_t04_batch(records: list[dict[str, Any]]) -> dict[str, Any]:
    failures: list[dict[str, Any]] = []
    lib_source = next(r for r in records if r["id"] == "mat_library")
    std_act = _ns(lib_source["variants"]["standard"])
    gui_act = _ns(lib_source["variants"]["guided"])

    pdf_bytes = worksheet_batch([(std_act, 18, False), (gui_act, 6, True)])
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_count = len(doc)
    if page_count != 24:
        failures.append({
            "check": "t04_page_count",
            "doc": "t04_batch",
            "detail": f"Expected 24 pages, got {page_count}",
        })
    for idx, page in enumerate(doc, 1):
        txt = _norm(page.get_text("text"))
        has_hint = "ipucu:" in txt
        expected_hint = idx > 18
        if has_hint != expected_hint:
            failures.append({
                "check": "t04_page_order",
                "doc": "t04_batch",
                "page": idx,
                "detail": f"has_hint={has_hint}, expected={expected_hint}",
            })
    doc.close()

    # Also verify standalone examples/library.json renders 18+6=24 pages cleanly
    library = json.loads(DEFAULT_LIBRARY.read_text(encoding="utf-8"))
    lib_printable = _ns(library["activity"])
    lib_pdf = worksheet_batch([(lib_printable, 18, False), (lib_printable, 6, True)])
    lib_doc = fitz.open(stream=lib_pdf, filetype="pdf")
    lib_pages = len(lib_doc)
    lib_doc.close()
    if lib_pages != 24:
        failures.append({
            "check": "t04_library_json_page_count",
            "doc": "t04_library_json",
            "detail": f"Expected 24 pages, got {lib_pages}",
        })

    return {
        "eval_v2_pages": page_count,
        "library_json_pages": lib_pages,
        "order_verified": not any(f["check"] == "t04_page_order" for f in failures),
        "failures": failures,
    }


def run(path: Path | str = DEFAULT_DATASET) -> dict[str, Any]:
    """Render PDFs & boards for every eval_v2 source plus T04 batch and run fitz QA."""
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    all_failures: list[dict[str, Any]] = []
    all_warnings: list[dict[str, Any]] = []
    docs_checked = 0
    boards_checked = 0
    used_fonts: set[str] = set()
    embedded_fonts: set[str] = set()

    for source in records:
        sid = source["id"]
        source_text = "\n".join(source["sources"].values())
        for variant_name, activity in source["variants"].items():
            printable = _ns(activity)
            wide = variant_name == "guided"

            student_pdf = worksheet_pdf(printable, copies=1, wide=wide)
            s_res = _check_pdf(
                student_pdf,
                label=f"{sid}:{variant_name}:student_pdf",
                activity=activity,
                source_text=source_text,
                is_student=True,
            )
            docs_checked += 1
            used_fonts.update(s_res["used_fonts"])
            embedded_fonts.update(s_res["embedded_fonts"])
            all_failures.extend(s_res["failures"])
            all_warnings.extend(s_res["warnings"])

            key_pdf = answer_key_pdf(printable)
            k_res = _check_pdf(
                key_pdf,
                label=f"{sid}:{variant_name}:answer_key_pdf",
                activity=activity,
                source_text=source_text,
                is_student=False,
            )
            docs_checked += 1
            used_fonts.update(k_res["used_fonts"])
            embedded_fonts.update(k_res["embedded_fonts"])
            all_failures.extend(k_res["failures"])
            all_warnings.extend(k_res["warnings"])

            board = board_content(printable)
            boards_checked += 1
            all_failures.extend(
                _check_board(
                    board,
                    label=f"{sid}:{variant_name}:board",
                    activity=activity,
                    source_text=source_text,
                )
            )

    t04 = _check_t04_batch(records)
    all_failures.extend(t04["failures"])

    failure_counts: dict[str, int] = {}
    for item in all_failures:
        failure_counts[item["check"]] = failure_counts.get(item["check"], 0) + 1
    warning_counts: dict[str, int] = {}
    for item in all_warnings:
        warning_counts[item["check"]] = warning_counts.get(item["check"], 0) + 1

    return {
        "sources_total": len(records),
        "pdfs_checked": docs_checked,
        "boards_checked": boards_checked,
        "used_fonts": sorted(used_fonts),
        "embedded_fonts": sorted(embedded_fonts),
        "t04_batch": {
            "eval_v2_pages": t04["eval_v2_pages"],
            "library_json_pages": t04["library_json_pages"],
            "order_verified": t04["order_verified"],
        },
        "failure_counts": dict(sorted(failure_counts.items())),
        "warning_counts": dict(sorted(warning_counts.items())),
        "failures_total": len(all_failures),
        "failures": all_failures,
        "warnings_sample": all_warnings[:5],
    }


def render_markdown_section(result: dict[str, Any]) -> str:
    lines = [
        "---",
        "",
        "## PDF ve Tahta Kalite Güvence (PyMuPDF / `fitz`)",
        "",
        "| Metrik | Değer |",
        "|---|---:|",
        f"| Kaynak sayısı | {result['sources_total']} |",
        f"| Kontrol edilen PDF | {result['pdfs_checked']} |",
        f"| Kontrol edilen tahta JSON | {result['boards_checked']} |",
        f"| Kullanılan fontlar | {', '.join(result['used_fonts'])} |",
        f"| Gömülü fontlar | {', '.join(result['embedded_fonts'])} |",
        f"| T04 toplu baskı (18+6) sayfa sayısı (`eval_v2` / `library.json`) | {result['t04_batch']['eval_v2_pages']} / {result['t04_batch']['library_json_pages']} |",
        f"| T04 sıra doğrulaması | {'Başarılı' if result['t04_batch']['order_verified'] else 'Hatalı'} |",
        f"| Toplam hata | {result['failures_total']} |",
        "",
    ]
    if result["failure_counts"]:
        lines.extend([
            "### Hata Özeti",
            "",
            "| Kontrol | Adet |",
            "|---|---:|",
        ])
        for check, count in result["failure_counts"].items():
            lines.append(f"| `{check}` | {count} |")
        lines.append("")
        lines.append("Örnek bulgular (ilk 10):")
        lines.append("")
        for item in result["failures"][:10]:
            lines.append(f"- `{item['check']}` — `{item['doc']}`: {item['detail']}")
        lines.append("")
    if result["warning_counts"]:
        lines.extend([
            "### Uyarılar",
            "",
            "| Uyarı | Adet |",
            "|---|---:|",
        ])
        for check, count in result["warning_counts"].items():
            lines.append(f"| `{check}` | {count} |")
        lines.append("")
        for item in result["warnings_sample"][:3]:
            lines.append(f"- `{item['check']}` — `{item['doc']}`: {item['detail']}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    result = run()
    section = render_markdown_section(result)
    DEFAULT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    existing = DEFAULT_REPORT.read_text(encoding="utf-8") if DEFAULT_REPORT.exists() else ""
    marker = "## PDF ve Tahta Kalite Güvence"
    if marker in existing:
        existing = existing.split("---\n\n" + marker, 1)[0].rstrip() + "\n\n"
    elif existing:
        existing = existing.rstrip() + "\n\n"
    DEFAULT_REPORT.write_text(existing + section, encoding="utf-8")
    summary = {k: v for k, v in result.items() if k != "failures"}
    summary["failures_sample"] = result["failures"][:5]
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

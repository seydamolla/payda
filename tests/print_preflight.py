"""300 DPI monochrome print preflight for PAYDA V4 printable outputs.

Generates 5 print-ready PDFs under tmp/print_test/, renders every page at 300 DPI
grayscale (matching EPSON WF-C5890 Series monochrome A4 output), saves PNG proofs,
and validates page geometry, embedded fonts, 30pt text margins, 8mm pure-white
unprintable border, ink coverage, dark-ink contrast, and leak isolation.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pymupdf

from backend.output.board_generator import board_pdf, board_slides
from backend.output.layout import Layout
from backend.output.v4 import student_package, teacher_key_pdf
from tests.test_external_blind_sources import _to_v4_job

ROOT = Path(__file__).parents[1]
EXTERNAL = ROOT / "examples" / "external_blind_sources.json"
DEFAULT_OUT = ROOT / "tmp" / "print_test"

A4_W, A4_H = 595.28, 841.89
DPI = 300
BORDER_MM = 8.0
BORDER_PX = int(round(BORDER_MM / 25.4 * DPI))  # ~94 px


def _library_job() -> tuple[dict, dict, dict]:
    source = "Okul kütüphanesinde ilk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi."
    job = {
        "job_id": "j_print_library",
        "rev": 4,
        "status": "REVIEW",
        "findings": [],
        "variants": [
            {
                "id": "standard",
                "title": "Kütüphanede iki hafta",
                "subject": "Matematik",
                "instruction": "İki haftanın verilerini karşılaştır ve yanıtını gerekçelendir.",
                "adapted_text": source,
                "items": [
                    {
                        "family_id": "q1",
                        "source_refs": ["B1"],
                        "prompt": "Hangi hafta daha fazla kitap ödünç verildi? Aradaki farkı hesapla. Yanıtını iki haftanın sayılarını kullanarak açıkla.",
                        "kind": "short",
                    }
                ],
            },
            {
                "id": "guided",
                "title": "Kütüphanede iki hafta",
                "subject": "Matematik",
                "instruction": "Adımları sırayla takip ederek yanıtla.",
                "adapted_text": source,
                "items": [
                    {
                        "family_id": "q1",
                        "source_refs": ["B1"],
                        "prompt": "1. Her haftanın kitap sayısını yaz.\n2. Hangi hafta daha çok kitap ödünç verildi?\n3. İki sayı arasındaki farkı bul.\n4. Nasıl bulduğunu bir cümleyle açıkla.",
                        "hint": "İlk ve ikinci haftanın sayılarını yan yana yaz.",
                        "kind": "short",
                    }
                ],
            },
        ],
        "teacher_keys": {
            "q1": {
                "answer": "İkinci hafta daha fazla kitap ödünç verilmiştir. Fark 13 kitaptır.",
                "check": "45 − 32 = 13 ve kontrol için 32 + 13 = 45.",
                "rubric": [
                    {"criterion": "Doğru haftayı seçme", "points": 1},
                    {"criterion": "Farkı doğru hesaplama", "points": 1},
                    {"criterion": "Sayılarla açıklama yapma", "points": 1},
                ],
                "accept": "Aynı akıl yürütmeyi gösteren farklı cümleler kabul edilebilir.",
            }
        },
    }
    header = {
        "title": "Kütüphanede iki hafta",
        "subject": "Matematik",
        "instruction": "İki haftanın verilerini karşılaştır ve yanıtını gerekçelendir.",
        "adapted_text": source,
    }
    plan = [{"variant_id": "standard", "copies": 1}, {"variant_id": "guided", "copies": 1}]
    layouts = {"standard": Layout(), "guided": Layout.from_supports(["wide_spacing"])}
    return job, header, {"plan": plan, "layouts": layouts}


def _check_border_white(samples: bytes, width: int, height: int, border: int) -> int:
    min_px = 255
    # Top and bottom bands
    for y in list(range(border)) + list(range(height - border, height)):
        row_start = y * width
        band_min = min(samples[row_start:row_start + width])
        if band_min < min_px:
            min_px = band_min
    # Left and right bands
    for y in range(border, height - border):
        row_start = y * width
        left_min = min(samples[row_start:row_start + border])
        right_min = min(samples[row_start + width - border:row_start + width])
        if left_min < min_px:
            min_px = left_min
        if right_min < min_px:
            min_px = right_min
    return min_px


def _audit_pdf(path: Path, proofs_dir: Path, *, landscape: bool, forbidden: tuple[str, ...]) -> dict:
    doc = pymupdf.open(path)
    expected_w, expected_h = (A4_H, A4_W) if landscape else (A4_W, A4_H)
    failures: list[str] = []
    pages_info: list[dict] = []
    used_fonts: set[str] = set()
    embedded_fonts: set[str] = set()

    for page_index, page in enumerate(doc, 1):
        pw, ph = page.rect.width, page.rect.height
        if abs(pw - expected_w) > 1.0 or abs(ph - expected_h) > 1.0:
            failures.append(f"p{page_index}: unexpected size {pw:.2f}x{ph:.2f}")

        for xref, _ext, _ftype, basefont, _name, _enc, _ref in page.get_fonts(full=True):
            clean = basefont.split("+")[-1]
            if xref > 0:
                embedded_fonts.add(clean)
            else:
                failures.append(f"p{page_index}: unembedded font '{clean}'")

        text_dict = page.get_text("dict")
        full_text = page.get_text("text")
        for term in forbidden:
            if term.casefold() in full_text.casefold():
                failures.append(f"p{page_index}: forbidden term '{term}' present")

        for block in text_dict.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not span.get("text", "").strip():
                        continue
                    used_fonts.add(span.get("font", "").split("+")[-1])
                    x0, y0, x1, y1 = span["bbox"]
                    if x0 < 30.0 or y0 < 30.0 or x1 > pw - 30.0 or y1 > ph - 30.0:
                        failures.append(
                            f"p{page_index}: span '{span['text'][:24]}' outside 30pt margin ({x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f})"
                        )

        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=DPI, alpha=False)
        proof_path = proofs_dir / f"{path.stem}-p{page_index}-gray300.png"
        pix.save(proof_path)

        samples = pix.samples
        total_px = pix.width * pix.height
        non_white = sum(1 for b in samples if b < 250)
        dark = sum(1 for b in samples if b < 80)
        non_white_ratio = non_white / total_px if total_px else 0.0
        border_min = _check_border_white(samples, pix.width, pix.height, BORDER_PX)

        if border_min < 255:
            failures.append(f"p{page_index}: ink inside {BORDER_MM:.0f}mm border (min={border_min})")
        if not (0.005 <= non_white_ratio <= 0.25):
            failures.append(f"p{page_index}: ink coverage out of range ({non_white_ratio:.4f})")
        if dark <= 500:
            failures.append(f"p{page_index}: insufficient dark ink pixels ({dark})")

        pages_info.append({
            "page": page_index,
            "width_px": pix.width,
            "height_px": pix.height,
            "border_min_px": border_min,
            "ink_coverage": round(non_white_ratio, 4),
            "dark_pixels": dark,
            "proof": str(proof_path),
        })

    doc.close()
    return {
        "file": path.name,
        "pages": len(pages_info),
        "used_fonts": sorted(used_fonts),
        "embedded_fonts": sorted(embedded_fonts),
        "pages_info": pages_info,
        "failures": failures,
    }


def run(out_dir: Path = DEFAULT_OUT) -> dict:
    proofs_dir = out_dir / "proofs"
    out_dir.mkdir(parents=True, exist_ok=True)
    proofs_dir.mkdir(parents=True, exist_ok=True)

    lib_job, lib_header, lib_cfg = _library_job()
    ext_rows = json.loads(EXTERNAL.read_text(encoding="utf-8"))
    fen_job, fen_ctx, fen_header = _to_v4_job(ext_rows[0])
    cog_job, cog_ctx, cog_header = _to_v4_job(ext_rows[1])
    ext_plan = [{"variant_id": "standard", "copies": 1}, {"variant_id": "guided", "copies": 1}]
    ext_layouts = {"standard": Layout(), "guided": Layout.from_supports(["wide_spacing"])}

    # Build 5 print-ready PDFs (preview=False, approved outputs)
    specs = [
        (
            "01-ogrenci-paketi-kutuphane.pdf",
            student_package(lib_job, lib_cfg["plan"], header=lib_header, layouts=lib_cfg["layouts"], preview=False),
            False,
            ("13 kitap", "Toplam 3 puan", "Öğretmen", "Standart", "Adım adım", "kolay", "BEP", "ONAYSIZ"),
        ),
        (
            "02-ogretmen-anahtari-kutuphane.pdf",
            teacher_key_pdf(lib_job, header=lib_header, preview=False),
            False,
            ("ONAYSIZ",),
        ),
        (
            "03-tahta-slaytlari-kutuphane.pdf",
            board_pdf(board_slides(lib_job, variant_id="standard", header=lib_header), preview=False),
            True,
            ("13 kitap", "Toplam 3 puan", "Öğretmen", "Standart", "Adım adım", "kolay", "BEP", "ONAYSIZ"),
        ),
        (
            "04-kor-ders-fen-fotosentez.pdf",
            student_package(fen_job, ext_plan, header=fen_header, layouts=ext_layouts, preview=False),
            False,
            ("Öğretmen", "Standart", "Adım adım", "kolay", "BEP", "ONAYSIZ"),
        ),
        (
            "05-kor-ders-cografya-su-dongusu.pdf",
            student_package(cog_job, ext_plan, header=cog_header, layouts=ext_layouts, preview=False),
            False,
            ("Öğretmen", "Standart", "Adım adım", "kolay", "BEP", "ONAYSIZ"),
        ),
    ]

    results = []
    total_failures = 0
    for filename, payload, landscape, forbidden in specs:
        target = out_dir / filename
        target.write_bytes(payload)
        audit = _audit_pdf(target, proofs_dir, landscape=landscape, forbidden=forbidden)
        total_failures += len(audit["failures"])
        results.append(audit)

    # Extra check: teacher key contains rubric total
    key_doc = pymupdf.open(out_dir / "02-ogretmen-anahtari-kutuphane.pdf")
    key_text = "\n".join(p.get_text("text") for p in key_doc)
    key_doc.close()
    if "Toplam 3 puan" not in key_text or "13 kitap" not in key_text:
        results[1]["failures"].append("Teacher key missing 'Toplam 3 puan' or '13 kitap'")
        total_failures += 1

    return {
        "out_dir": str(out_dir),
        "dpi": DPI,
        "colorspace": "grayscale",
        "border_mm": BORDER_MM,
        "pdfs_checked": len(results),
        "total_pages": sum(r["pages"] for r in results),
        "failures_total": total_failures,
        "results": results,
    }


def main() -> None:
    report = run()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["failures_total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

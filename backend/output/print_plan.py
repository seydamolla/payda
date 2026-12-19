"""Print plan calculations and runtime page counting without pypdf."""

import math

from .layout import coerce_layout
from .pdf_generator import _worksheet_story
from .worksheet_template import render_pdf_with_pages


def plan_summary(entries, *, duplex: bool = False) -> dict:
    """Summarize print volume from (label, pages_per_copy, copies) entries."""
    if type(duplex) is not bool:
        raise ValueError("Çift yönlü baskı ayarı mantıksal (bool) değer olmalı.")
    items = list(entries)
    if not items:
        raise ValueError("Baskı planı boş olamaz.")

    summary_entries = []
    total_pages = 0
    sheets = 0
    for entry in items:
        if len(entry) != 3:
            raise ValueError("Baskı planı öğesi (etiket, kopya_sayfa, kopya) biçiminde olmalı.")
        label, pages_per_copy, copies = entry
        if type(pages_per_copy) is not int or pages_per_copy < 1:
            raise ValueError("Kopya başı sayfa sayısı pozitif bir tam sayı olmalı.")
        if type(copies) is not int or copies < 1:
            raise ValueError("Kopya sayısı pozitif bir tam sayı olmalı.")
        pages = pages_per_copy * copies
        total_pages += pages
        sheets += (math.ceil(pages_per_copy / 2) * copies) if duplex else pages
        summary_entries.append({
            "label": str(label),
            "copies": copies,
            "pages_per_copy": pages_per_copy,
            "pages": pages,
        })

    return {
        "entries": summary_entries,
        "total_pages": total_pages,
        "sheets": sheets,
        "duplex": duplex,
    }


def measure_pages(activity, layout=False) -> int:
    """Render a single copy via ReportLab and return the exact page count."""
    resolved = coerce_layout(layout)
    story = _worksheet_story(activity, resolved)
    _, page_count = render_pdf_with_pages(story, "PAYDA Ölçüm", header=resolved.header)
    return page_count

"""Print only explicitly selected fields. Never embed a project snapshot."""

from io import BytesIO
from pathlib import Path
from threading import Lock
from fastapi import HTTPException
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas

lock = Lock()
ink = "#16334B"
teal = "#006D68"
gold = "#F8C956"
muted = "#486374"


def fonts():
    if "Payda" in pdfmetrics.getRegisteredFontNames():
        return
    for family in [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        (
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ),
    ]:
        if all(Path(f).exists() for f in family):
            for name, path in zip(("Payda", "Heavy"), family):
                pdfmetrics.registerFont(TTFont(name, path))
            return
    raise HTTPException(503, "Arial veya DejaVu Sans yazı tipi bulunamadı.")


def lines(text, face, size, width):
    widths = pdfmetrics.getFont(face).face.charWidths
    for para in text.splitlines():
        line = ""
        for word in para.split():
            if any(ord(ch) not in widths for ch in word):
                raise HTTPException(
                    422, "Yazı tipinde bulunmayan karakter var. Metni kontrol edin."
                )
            if pdfmetrics.stringWidth((line + " " + word).strip(), face, size) > width:
                if line:
                    yield line
                    line = ""
                for ch in word:
                    if pdfmetrics.stringWidth(line + ch, face, size) > width:
                        yield line
                        line = ""
                    line += ch
            else:
                line = (line + " " + word).strip()
        if line:
            yield line


def render(p, kind, variant):
    teacher = kind == "teacher_key"
    board = kind == "board"
    if p["output_language"] == "ar":
        raise HTTPException(422, "Sağdan sola baskı düzeni henüz desteklenmiyor.")
    groups = []
    for v in p["current_revision"]["variants"]:
        if not teacher and v["kind"] != (variant or "standard"):
            continue
        rows = []
        for i in v["items"]:
            rows.append(
                (
                    i["prompt"],
                    i.get("choices") or [],
                    i["teacher_answer"] if teacher else None,
                )
            )
        groups.append((v["label"], rows, v["supports"].get("wide_spacing", False)))
    if not groups:
        raise HTTPException(422, "Baskı sürümü bulunamadı.")
    with lock:
        fonts()
        return draw(
            groups,
            p["subject"],
            p["grade_level"],
            p["estimated_minutes"],
            p["rev"],
            teacher,
            board,
            variant == "supported",
        )


def draw(groups, subject, grade, minutes, rev, teacher, board, supported):
    buf = BytesIO()
    w, h = landscape(A4) if board else A4
    c = Canvas(buf, pagesize=(w, h), invariant=1)
    title = (
        "ÖĞRETMEN  /  CEVAP ANAHTARI"
        if teacher
        else "TAHTA"
        if board
        else "ÇALIŞMA KÂĞIDI"
    )
    c.setTitle(title)
    c.setAuthor("PAYDA")
    count = 0

    def text(x, y, s, size=11, face="Payda", color=ink, right=False):
        c.setFillColor(color)
        c.setFont(face, size)
        (c.drawRightString if right else c.drawString)(x, y, s)

    def rule(x, y, end, color="#B8C9D0"):
        c.setStrokeColor(color)
        c.setLineWidth(0.65)
        c.line(x, y, end, y)

    def page(label):
        nonlocal count
        if count:
            c.showPage()
        count += 1
        c.setFillColor(gold)
        c.roundRect(40, h - 54, 13, 17, 3, fill=1, stroke=0)
        text(60, h - 53, "PAYDA", 17, "Heavy")
        text(w - 40, h - 51, title, 11, "Heavy", teal, True)
        rule(40, h - 68, w - 40, teal)
        y = h - 100
        for line in lines(subject, "Heavy", 21, w - 80):
            text(40, y, line, 21, "Heavy")
            y -= 26
        text(
            40,
            y,
            f"{grade}. sınıf    /    {minutes} dk    /    {label if teacher else 'Sınıf etkinliği'}",
            12,
            "Payda",
            muted,
        )
        y -= 32
        if not board and not teacher:
            text(40, y, "Ad soyad", 11, "Heavy")
            rule(99, y - 2, 333)
            text(354, y, "Tarih", 11, "Heavy")
            rule(390, y - 2, w - 40)
            y -= 40
        rule(40, 51, w - 40)
        text(40, 31, f"PAYDA    /    Sürüm {rev}", 9, "Heavy", muted)
        text(w - 40, 31, f"Sayfa {count}", 10, "Heavy", muted, True)
        return y

    for label, rows, wide in groups:
        y = page(label)
        top = y
        for index, (question, choices, answer) in enumerate(rows, 1):
            size = 30 if board else 13 if teacher else 15 if supported else 13
            leading = size * (1.7 if (supported or wide) and not teacher else 1.45)
            parts = []

            def add(s, face, color, sz):
                parts.extend((t, face, color, sz) for t in lines(s, face, sz, w - 128))

            add(question, "Heavy", ink, size)
            for n, opt in enumerate(choices):
                add(f"{chr(65 + n)})  {opt}", "Payda", ink, size)
            if teacher:
                add("Yanıt  /  " + answer, "Payda", teal, 12)
            blanks = 0 if board or teacher or choices else 3
            required = len(parts) * leading + blanks * 25 + 14
            if y != top and (board or y - required < 60):
                y = page(label)

            if board:
                y -= max(0, (y - required - 75) * 0.42)

            def badge():
                c.setFillColor(teal)
                c.roundRect(40, y - 6, 30, 26, 7, stroke=0, fill=1)
                text(47, y + 2, f"{index:02}", 13, "Heavy", "#FFFFFF")

            badge()
            for line, face, color, sz in parts:
                if y < 74:
                    y = page(label)
                    badge()
                text(84, y, line, sz, face, color)
                y -= leading
            for _ in range(blanks):
                if y < 82:
                    y = page(label)
                    badge()
                rule(84, y - 10, w - 40)
                y -= 25
            y -= 26
        if teacher and y > 215:
            text(40, y - 18, "Ders notları", 12, "Heavy", muted)
            for offset in (48, 78, 108, 138):
                rule(40, y - offset, w - 40)
    c.save()
    return buf.getvalue(), count

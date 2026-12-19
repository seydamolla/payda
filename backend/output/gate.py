"""Backend-only entry point. The approval record must come from trusted storage."""
from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace

from backend.quality.models import Activity, Context
from backend.quality.validator import validate
from .answer_key import answer_key_pdf
from .board_generator import board_content
from .pdf_generator import worksheet_batch


def fingerprint(items):
    """Bind the complete ordered print plan at approval time, including all copies."""
    payload = json.dumps(items, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(("payda-v1:" + payload).encode()).hexdigest()


def _student(item):
    return SimpleNamespace(
        title=item.title, subject=item.subject, instruction=item.instruction,
        adapted_text=item.adapted_text,
        questions=[SimpleNamespace(prompt=q.prompt, hint=q.hint) for q in item.questions],
    )


def export(kind, items, *, requested, read_state):
    """read_state() returns current, approved, approved fingerprint, unresolved count."""
    plan = deepcopy(items)
    digest = fingerprint(plan)

    def check():
        current, approved, saved, pending = read_state()
        if (any(type(n) is not int for n in (requested, current, approved, pending))
                or requested < 1 or not requested == current == approved
                or saved != digest or pending != 0):
            raise PermissionError("Sürüm, öğretmen onayı veya inceleme kaydı geçersiz.")

    check()
    if not plan or any(type(n) is not int or n < 1 for _, _, n in plan) or sum(
        n for _, _, n in plan
    ) > 30:
        raise ValueError("Toplam kopya sayısı 1–30 arasında olmalı.")
    batch = []
    family = None
    for data, context, copies in plan:
        if validate(data, context).status == "BLOCKED":
            raise PermissionError("Engelleyici bulgu var.")
        item = Activity.model_validate(data)
        ctx = Context.model_validate(context)
        ids = [(q.id, q.source_id) for q in item.questions]
        identity = (ctx.sources, ctx.goal, item.subject, item.title, ids)
        if family is not None and family != identity:
            raise PermissionError("Sürümlerin kaynak, hedef veya soru kimlikleri farklı.")
        family = identity
        batch.append((item, copies, "wide_spacing" in ctx.supports))
    if kind in ("worksheet", "student_pdf"):
        result = worksheet_batch([(_student(a), n, wide) for a, n, wide in batch])
    elif kind == "board":
        result = [board_content(_student(a)) for a, _, _ in batch]
    elif kind == "teacher_key":
        result = [answer_key_pdf(a) for a, _, _ in batch]
    else:
        raise ValueError("Bilinmeyen çıktı türü.")
    check()
    return result

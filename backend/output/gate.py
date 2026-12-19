"""Backend-only entry point. The approval record must come from trusted storage."""
from copy import deepcopy
from dataclasses import asdict, is_dataclass
from hashlib import sha256
import json
from types import SimpleNamespace

from backend.quality.adapter import validate_variants
from backend.quality.models import Activity, Context
from backend.quality.validator import validate
from .answer_key import answer_key_pdf, normalize_key_entry
from .board_generator import board_content
from .pdf_generator import worksheet_batch
from . import v4


def fingerprint(items):
    """Bind the complete ordered print plan at approval time, including all copies."""
    payload = json.dumps(items, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(("payda-v1:" + payload).encode()).hexdigest()


def _serialize_layouts(layouts):
    if layouts is None:
        return None
    if is_dataclass(layouts) and not isinstance(layouts, type):
        return asdict(layouts)
    if isinstance(layouts, dict):
        return {k: asdict(v) if (is_dataclass(v) and not isinstance(v, type)) else v for k, v in layouts.items()}
    return layouts


def fingerprint_v4(job, context, plan, header, layouts=None):
    """Bind the V4 job, context, ordered print plan, shared header, and layouts."""
    bundle = {
        "job": job,
        "context": context,
        "plan": plan,
        "header": header,
        "layouts": _serialize_layouts(layouts),
    }
    payload = json.dumps(bundle, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(("payda-v4:" + payload).encode()).hexdigest()


def _student(item):
    return SimpleNamespace(
        title=item.title, subject=item.subject, instruction=item.instruction,
        adapted_text=item.adapted_text,
        questions=[
            SimpleNamespace(
                prompt=q.prompt,
                hint=q.hint,
                kind=getattr(q, "kind", "short"),
                response_type=getattr(q, "response_type", None),
            )
            for q in item.questions
        ],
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


def _job_for_validation(job: dict, header: dict | None = None) -> dict:
    """Convert structured dict teacher_keys to answer strings and merge header fields for validate_variants."""
    if not isinstance(job, dict):
        return job
    copied = deepcopy(job)
    if isinstance(copied.get("teacher_keys"), dict):
        copied["teacher_keys"] = {
            key: normalize_key_entry(val)["answer"]
            for key, val in copied["teacher_keys"].items()
        }
    if isinstance(header, dict) and isinstance(copied.get("variants"), list):
        for variant in copied["variants"]:
            if not isinstance(variant, dict):
                continue
            for field in ("title", "subject"):
                if header.get(field) is not None:
                    variant[field] = header[field]
            for field in ("instruction", "adapted_text"):
                if variant.get(field) is None and header.get(field) is not None:
                    variant[field] = header[field]
    return copied


def export_v4(kind, job, context, plan, header, *, requested, read_state, layouts=None):
    """V4 export gate with pre/post approval checks and variant validation."""
    job_copy = deepcopy(job)
    context_copy = deepcopy(context)
    plan_copy = deepcopy(plan)
    header_copy = deepcopy(header)
    layouts_copy = deepcopy(layouts)
    digest = fingerprint_v4(job_copy, context_copy, plan_copy, header_copy, layouts_copy)

    def check():
        current, approved, saved, pending = read_state()
        if (any(type(n) is not int for n in (requested, current, approved, pending))
                or requested < 1 or not requested == current == approved
                or saved != digest or pending != 0):
            raise PermissionError("Sürüm, öğretmen onayı veya inceleme kaydı geçersiz.")

    check()
    if (
        not isinstance(plan_copy, list)
        or not plan_copy
        or any(
            not isinstance(entry, dict)
            or type(entry.get("copies")) is not int
            or entry["copies"] < 1
            for entry in plan_copy
        )
        or sum(entry["copies"] for entry in plan_copy) > 30
    ):
        raise ValueError("Toplam kopya sayısı 1–30 arasında olmalı.")

    if not isinstance(job_copy, dict) or job_copy.get("rev") != requested:
        raise PermissionError("İş sürümü istenen sürümle uyuşmuyor.")

    if validate_variants(_job_for_validation(job_copy, header_copy), context_copy)["status"] == "BLOCKED":
        raise PermissionError("Engelleyici bulgu var.")

    header_for_render = {
        **header_copy,
        "sources": context_copy.get("sources", {}) if isinstance(context_copy, dict) else {},
    }
    if kind in ("student_pdf", "worksheet"):
        result = v4.student_package(job_copy, plan_copy, header=header_for_render, layouts=layouts_copy)
    elif kind == "board":
        result = [v4.board_slides(job_copy, entry["variant_id"], header=header_for_render) for entry in plan_copy]
    elif kind == "teacher_key":
        result = v4.teacher_key_pdf(job_copy, header=header_copy)
    else:
        raise ValueError("Bilinmeyen çıktı türü.")

    check()
    return result

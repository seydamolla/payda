"""Server-owned learning plan, shared by both versions of each question."""

import re
from uuid import uuid4
from fastapi import HTTPException
from .schemas import PlanOptions


def numbers(text):
    return set(re.findall(r"\d+(?:[.,]\d+)*", text))


def create(payload, blocks):
    goal = payload["learning_goal"]
    options = PlanOptions.model_validate(payload.get("plan") or {}).model_dump()
    for fact in options["protected_facts"]:
        if not any(fact in b["text"] for b in blocks):
            raise HTTPException(
                422, "Korunacak bilgiler onaylı kaynakta birebir bulunmalı."
            )
    return dict(
        **options,
        learning_goal=goal,
        source_numbers=sorted(numbers(" ".join(b["text"] for b in blocks))),
    )


def family_context(rev, item, blocks):
    ref = item["source_refs"][0]
    block = next(n for n, b in enumerate(blocks, 1) if b["id"] == ref["block_id"])
    peer = next(
        i
        for v in rev["variants"]
        for i in v["items"]
        if i["family_id"] == item["family_id"] and i["id"] != item["id"]
    )
    return dict(
        block=block,
        evidence=ref["excerpt"],
        answer=item["teacher_answer"],
        peer_prompt=peer["prompt"],
        choices=item.get("choices") or [],
    )


def chronological(plan):
    return bool(
        re.search(
            r"kronoloji|tarih sıras|zaman sıras",
            plan.get("learning_goal", "").casefold(),
        )
    )


def check_pair(standard, supported, plan, answer=""):
    if chronological(plan) and re.fullmatch(r"\s*\d{3,4}[. ]*", answer):
        return "Sıralama sorusuna tek yıl ile cevap verilemez. İki olayı sırayla yaz."

    def words(s):
        return sorted(re.findall(r"\w+", s.casefold()))

    if words(standard) == words(supported):
        return "Sözcük sırasını değiştirmek yeterli değil. Destekli soruya bir ara adım ekle."
    a, b = numbers(standard), numbers(supported)
    if a != b or a - set(plan["source_numbers"]):
        return "Her iki soruda aynı kaynak sayılarını kullan. Adımları numaralandırma."
    return None


def check_draft(task, draft):
    fixed = task.get("fixed_pair")
    if not fixed:
        for fact in task["pedagogical_plan"]["protected_facts"]:
            if not any(fact in pair.evidence for pair in draft.pairs):
                return "Korunacak her ifade en az bir sorunun kaynak alıntısında aynen geçmeli."
    for pair in draft.pairs:
        if fixed:
            if any(
                getattr(pair, k) != fixed[k] for k in ("answer", "evidence", "block")
            ):
                return "Tek soru yenilenirken ortak yanıt ve kaynak değişemez."
            other = "standard" if task["variant_kind"] == "supported" else "supported"
            setattr(pair, other, fixed["peer_prompt"])
        error = check_pair(
            pair.standard, pair.supported, task["pedagogical_plan"], pair.answer
        )
        if error:
            return error


def ensure(rev):
    # Legacy records are paired only by their original unique order, never by text.
    if rev.get("pedagogical_plan"):
        return
    entries = [i for v in rev["variants"] for i in v["items"]]
    ids = {}
    for item in entries:
        item["family_id"] = ids.setdefault(item["order"], str(uuid4()))
    excerpts = [r["excerpt"] for i in entries for r in i["source_refs"]]
    rev["pedagogical_plan"] = create(rev, [{"text": s} for s in excerpts])


def pair_errors(rev):
    families = {}
    for v in rev["variants"]:
        for item in v["items"]:
            families.setdefault(item["family_id"], []).append((v["kind"], item))
    for family in families.values():
        if len(family) != 2 or {k for k, _ in family} != {"standard", "supported"}:
            yield family[0], "İki sürümün soru eşleşmesi eksik."
            continue
        (_, a), (_, b) = family
        if (
            a["source_refs"] != b["source_refs"]
            or a["teacher_answer"] != b["teacher_answer"]
        ):
            yield family[-1], "Eş soruların kaynağı ve öğretmen yanıtı aynı olmalı."
        else:
            error = check_pair(
                a["prompt"], b["prompt"], rev["pedagogical_plan"], a["teacher_answer"]
            )
            if error:
                yield family[-1], error

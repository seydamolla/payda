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
            folded(plan.get("learning_goal", "")),
        )
    )


def folded(text):
    return text.translate(str.maketrans("İI", "iı")).casefold()


YEAR = re.compile(r"\b([12]\d{3})\s+yılında\b", re.I)


def dated_sentences(text):
    if len(text) > 290 or re.search(
        r"[?!؟]|\b(?:MÖ|M\.Ö\.|önce|sonra|ardından)\b", text, re.I
    ):
        return None
    clauses = re.split(r"(?<=\.)\s+", text.strip())
    if len(clauses) != 2:
        return None
    events = {}
    for sentence in clauses:
        dates = YEAR.findall(sentence)
        if len(dates) != 1 or len(numbers(sentence)) != 1 or not sentence.endswith("."):
            return None
        events[dates[0]] = sentence
    return events if len(events) == 2 else None


def topic_stems(text):
    skip = {"hangi", "hangisi", "neden", "nasıl", "nedir", "sonra", "önce"}
    return {w[:4] for w in re.findall(r"\w{4,}", text) if w not in skip}


def check_pair(standard, supported, plan, answer="", evidence=None):
    if chronological(plan):
        events = dated_sentences(evidence or "")
        if events:
            years = re.findall(r"\b[12]\d{3}\b", answer)
            if years != sorted(events):
                return (
                    "İki olayın yılını da en eskiden en yeniye doğru cevapta belirtin."
                )
            if any(not set(events) <= numbers(s) for s in (standard, supported)):
                return "İki olayın tarihlerini de soru metnine ekleyin."
        for text in (standard, supported):
            if re.search(
                r"\b(?:ve sonra|ardından|daha sonra|sonrasında)\b(?!\s*[?؟])",
                folded(text),
            ):
                return "Olayları sıralı anlatma. İki olayın adını ayrı verip sıralarını sor."

    if chronological(plan) and re.fullmatch(r"\s*\d{3,4}[. ]*", answer):
        return "Sıralama sorusuna tek yıl ile cevap verilemez. İki olayı sırayla yaz."

    def words(s):
        return sorted(re.findall(r"\w+", s.casefold()))

    if words(standard) == words(supported):
        return "Sözcük sırasını değiştirmek yeterli değil. Destekli soruya bir ara adım ekle."
    a, b = numbers(standard), numbers(supported)
    allowed = set(plan["source_numbers"])
    if evidence is not None:
        allowed &= numbers(evidence)
    if a != b or a - allowed:
        return "Her iki soruda aynı sayıları kullan ve alıntıda bu sayıların geçtiğini doğrula. Adımları numaralandırma."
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
            pair.standard,
            pair.supported,
            task["pedagogical_plan"],
            pair.answer,
            pair.evidence,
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


def validate_structure(project, rev):
    variants = rev["variants"]
    entries = [i for v in variants for i in v["items"]]
    count = project["question_count"]
    if (
        len(variants) != 2
        or {v["kind"] for v in variants} != {"standard", "supported"}
        or len(entries) != 2 * count
        or len({i["id"] for i in entries}) != 2 * count
        or any(
            not i.get("family_id") or not i["teacher_answer"].strip() for i in entries
        )
        or any({i["order"] for i in v["items"]} != set(range(count)) for v in variants)
        or rev["learning_goal"] != rev["pedagogical_plan"]["learning_goal"]
    ):
        raise HTTPException(
            409,
            "Sürümde eksik veya çakışan soru, hedef ya da kimlik var. Yeniden üretin.",
        )


def alignment_warnings(rev):
    """Clues only, never a semantic score. A teacher may dismiss a false positive."""
    generic_hint = re.compile(
        r"(?:(?:nedeni|nedenini|soruyu|cevabı|yanıtı|bunu|metni|biraz|önce|"
        r"sonra|yalnız|yalnızca|sadece|doğru|dikkatli|dikkatlice|dikkatle|"
        r"iyice|iyi|tekrar|yeniden|daha|lütfen|bir|kez|kere|defa|"
        r"düşünerek|adım|şekilde|biçimde)\s+)*"
        r"(?:düşün(?:ün|ünüz)?|oku(?:yun|yunuz)?|bul(?:un|unuz)?|"
        r"çöz(?:ün|ünüz)?|incele(?:yin|yiniz)?|cevapla(?:yın|yınız)?|yanıtla(?:yın|yınız)?)"
    )
    standard = {
        i["family_id"]: i
        for v in rev["variants"]
        if v["kind"] == "standard"
        for i in v["items"]
    }
    warnings = {}
    for v in rev["variants"]:
        if v["kind"] != "supported":
            continue
        for i in v["items"]:
            peer = standard.get(i["family_id"])
            if not peer:
                continue
            a, b = folded(peer["prompt"]), folded(i["prompt"])
            if a in b:
                hint = b.replace(a, "").strip(" .!")
                steps = [
                    s.strip()
                    for s in re.split(r"[.!;,]+|\bve\b", hint)
                    if s.strip()
                ]
                if steps and all(generic_hint.fullmatch(step) for step in steps):
                    warnings[i["id"]] = (
                        "İpucu yalnız genel bir öneri içeriyor. Somut bir ara adım ekleyin."
                    )
                continue
            left, right = topic_stems(a), topic_stems(b)
            if left and right and left.isdisjoint(right):
                warnings[i["id"]] = (
                    "İki sürümün ortak konu sözcüğü bulunamadı. Soruların aynı beceriyi ölçtüğünü kontrol edin."
                )
    return warnings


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
            a["order"] != b["order"]
            or a["source_refs"] != b["source_refs"]
            or a["teacher_answer"] != b["teacher_answer"]
        ):
            yield family[-1], "Eş soruların kaynağı ve öğretmen yanıtı aynı olmalı."
        else:
            error = check_pair(
                a["prompt"],
                b["prompt"],
                rev["pedagogical_plan"],
                a["teacher_answer"],
                " ".join(r["excerpt"] for r in a["source_refs"]),
            )
            if error:
                yield family[-1], error

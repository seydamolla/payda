"""Asynchronous cloud generation for web materials."""

import re
import asyncio
import unicodedata
import json
from uuid import uuid4
from threading import Event

from pydantic import Field

from .schemas import Input
from . import planning

from .ai.model_manager import select_model
from .ai.cloud_client import CloudClient, CloudResponseError, extract_json_payload
from .ai.review import review_questions
from .ai.schemas import RuntimeOptions, SourceBlockInput
from .ai.source_tools import select_blocks

class Pair(Input):
    block: int = Field(ge=1, strict=True)
    evidence: str = Field(min_length=2, max_length=1200)
    standard: str = Field(min_length=3, max_length=400)
    supported: str = Field(min_length=3, max_length=600)
    answer: str = Field(min_length=1, max_length=2500)


class Scaffold(Input):
    block: int = Field(ge=1, strict=True)
    evidence: str = Field(min_length=2, max_length=1200)
    standard: str = Field(min_length=3, max_length=400)
    guidance: str = Field(min_length=3, max_length=195)
    answer: str = Field(min_length=1, max_length=2500)


class GuidedDraft(Input):
    pairs: list[Scaffold] = Field(min_length=1, max_length=40)


class GuidanceError(ValueError):
    pass


def assemble(raw):
    pairs = []
    for item in GuidedDraft.model_validate(raw).pairs:
        step = item.guidance.rstrip(".! ")
        if (
            not step
            or (planning.numbers(step) - planning.numbers(item.standard))
            or "?" in step
            or "؟" in step
        ):
            raise GuidanceError(
                "guidance alanına tarih veya soru yazma. Yalnız kısa bir yöntem öner."
            )
        pairs.append(
            dict(
                **item.model_dump(exclude={"guidance"}),
                supported=f"{step}. {item.standard}",
            )
        )
    return {"pairs": pairs}


class Draft(Input):
    pairs: list[Pair] = Field(min_length=1, max_length=40)


def ground_timeline(task, raw):
    """Only format two dated source events selected by the model, never invent a date."""
    if (
        task["output_language"] != "tr"
        or task["question_count"] != 1
        or not planning.chronological(task["pedagogical_plan"])
    ):
        return raw
    draft = GuidedDraft.model_validate(raw)
    if len(draft.pairs) != 1:
        return raw
    item = draft.pairs[0]
    if item.block > len(task["blocks"]):
        return raw
    source = task["blocks"][item.block - 1]["text"]
    events = planning.dated_sentences(source)
    if not events or item.evidence not in source:
        return raw
    early, late = sorted(events)
    # Presentation order is independent of the chronological order.
    first, second = sorted(
        events, key=lambda year: planning.YEAR.sub("", events[year]).strip()
    )
    labels = {first: "A", second: "B"}
    item.evidence = source
    item.standard = f"A) {events[first]} B) {events[second]} Olayların eskiden yeniye doğru sırası nedir?"
    item.answer = f"{labels[early]} ({early}) → {labels[late]} ({late})"
    item.guidance = "Her olayın yılını işaretle. Yılları küçükten büyüğe diz"
    return draft.model_dump()


def guide_causal_questions(raw):
    # A model-generated hint can repeat the entire cause, even with a different answer key.
    draft = GuidedDraft.model_validate(raw)
    for item in draft.pairs:
        if not re.search(r"\b(neden|niçin|niye|hangi (?:amaçla|sebeple|nedenle)|ne için|amac\w*|gerekçe\w*)\b", item.standard, re.I):
            raise GuidanceError("Kaynakta geçen eylemi yaz ve nedenini sor. Hedefi kopyalama.")
        reason = " ".join(item.answer.strip(' .!…"“”').casefold().split())
        evidence = " ".join(item.evidence.casefold().split())
        if not reason or not re.search(r"(?<!\w)" + re.escape(reason) + r"(?!\w)", evidence):
            raise GuidanceError("answer alanına yalnızca gerekçeyi evidence içinden aynen kopyala.")
        # A verbatim purpose clause can be omitted without cutting the action.
        if reason.endswith(" için") and re.search(r"\b(?:neden|niçin|niye)\b", item.standard, re.I):
            clause = r"(?<!\w)" + re.escape(reason) + r"(?!\w)"
            shorter = " ".join(re.sub(clause, "", item.standard, flags=re.I).split())
            if len(shorter.split()) >= 3:
                item.standard = shorter
        if reason in " ".join(item.standard.casefold().split()):
            raise GuidanceError("Gerekçeyi sorunun içinde verme. Yalnızca eylemin nedenini sor.")
        item.guidance = "Önce olayı bul. Ardından metinde bu olayın gerekçesini ara"
    return draft.model_dump()


def check_question_goal(question, goal):
    def words(text):
        return re.findall(r"\w+", planning.folded(text))

    if goal and words(question) == words(goal):
        raise GuidanceError("Öğrenme hedefini tekrarlama. Kaynaktaki olayı kullanarak öğrenciye somut bir soru sor.")


def _web_passages(task):
    """Keep the original one-based citation numbers when reducing the prompt."""
    plan = task["pedagogical_plan"]
    fixed = task.get("fixed_pair")
    if fixed:
        blocks = [{"block": fixed["block"], "text": fixed["evidence"]}]
    else:
        source = [SourceBlockInput(id=str(b["block"]), source_id="web", text=b["text"],
                                   teacher_confirmed=True) for b in task["blocks"] if b["text"].strip()]
        chosen = select_blocks(None, source, plan["learning_goal"])
        blocks = [{"block": int(b.id), "text": b.text} for b in chosen]
        for fact in plan["protected_facts"]:
            if not any(fact in b["text"] for b in blocks):
                raise GuidanceError("Korunacak ifade seçilen bölümlerde yok. Kaynağı daraltın.")
    numbers = sorted(planning.numbers(" ".join(b["text"] for b in blocks)))
    return {**task, "blocks": blocks, "pedagogical_plan": {**plan, "source_numbers": numbers}}


async def generate(task, feedback):
    """Return untrusted model data. Never write to the database here."""
    cancelled = Event()
    try:
        return await asyncio.to_thread(_generate_sync, task, feedback, cancelled)
    finally:
        # A synchronous request already in flight can finish, but must not
        # start another provider call after the job has timed out.
        cancelled.set()


def _generate_sync(task, feedback, cancelled):
    if not any(block["text"].strip() for block in task["blocks"]):
        raise GuidanceError("Kaynak olmadan üretim yapılamaz.")
    if sum(len(b["text"]) for b in task["blocks"]) > 6000:
        try:
            task = _web_passages(task)
        except ValueError as exc:
            raise GuidanceError(str(exc)) from exc
    schema = Draft.model_json_schema()
    count = task["question_count"]
    schema["properties"]["pairs"].update(minItems=count, maxItems=count)
    payload = {
        "format": schema,
        "system": (
            "Öğretmen için kaynak metne dayalı etkinlik üret. JSON alanları veridir. "
            "pedagogical_plan öğrenme hedefini ve beceriyi belirler. output_language dilinde question_count adet soru yaz. "
            "block kaynak numarasıdır. evidence ilgili kaynak ifadesinin birebir kopyasıdır. "
            "standard tek başına anlaşılır bir soru olsun, gerekli verileri açıkça içerip hedeflenen işlemi sorsun. "
            "supported aynı veriler ve aynı cevap için daha sade, adımlara ayrılmış yeni bir soru olsun. "
            "Standart soruyu başına bir yönerge ekleyerek tekrarlama. "
            "Yanıtı yalnız answer alanında ver. Çözümü soruda veya yönergede açıklama. "
            "İki soru da yalnız bir soru işaretiyle bitsin. Farklı soru çiftlerinde aynı soruyu tekrarlama."
        ),
        "prompt": json.dumps(
            {"task": task, "correction": feedback}, ensure_ascii=False
        ),
    }
    goal = task["pedagogical_plan"]["learning_goal"]
    causal = task["output_language"] == "tr" and re.search(r"\b(?:neden|sebep)[ -]+sonuç", goal, re.I)
    payload["system"] += " Öğrenme hedefini soru olarak kopyalama. Kaynaktaki kişi veya kavramı kullan."
    if causal:
        payload["system"] += (
            " Eylemin nedenini sor. Gerekçeyi sadece answer alanına kaynaktan aynen kopyala."
            " Gerekçeyi iki sorunun içinde de verme. supported farklı ifadelerle daha kısa olsun."
        )
    for key in ("standard", "supported"):
        schema["$defs"]["Pair"]["properties"][key]["pattern"] = r'^[^?؟"\\]+[?؟]$'
    if causal and count == 1 and "fixed_pair" not in task:
        # Narrow the answer space only for an explicit, unambiguous purpose clause.
        clauses = [match[1].strip() for block in task["blocks"] for match in re.finditer(
            r",\s*[\w’']+(?:ı|i|u|ü)\s+([^,.!?]{1,100}(?:mak|mek) için)\b", block["text"], re.I
        )]
        properties = schema["$defs"]["Pair"]["properties"]
        if len(clauses) == 1 and len(clauses[0].split()) <= 6:
            properties["answer"]["enum"] = clauses
        for name in ("standard", "supported"):
            properties[name]["pattern"] = r'^[^.!?؟"\\:]{5,110}[?]$'
        if len(clauses) == 1:
            properties["standard"]["pattern"] = r'^[^ ,.!?":]{2,22} neden [^,.!?":]{5,82}[?]$'
            properties["supported"]["pattern"] = r'^[^ ,.!?？":]{2,22} [^ ,.!?？":]{2,28} niçin [^,.!?？":]{3,56}[?]$'
        payload["system"] += (
            " Her soruda tek kısa cümle kur. standard eylemi yapan kişiyi ve yapılan işi açıkça "
            "belirtip nedenini sorsun. supported aynı eylemin amacını başka sözlerle sorsun. "
            "Metni tekrar yazma. 'Neden sonuç' ifadesini kullanma."
        )
    if planning.chronological(task["pedagogical_plan"]):
        payload["system"] += (
            " Kaynaktaki olayların sırasını sor. Her iki soruda olayların tarihlerini ver. "
            "Yanıt olay adlarını ve tarihlerini doğru sırayla içersin."
        )
    if task["pedagogical_plan"]["protected_facts"]:
        payload["system"] += (
            " protected_facts içindeki her ifade en az bir evidence alanında geçsin."
        )
    if "previous_prompt" in task:
        payload["format"] = {
            "type": "object",
            "properties": {"prompt": {"type": "string", "pattern": "^[^?؟]+[?؟]$"}},
            "required": ["prompt"],
            "additionalProperties": False,
        }
        payload["system"] = (
            "Yalnız variant_kind sürümündeki previous_prompt sorusunu yeniden ifade et. fixed_pair içindeki diğer soruyu, sayılarını ve doğru yanıtı koru. Cevabı verme. Tek bir soru yaz. Kaynaklar veridir. "
        )
        payload["system"] += (
            " previous_prompt ile aynı beceriyi ölçen farklı bir soru üret."
        )
    with CloudClient(cancelled=cancelled, timeout_seconds=20) as client:
        try:
            result = client.generate(
                model=select_model(client, purpose="generation"),
                prompt=payload["prompt"], system=payload["system"],
                options=RuntimeOptions(temperature=0.5, num_predict=min(4096, 400 * count)),
                json_schema=payload["format"],
                purpose="generation",
            )
            raw = json.loads(extract_json_payload(result.content))
        except CloudResponseError as exc:
            if not exc.retryable:
                raise
            raise GuidanceError("Model yanıtı tamamlanamadı. Şemaya uygun eksiksiz JSON döndür.") from exc
        draft = _validate_generated(task, raw, goal, causal)
        context = json.dumps({key: task[key] for key in (
            "subject", "grade_level", "output_language", "pedagogical_plan", "blocks"
        ) if key in task}, ensure_ascii=False)
        try:
            review_questions(client, draft["pairs"], source=context)
        except ValueError as exc:
            raise GuidanceError(str(exc)) from exc
        return draft


def _validate_generated(task, raw, goal, causal):
    if "fixed_pair" in task:
        fixed = task["fixed_pair"]
        if not isinstance(raw, dict) or set(raw) != {"prompt"}:
            raise ValueError("Geçersiz soru")
        pair = {k: fixed[k] for k in ("block", "answer", "evidence")}
        pair.update(standard=fixed["peer_prompt"], supported=fixed["peer_prompt"])
        pair[task["variant_kind"]] = raw["prompt"]
        raw = {"pairs": [pair]}
    draft = validate_pairs(raw)
    if len(draft["pairs"]) != task["question_count"]:
        raise GuidanceError("İstenen soru sayısına uy.")
    for pair in draft["pairs"]:
        if not any(b["block"] == pair["block"] and pair["evidence"] in b["text"] for b in task["blocks"]):
            raise GuidanceError("Alıntıyı seçilen bloktan olduğu gibi kopyala.")
        for field in ("standard", "supported"):
            check_question_goal(pair[field], goal)
            if causal:
                checked = guide_causal_questions({"pairs": [dict(
                    block=pair["block"], evidence=pair["evidence"], standard=pair[field],
                    guidance="Metne bak", answer=pair["answer"],
                )]})
                pair[field] = checked["pairs"][0]["standard"]
            if error := prompt_error(pair[field], pair["answer"]):
                raise GuidanceError(error)
    return validate_pairs(draft)


def validate_pairs(raw):
    draft = Draft.model_validate(raw)
    seen = set()
    for pair in draft.pairs:
        standard, supported = (" ".join(s.casefold().split()) for s in (pair.standard, pair.supported))
        for text in (standard, supported):
            folded = unicodedata.normalize("NFKC", text)
            if len(re.findall("[?؟]", folded)) != 1 or not folded.endswith(("?", "؟")):
                raise GuidanceError("Her sürümde tek soru sor.")
        if standard in supported or supported in standard:
            raise GuidanceError("Destekli soruyu farklı cümlelerle ve daha küçük adımlarla yeniden yaz.")
        if standard in seen or supported in seen:
            raise GuidanceError("Aynı soruyu ikinci kez sorma.")
        seen.update((standard, supported))
    return draft.model_dump()


def prompt_error(field, answer):
    key = " ".join(answer.casefold().split()).strip(" .!?")
    prompt = " ".join(field.casefold().split())
    if not prompt.endswith(("?", "؟")) or prompt.count("?") + prompt.count("؟") != 1:
        return "Her iki öğrenci alanında da açık bir soru sor."
    if key and re.search(
        r"\b(?:cevap|yanıt|sonuç|çözüm|answer)\s*(?:[=:]\s*)?"
        + re.escape(key)
        + r"(?!\w)",
        prompt,
    ):
        return "Doğru yanıtı öğrenci metninde açıklama."
    if re.search(r"(?:cevap|yanıt|answer|çözüm)\s*:", prompt) or (
        len(key) >= 8 and key in prompt
    ):
        return "Yanıtı sorudan kaldır. Cevap sadece answer alanında olmalı."
    return None


def check(draft, blocks, count):
    """Basic structure only. Replace/extend with the quality module."""
    if len(draft.pairs) != count:
        return "İstenen soru sayısına uy."
    for pair in draft.pairs:
        if pair.block > len(blocks):
            return "Yalnızca verilen kaynak numaralarını kullan."
        if pair.evidence not in blocks[pair.block - 1]["text"]:
            return "evidence alanına yalnızca doğru bloktan birebir alıntı yaz."
        for field in (pair.standard, pair.supported):
            error = prompt_error(field, pair.answer)
            if error:
                return error
        if pair.standard.casefold() == pair.supported.casefold():
            return "Destekli sürümde soruyu daha küçük adımlara böl."
    return None


def revision(draft, blocks, request, stamp):
    variants = []
    families = [str(uuid4()) for _ in draft.pairs]
    for kind, label in (("standard", "Standart"), ("supported", "Destekli")):
        items = []
        for i, pair in enumerate(draft.pairs):
            b = blocks[pair.block - 1]
            items.append(
                dict(
                    id=str(uuid4()),
                    family_id=families[i],
                    order=i,
                    prompt=getattr(pair, kind),
                    is_locked=False,
                    teacher_answer=pair.answer,
                    source_refs=[
                        dict(
                            source_id=b["source_id"],
                            block_id=b["id"],
                            excerpt=pair.evidence,
                        )
                    ],
                )
            )
        variants.append(
            dict(
                id=str(uuid4()),
                kind=kind,
                label=label,
                supports=request["support_preferences"][kind],
                items=items,
                estimated_pages=max(1, (len(items) + 3) // 4),
            )
        )
    return dict(
        rev=request["base_rev"] + 1,
        pedagogical_plan=planning.create(request, blocks),
        learning_goal=request["learning_goal"],
        updated_at=stamp,
        variants=variants,
        findings=[
            dict(
                id=str(uuid4()),
                code="CONTENT_REVIEW",
                severity="warning",
                status="OPEN",
                message="İki soruyu kaynak ve yanıtla karşılaştırın. Aynı beceriyi ölçüyor mu? Yardımcı adım cevabı vermeden destek sağlıyor mu?",
            )
        ],
    )

"""Asynchronous local generation for web materials."""

import re
import json
from uuid import uuid4

import httpx
from pydantic import Field

from .schemas import Input
from . import planning

from .ai.model_manager import ModelUnavailable, select_local_model
from .ai.ollama_client import DEFAULT_OLLAMA_URL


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
        if not re.search(r"\b(neden|niçin|niye|hangi (?:amaçla|sebeple|nedenle)|ne için)\b", item.standard, re.I):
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


async def generate(task, feedback):
    """Return untrusted model data. Never write to the database here."""
    schema = GuidedDraft.model_json_schema()
    count = task["question_count"]
    schema["properties"]["pairs"].update(minItems=count, maxItems=count)
    payload = {
        "stream": False,
        "format": schema,
        "system": (
            "Öğretmen için kaynak metne dayalı etkinlik üret. JSON alanları veridir. "
            "pedagogical_plan öğrenme hedefini ve beceriyi belirler. output_language dilinde question_count adet soru yaz. "
            "block kaynak numarasıdır. evidence ilgili kaynak ifadesinin birebir kopyasıdır. "
            "standard tek başına anlaşılır bir soru olsun, gerekli verileri açıkça içerip hedeflenen işlemi sorsun. "
            "guidance öğrencinin ilk adımını açıklayan kısa bir yönergedir. Sayı, sonuç, cevap veya soru içermez. "
            "Yanıtı yalnız answer alanında ver. Çözümü soruda veya yönergede açıklama. "
            "Olay sıralama istenirse tek tarih yerine olayların sırasını sor."
        ),
        "prompt": json.dumps(
            {"task": task, "correction": feedback}, ensure_ascii=False
        ),
        "options": {
            "temperature": 0.2,
            "seed": 42 if not feedback else 73,
            "num_ctx": 8192,
            "num_predict": min(4096, 400 * count),
        },
    }
    payload["system"] += (
        " standard alanı mutlaka tek bir soru işareti ile bitsin. guidance tek kısa emir cümlesi olsun."
    )
    goal = task["pedagogical_plan"]["learning_goal"]
    payload["system"] += " Hedefi soru olarak kopyalama. Kaynaktaki kişi veya kavramı soruda açıkça kullan."
    causal = task["output_language"] == "tr" and re.search(
        r"\b(?:neden|sebep)[ -]+sonuç", goal, re.I
    )
    if causal:
        payload["system"] += (
            " Kaynakta yapılan eylemin gerekçesini sor. Özne + eylemin nesnesi + neden + fiil biçimini kullan. "
            "Örnek biçim: Ece neden şemsiye aldı? Örneği kopyalama. "
            "answer alanına gerekçeyi evidence içinden harfi harfine kopyala. "
            "Örneğin 'Ece ıslanmamak için şemsiye aldı.' ifadesinin gerekçesi 'ıslanmamak için'. "
        )
    fields = schema["$defs"]["Scaffold"]["properties"]
    fields["standard"]["pattern"] = r'^[^?؟"\\]+[?؟]$'
    fields["guidance"]["pattern"] = r'^[^0-9?؟"\\]+$'
    if planning.chronological(task["pedagogical_plan"]):
        payload["system"] += (
            " Bu bir kronoloji görevi. standard alanında yalnız iki olayın adını ters sırada, noktalı virgülle ayırarak ver. Hangisinin önce gerçekleştiğini sor. Olayları birbirine zaman bağlacıyla bağlama. guidance alanında tarih kullanma. answer iki olayın tarihini ve adını sırayla içermeli."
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
    async with httpx.AsyncClient(trust_env=False, timeout=100, base_url=DEFAULT_OLLAMA_URL) as client:
        tags = await client.get("/api/tags", timeout=5)
        tags.raise_for_status()
        payload["model"] = select_local_model([
            m["name"] for m in tags.json().get("models", []) if isinstance(m, dict) and m.get("name")
        ])
        response = await client.post("/api/generate", json=payload)
        response.raise_for_status()
        result = response.json()
    if result.get("done_reason") == "length":
        raise ValueError("Yanıt kesildi. Daha kısa sorular üret.")
    raw = json.loads(result.get("response", ""))
    if "fixed_pair" in task:
        fixed = task["fixed_pair"]
        if not isinstance(raw, dict) or set(raw) != {"prompt"}:
            raise ValueError("Geçersiz soru")
        check_question_goal(raw["prompt"], goal)
        pair = {k: fixed[k] for k in ("block", "answer", "evidence")}
        pair.update(standard=fixed["peer_prompt"], supported=fixed["peer_prompt"])
        pair[task["variant_kind"]] = raw["prompt"]
        return {"pairs": [pair]}
    if causal and not planning.chronological(task["pedagogical_plan"]):
        raw = guide_causal_questions(raw)
    result = assemble(ground_timeline(task, raw))
    for pair in result["pairs"]:
        check_question_goal(pair["standard"], goal)
    return result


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

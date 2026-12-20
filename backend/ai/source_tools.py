"""Local, bounded retrieval. Cache keys and logs never contain the lesson text."""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
import logging
from math import fsum, isfinite, sqrt
import os
import re
from threading import Lock

from .ollama_client import OllamaClient, OllamaError

logger = logging.getLogger(__name__)
_CACHE = OrderedDict()
_LOCK = Lock()
MAX_VECTORS = 256
MAX_SOURCE = 60_000
WINDOW = 800


@dataclass(frozen=True)
class Passage:
    block_id: str
    text: str


def split_source(source: str) -> list[Passage]:
    if not source.strip() or len(source) > MAX_SOURCE:
        raise ValueError(f"Kaynak boş olamaz ve {MAX_SOURCE} karakteri aşamaz.")
    parts = []
    for paragraph in re.split(r"\n+|(?<=[.!?])\s+", source):
        text = paragraph.strip()
        while text:
            end = len(text)
            if end > WINDOW:
                end = text.rfind(" ", 0, WINDOW + 1)
                if end < 1:
                    end = WINDOW
            parts.append(Passage(f"B{len(parts)+1}", text[:end]))
            text = text[end:].strip()
    return parts


def _unit(row):
    norm = sqrt(fsum(x*x for x in row))
    if not norm or not isfinite(norm):
        raise ValueError("Geçersiz kaynak vektörü.")
    return tuple(x / norm for x in row)


def vectors(client, model, texts):
    """Cache normalized embeddings by host, model and digest. Never retain source strings."""
    keys = [(client.base_url, model, sha256(t.encode()).digest()) for t in texts]
    hits, missing = {}, {}
    with _LOCK:
        for key, text in zip(keys, texts):
            if key in _CACHE:
                hits[key] = _CACHE[key]
                _CACHE.move_to_end(key)
            else:
                missing[key] = text
    pending = list(missing)
    for start in range(0, len(pending), 16):
        batch = pending[start:start + 16]
        rows = client.embed(model, [missing[k] for k in batch])
        fresh = {k: _unit(row) for k, row in zip(batch, rows, strict=True)}
        hits.update(fresh)
        with _LOCK:
            _CACHE.update(fresh)
            while len(_CACHE) > MAX_VECTORS:
                _CACHE.popitem(last=False)
    return [hits[k] for k in keys]


def cosine(a, b):
    return fsum(x*y for x, y in zip(a, b, strict=True))


def select_embedding_model(installed):
    """Prefer BGE-M3. An explicit override (including disabling) takes precedence."""
    configured = os.getenv("PAYDA_EMBED_MODEL")
    choices = ("bge-m3:latest", "qwen3-embedding:0.6b") if configured is None else (configured.strip(),)
    for choice in choices:
        if choice and "cloud" not in choice.lower():
            for name in installed:
                if name.removesuffix(":latest") == choice.removesuffix(":latest"):
                    return name
    return None


def ranking(client, passages, goal, installed=None):
    if len(passages) < 2:
        return None
    try:
        model = select_embedding_model(installed if installed is not None else client.list_model_names())
        if not model:
            return None
        query, *rows = vectors(client, model, [goal, *(p.text for p in passages)])
        scores = [cosine(query, row) for row in rows]
        return sorted(range(len(rows)), key=scores.__getitem__, reverse=True)
    except (OllamaError, ValueError):
        logger.warning("Yerel kaynak sıralaması kullanılamıyor.")
        return None


def retrieve(client, passages, goal, budget, installed=None):
    order = ranking(client, passages, goal, installed)
    if sum(len(p.text) + 1 for p in passages) <= budget:
        return passages, order
    if not order:
        raise ValueError("Uzun kaynak için yerel embedding modeli gerekli. Metni bölün veya modeli kurun.")
    # Preserve neighboring context when a sentence starts with a pronoun.
    focus = order[:3]
    adjacent = [j for i in focus for j in (i-1, i+1)
                if 0 <= j < len(passages)]
    selected = []
    seen = set()
    for index in dict.fromkeys(focus + adjacent + order):
        text = passages[index].text
        cost = len(text) + 1
        if cost <= budget and text not in seen:
            selected.append(index)
            seen.add(text)
            budget -= cost
    if not selected:
        raise ValueError("Kaynak parçası bağlama sığmadı.")
    return [passages[i] for i in sorted(selected)], order


def source_context(client: OllamaClient, source: str, goal: str, installed=None):
    passages = split_source(source)
    full = len(source) <= 4500
    if full:
        selected, order = passages, ranking(client, passages, goal, installed)
    else:
        selected, order = retrieve(client, passages, goal, 4501, installed)
    context = {
        "kaynak": source if full else "\n".join(p.text for p in selected),
        "hedef": goal,
        "toplam_blok": len(passages),
        "seçilen": [p.block_id for p in selected],
    }
    if order:
        accepted = set(context["seçilen"])
        relevant = [passages[i].text for i in order if passages[i].block_id in accepted]
        context["ilgili_bölümler"] = list(dict.fromkeys(relevant))[:3]
    return context


def select_blocks(client, blocks, goal):
    """Keep stable original block IDs even for long single-block uploads."""
    blocks = [b for b in blocks if b.included and b.text.strip()]
    if not blocks:
        raise ValueError("En az bir dolu kaynak bloğu gerekli.")
    if sum(len(b.text) for b in blocks) > MAX_SOURCE:
        raise ValueError("Uzun belge sınırı aşıldı. İçeriği bölerek tekrar deneyin.")
    if sum(len(b.text) for b in blocks) <= 6000:
        return blocks
    passages = [Passage(b.id, p.text) for b in blocks for p in split_source(b.text)]
    selected, _ = retrieve(client, passages, goal, 5900)
    grouped = {}
    for p in selected:
        grouped.setdefault(p.block_id, []).append(p.text)
    return [b.model_copy(update={"text": "\n".join(grouped[b.id])}) for b in blocks if b.id in grouped]


def similar_pairs(client, installed, prompts):
    """Flag close paraphrases for human review. Plain intentionally repeats initial."""
    model = select_embedding_model(installed)
    if not model:
        return []
    try:
        rows = vectors(client, model, list(prompts.values()))
        return [f"{a} ve {b} benzer olabilir. Bağlamları inceleyin."
                for i, a in enumerate(prompts) for j, b in enumerate(prompts)
                if i < j and cosine(rows[i], rows[j]) >= 0.94]
    except (OllamaError, ValueError):
        return ["Anlamsal tekrar kontrolü yapılamadı. Soruları karşılaştırın."]

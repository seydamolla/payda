"""Bounded lexical source retrieval without inference services."""
from collections import Counter
from dataclasses import dataclass
from math import fsum, log, sqrt
import re

from ..quality.semantic_checker import _content_words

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


def _terms(text):
    # Match Turkish inflections with the same limited prefix tolerance as
    # source evidence checks, keeping short words and numeric facts intact.
    return Counter([word[:4] for word in _content_words(text)] + re.findall(r"\d+(?:[.,/]\d+)?", text))


def ranking(client, passages, goal, installed=None):
    if not passages:
        return None
    query = _terms(goal)
    rows = [_terms(p.text) for p in passages]
    lengths = [sum(row.values()) for row in rows]
    avg_length = sum(lengths) / len(rows) or 1
    frequencies = Counter(term for row in rows for term in row if term in query)
    weights = {term: log(1 + (len(rows) - n + 0.5) / (n + 0.5)) for term, n in frequencies.items()}
    scores = []
    for row, length in zip(rows, lengths):
        norm = 1.2 * (0.25 + 0.75 * length / avg_length)
        scores.append(fsum(weights[t] * row[t] * 2.2 / (row[t] + norm) for t in weights if row[t]))
    if not any(scores):
        return None
    return sorted(range(len(rows)), key=scores.__getitem__, reverse=True)


def retrieve(client, passages, goal, budget, installed=None, *, allow_unmatched=False):
    order = ranking(client, passages, goal, installed)
    if sum(len(p.text) + 1 for p in passages) <= budget:
        return passages, order
    if not order and allow_unmatched:
        order = list(range(len(passages)))
    if not order:
        raise ValueError("Uzun kaynakta hedefle örtüşen bölüm bulunamadı. Metni veya öğrenme hedefini daraltın.")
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


def source_context(client, source: str, goal: str, installed=None):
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


def select_blocks(client, blocks, goal, *, allow_unmatched=False):
    """Keep stable original block IDs even for long single-block uploads."""
    blocks = [b for b in blocks if b.included and b.text.strip()]
    if not blocks:
        raise ValueError("En az bir dolu kaynak bloğu gerekli.")
    if sum(len(b.text) for b in blocks) > MAX_SOURCE:
        raise ValueError("Uzun belge sınırı aşıldı. İçeriği bölerek tekrar deneyin.")
    if sum(len(b.text) for b in blocks) <= 6000:
        return blocks
    passages = [Passage(b.id, p.text) for b in blocks for p in split_source(b.text)]
    selected, _ = retrieve(client, passages, goal, 5900, allow_unmatched=allow_unmatched)
    grouped = {}
    for p in selected:
        grouped.setdefault(p.block_id, []).append(p.text)
    return [b.model_copy(update={"text": "\n".join(grouped[b.id])}) for b in blocks if b.id in grouped]


def similar_pairs(client, installed, prompts):
    """Flag close lexical duplicates for human review."""
    rows = [_terms(prompt) for prompt in prompts.values()]
    norms = [sqrt(fsum(count * count for count in row.values())) for row in rows]
    notes = []
    for i, a in enumerate(prompts):
        for j, b in enumerate(prompts):
            if i >= j or not norms[i] or not norms[j]:
                continue
            score = fsum(count * rows[j][word] for word, count in rows[i].items()) / (norms[i] * norms[j])
            if score >= 0.94:
                notes.append(f"{a} ve {b} benzer olabilir. Bağlamları inceleyin.")
    return notes

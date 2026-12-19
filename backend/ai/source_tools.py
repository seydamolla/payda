"""Local retrieval for workshop generation. Never discard an unranked passage."""

import logging
import os
import re
from math import fsum

from .ollama_client import OllamaClient, OllamaError

logger = logging.getLogger(__name__)


def source_context(client: OllamaClient, source: str, goal: str) -> dict:
    context = {"kaynak": source, "hedef": goal}
    paragraphs = [
        p.strip() for p in re.split(r"\n+|(?<=[.!?])\s+", source) if p.strip()
    ]
    if len(paragraphs) >= 3:
        # Preserve source order and sentence boundaries. Each group is a suggestion,
        # not permission to add facts absent from the full source.
        n = len(paragraphs)
        context["odak"] = {
            step: " ".join(paragraphs[(n * i + 2) // 3 : (n * (i + 1) + 2) // 3])[:500]
            for i, step in enumerate(("initial", "probe", "transfer"))
        }
    model = os.getenv("PAYDA_EMBED_MODEL", "qwen3-embedding:0.6b").strip()
    if not model or not 2 <= len(paragraphs) <= 64 or "cloud" in model.lower():
        return context
    try:
        if model not in client.list_model_names():
            return context
        query, *rows = client.embed(model, [goal, *paragraphs])
    except OllamaError:
        logger.warning("Yerel kaynak sıralaması kullanılamıyor. Tam metin korunuyor.")
        return context
    scores = [fsum(a * b for a, b in zip(query, row, strict=True)) for row in rows]
    ranked = sorted(range(len(rows)), key=scores.__getitem__, reverse=True)
    context["ilgili_bölümler"] = [paragraphs[i][:300] for i in ranked[:3]]
    return context

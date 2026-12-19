"""Run with python -m tests.ollama_grounding_probe. Only synthetic local records."""

import json
from difflib import SequenceMatcher
from itertools import combinations

from pydantic import BaseModel

from backend.ai.ollama_client import OllamaClient
from backend.ai.schemas import OllamaRuntimeOptions
from backend.tutor import _local_model, _normalize


class Response(BaseModel):
    evidence: str
    question: str
    answer: str


def measure(client, model):
    def ask(source, seed):
        item, metrics = client.generate_structured(
            model=model,
            response_model=Response,
            system=(
                "Yalnız bu kurmaca kayda dayan. Kaynaktan kısa birebir kanıt al. "
                "Aracın iniş noktasını soran Türkçe bir soru yaz. Yanıt yalnız yer adı olsun. "
                "Kaynak yoksa evidence, question ve answer alanlarını boş bırak."
            ),
            prompt=json.dumps({"kaynak": source}, ensure_ascii=False),
            options=OllamaRuntimeOptions(
                temperature=0.5, seed=seed, num_ctx=4096, num_predict=200
            ),
        )
        return item, metrics.prompt_tokens

    a = "Beyaz gözlem aracı hareketini tamamlayıp Koralya bölgesine indi."
    b = a.replace("Koralya", "Dernova")
    drafts = [ask(a, n) for n in range(5)]
    changed, _ = ask(b, 0)
    blank, _ = ask("", 0)
    questions = [_normalize(item.question) for item, _ in drafts]
    ratios = [
        SequenceMatcher(None, x, y).ratio() for x, y in combinations(questions, 2)
    ]
    return {
        "model": model,
        "source_followed": all(
            item.evidence.strip()
            and item.evidence in source
            and _normalize(item.answer) == expected
            for item, source, expected in [
                *((draft, a, "koralya") for draft, _ in drafts),
                (changed, b, "dernova"),
            ]
        ),
        "abstained_without_source": not any(
            v.strip() for v in blank.model_dump().values()
        ),
        "distinct_questions": len(set(questions)),
        "mean_similarity": round(sum(ratios) / len(ratios), 3),
        "prompt_tokens": [n for _, n in drafts],
    }


if __name__ == "__main__":
    with OllamaClient() as client:
        report = measure(client, _local_model(client))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if (
        not report["source_followed"]
        or not report["abstained_without_source"]
        or report["distinct_questions"] < 2
    ):
        raise SystemExit(1)

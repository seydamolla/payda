"""Offline evaluation of duplicate vs distinct Turkish question pairs.

Usage: python -m tests.hasan_eval [--dataset PATH] [--human-labels PATH]
                                  [--embedding-scores PATH]
Human labels: {"labels": {"pair-id": "duplicate" or "distinct", ...}}.
Embedding scores: {"model": "model and version", "scores": {"pair-id": cosine, ...}}.
Both inputs must contain exactly the dataset IDs. Higher scores mean more similar.
Thresholds are chosen on development sources only, minimizing balanced error,
then false accepts, then preferring the higher threshold on ties.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from pathlib import Path

DEFAULT_DATASET = Path(__file__).resolve().parents[1] / "examples" / "hasan_similarity.json"
LABELS = {"duplicate", "distinct"}
SPLITS = ("dev", "test")


def _read(path):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{path.name}: duplicate JSON key {key!r}")
            result[key] = value
        return result

    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: expected a JSON object")
    return data


def _normalize(text):
    return unicodedata.normalize("NFC", text).replace("I", "ı").replace("İ", "i").casefold()


def lexical_similarity(left, right):
    """Jaccard similarity of Turkish-normalized word and number tokens."""
    left_tokens = set(re.findall(r"[^\W_]+", _normalize(left)))
    right_tokens = set(re.findall(r"[^\W_]+", _normalize(right)))
    union = left_tokens | right_tokens
    return len(left_tokens & right_tokens) / len(union) if union else 0.0


def _load_dataset(path):
    data = _read(path)
    cases = data.get("cases")
    if data.get("schema_version") != 1 or data.get("provenance") != "synthetic" or not isinstance(cases, list):
        raise ValueError("dataset: expected schema_version 1 and synthetic cases")
    seen_ids = set()
    source_groups = {}
    text_splits = {}
    required = ("id", "source_id", "source_text", "subject", "split", "left", "right", "expected")
    for row in cases:
        if not isinstance(row, dict) or any(not isinstance(row.get(key), str) or not row[key].strip() for key in required):
            raise ValueError("dataset: missing or invalid case fields")
        if row["expected"] not in LABELS or row["split"] not in SPLITS:
            raise ValueError(f"dataset: invalid label or split for {row['id']}")
        if row["id"] in seen_ids:
            raise ValueError(f"dataset: duplicate pair ID {row['id']}")
        seen_ids.add(row["id"])
        group = (row["source_text"], row["subject"], row["split"])
        if source_groups.setdefault(row["source_id"], group) != group:
            raise ValueError(f"dataset: inconsistent or leaked source {row['source_id']}")
        normalized_source = " ".join(_normalize(row["source_text"]).split())
        if text_splits.setdefault(normalized_source, row["split"]) != row["split"]:
            raise ValueError("dataset: source text appears in both dev and test")
    return cases


def _id_map(data, key, ids):
    values = data.get(key)
    if not isinstance(values, dict) or values.keys() != ids:
        raise ValueError(f"{key}: expected exactly the dataset pair IDs")
    return values


def _load_scores(path, ids):
    data = _read(path)
    model = data.get("model")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("embedding: model and version are required")
    values = _id_map(data, "scores", ids)
    if any(type(value) not in (int, float) or not -1 <= value <= 1 for value in values.values()):
        raise ValueError("embedding: scores must be finite cosine values in [-1, 1]")
    return model, values


def _load_human_labels(path, ids):
    values = _id_map(_read(path), "labels", ids)
    if any(not isinstance(value, str) or value not in LABELS for value in values.values()):
        raise ValueError("human labels: expected 'duplicate' or 'distinct'")
    return values


def _metrics(ids, labels, scores, threshold):
    duplicates = [key for key in ids if labels[key] == "duplicate"]
    distinct = [key for key in ids if labels[key] == "distinct"]
    if not duplicates or not distinct:
        raise ValueError("both label classes are required in each split")
    false_accept_ids = [key for key in duplicates if scores[key] < threshold]
    false_reject_ids = [key for key in distinct if scores[key] >= threshold]
    return {
        "total": len(ids),
        "duplicates": len(duplicates),
        "distinct": len(distinct),
        "false_accepts": len(false_accept_ids),
        "false_rejects": len(false_reject_ids),
        "false_accept_rate": len(false_accept_ids) / len(duplicates),
        "false_reject_rate": len(false_reject_ids) / len(distinct),
        "false_accept_ids": false_accept_ids,
        "false_reject_ids": false_reject_ids,
    }


def _choose_threshold(dev_ids, labels, scores):
    if not dev_ids:
        raise ValueError("development split is empty")
    candidates = {scores[key] for key in dev_ids}
    # Include the decision that accepts every pair as distinct.
    candidates.add(math.nextafter(max(candidates), math.inf))

    def error(threshold):
        m = _metrics(dev_ids, labels, scores, threshold)
        balanced_error = m["false_accepts"] * m["distinct"] + m["false_rejects"] * m["duplicates"]
        return balanced_error, m["false_accepts"], -threshold

    return min(candidates, key=error)


def _evaluate(split_ids, labels, model, scores):
    threshold = _choose_threshold(split_ids["dev"], labels, scores)
    return {
        "model": model,
        "threshold": threshold,
        "threshold_selected_on": "dev",
        **{split: _metrics(split_ids[split], labels, scores, threshold) for split in SPLITS},
    }


def _compare(split_ids, labels, models):
    lexical = _evaluate(split_ids, labels, *models["lexical"])
    embedding = _evaluate(split_ids, labels, *models["embedding"]) if models["embedding"] else None
    comparison = None
    if embedding is not None:
        comparison = {}
        for metric in ("false_accepts", "false_rejects"):
            comparison[f"test_{metric}_delta_embedding_minus_lexical"] = embedding["test"][metric] - lexical["test"][metric]
        baseline_errors = set(lexical["test"]["false_accept_ids"] + lexical["test"]["false_reject_ids"])
        embedding_errors = set(embedding["test"]["false_accept_ids"] + embedding["test"]["false_reject_ids"])
        comparison["test_fixed_ids"] = sorted(baseline_errors - embedding_errors)
        comparison["test_regressed_ids"] = sorted(embedding_errors - baseline_errors)
    return {"lexical": lexical, "embedding": embedding, "comparison": comparison}


def evaluate(dataset, human_labels=None, embedding_scores=None):
    cases = _load_dataset(dataset)
    split_ids = {split: [row["id"] for row in cases if row["split"] == split] for split in SPLITS}
    labels = {row["id"]: row["expected"] for row in cases}
    lexical_scores = {row["id"]: lexical_similarity(row["left"], row["right"]) for row in cases}
    models = {"lexical": ("turkish-token-jaccard-v1", lexical_scores), "embedding": None}
    if embedding_scores is not None:
        try:
            models["embedding"] = _load_scores(embedding_scores, labels.keys())
        except ValueError as exc:
            raise ValueError(f"embedding: {exc}") from exc
    report = {
        "provenance": "synthetic",
        "decision": "score >= threshold flags duplicate",
        "false_accept": "duplicate accepted as distinct",
        "false_reject": "distinct rejected as duplicate",
        "splits": {
            split: {"pairs": len(split_ids[split]), "sources": len({row["source_id"] for row in cases if row["split"] == split})}
            for split in SPLITS
        },
        "synthetic_labels": _compare(split_ids, labels, models),
        "human_labels": None,
    }
    if human_labels is not None:
        human = _load_human_labels(human_labels, labels.keys())
        report["human_labels"] = {
            "provenance": "externally_supplied_labels",
            "disagreements_with_synthetic_ids": [key for key in labels if labels[key] != human[key]],
            **_compare(split_ids, human, models),
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--human-labels", type=Path)
    parser.add_argument("--embedding-scores", type=Path)
    args = parser.parse_args()
    try:
        report = evaluate(args.dataset, args.human_labels, args.embedding_scores)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

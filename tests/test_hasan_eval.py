"""Offline checks for the synthetic question-similarity benchmark."""
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "examples" / "hasan_similarity.json"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "tests.hasan_eval", *map(str, args)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        timeout=20,
    )


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_dataset_has_new_independent_sources_and_both_labels():
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["provenance"] == "synthetic"
    sources = defaultdict(list)
    subjects = defaultdict(set)
    ids = set()
    for case in data["cases"]:
        assert case["id"] not in ids
        ids.add(case["id"])
        sources[case["source_id"]].append(case)
        subjects[case["subject"]].add(case["source_id"])
        assert case["left"] != case["right"]
        assert all(case[k].strip() for k in ("source_text", "left", "right"))
    assert len(subjects) >= 6
    assert all(len(source_ids) >= 5 for source_ids in subjects.values())
    assert len({rows[0]["source_text"] for rows in sources.values()}) == len(sources)
    for source_ids in subjects.values():
        assert {sources[s][0]["split"] for s in source_ids} == {"dev", "test"}
    for rows in sources.values():
        assert len({(x["split"], x["subject"], x["source_text"]) for x in rows}) == 1
        assert {x["expected"] for x in rows} == {"duplicate", "distinct"}


def test_cli_reports_held_out_lexical_metrics_without_claiming_model_data():
    result = run_cli()
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["provenance"] == "synthetic"
    assert report["splits"] == {"dev": {"sources": 18, "pairs": 36}, "test": {"sources": 12, "pairs": 24}}
    assert report["human_labels"] is None
    assert report["synthetic_labels"]["embedding"] is None
    lexical = report["synthetic_labels"]["lexical"]
    assert lexical["threshold_selected_on"] == "dev"
    assert lexical["test"]["total"] == 24
    assert lexical["test"]["duplicates"] == lexical["test"]["distinct"] == 12
    assert len(lexical["test"]["false_accept_ids"]) == lexical["test"]["false_accepts"]
    assert len(lexical["test"]["false_reject_ids"]) == lexical["test"]["false_rejects"]


@pytest.fixture
def tiny_data(tmp_path):
    cases = [
        {
            "id": case_id, "source_id": split, "subject": "Fen Bilimleri",
            "split": split, "source_text": f"{split} konusu.",
            "left": "IŞIK nedir?", "right": "ışık nedir!" if label == "duplicate" else "Ses nedir?",
            "expected": label,
        }
        for case_id, split, label in (
            ("d1", "dev", "duplicate"), ("d2", "dev", "distinct"),
            ("t1", "test", "duplicate"), ("t2", "test", "distinct"),
        )
    ]
    dataset = {"schema_version": 1, "provenance": "synthetic", "cases": cases}
    return write_json(tmp_path / "data.json", dataset), dataset


def test_embedding_threshold_is_selected_from_dev_and_reports_both_errors(tmp_path, tiny_data):
    dataset_path, _ = tiny_data
    scores = {"model": "unit-test-fixture", "scores": {"d1": 0.7, "d2": 0.2, "t1": 0.3, "t2": 0.8}}
    score_path = write_json(tmp_path / "scores.json", scores)
    result = run_cli("--dataset", dataset_path, "--embedding-scores", score_path)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)["synthetic_labels"]
    assert report["lexical"]["test"]["false_accepts"] == 0
    assert report["lexical"]["test"]["false_rejects"] == 0
    embedding = report["embedding"]
    assert embedding["model"] == "unit-test-fixture"
    assert embedding["threshold"] == 0.7
    assert embedding["dev"]["false_accepts"] == embedding["dev"]["false_rejects"] == 0
    assert embedding["test"]["false_accept_ids"] == ["t1"]
    assert embedding["test"]["false_reject_ids"] == ["t2"]
    assert embedding["test"]["false_accept_rate"] == embedding["test"]["false_reject_rate"] == 1.0
    assert report["comparison"] == {
        "test_false_accepts_delta_embedding_minus_lexical": 1,
        "test_false_rejects_delta_embedding_minus_lexical": 1,
        "test_fixed_ids": [],
        "test_regressed_ids": ["t1", "t2"],
    }


def test_human_labels_are_loaded_separately(tmp_path, tiny_data):
    dataset_path, _ = tiny_data
    labels = {"d1": "duplicate", "d2": "distinct", "t1": "distinct", "t2": "duplicate"}
    label_path = write_json(tmp_path / "labels.json", {"labels": labels})
    result = run_cli("--dataset", dataset_path, "--human-labels", label_path)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["synthetic_labels"]["lexical"]["test"]["false_accepts"] == 0
    human = report["human_labels"]["lexical"]["test"]
    assert human["false_accept_ids"] == ["t2"]
    assert human["false_reject_ids"] == ["t1"]


@pytest.mark.parametrize("scores", [
    {"d1": 0.5},
    {"d1": 0.5, "d2": 0.0, "t1": float("nan"), "t2": 0.4},
    {"d1": 0.5, "d2": 0.0, "t1": 1.1, "t2": 0.4},
    {"d1": 0.5, "d2": 0.0, "t1": True, "t2": 0.4},
])
def test_rejects_incomplete_or_invalid_embedding_scores(tmp_path, tiny_data, scores):
    dataset_path, _ = tiny_data
    score_path = write_json(tmp_path / "scores.json", {"model": "fixture", "scores": scores})
    result = run_cli("--dataset", dataset_path, "--embedding-scores", score_path)
    assert result.returncode != 0
    assert "embedding" in result.stderr.lower()
    assert not result.stdout


def test_rejects_source_leakage_across_splits(tmp_path, tiny_data):
    dataset_path, data = tiny_data
    data["cases"][2]["source_id"] = "dev"
    data["cases"][2]["source_text"] = "dev konusu."
    write_json(dataset_path, data)
    result = run_cli("--dataset", dataset_path)
    assert result.returncode != 0
    assert "source" in result.stderr.lower()
    assert not result.stdout

"""Tests for the isolated synthetic randomized classroom simulator."""

from unittest.mock import patch

import pytest

from scripts.simulate_synthetic_class import simulate_classroom


@pytest.mark.parametrize("seed", [7, 42, 99, 2026, None])
def test_synthetic_classroom_simulation_matches_report_without_llm(seed):
    with patch(
        "backend.tutor.OllamaClient",
        side_effect=AssertionError("Sentetik simülasyon AI modelini çağırmamalı"),
    ):
        result = simulate_classroom(students=20, seed=seed)

    report = result["report"]
    assert result["synthetic"] is True
    assert report["started"] == 20
    assert report["completed"] == 20
    assert sum(report["routes"].values()) == 20
    assert set(report["routes"]) == {"reading", "strategy", "foundation", "direct"}
    assert {item["id"]: item["count"] for item in report["wrong_choices"]} == result[
        "expected_initial_tags"
    ]
    assert report["listened"] == result["expected_listened"]
    assert result["scrubbed_states_valid"] is True

    # Ensure all three authored misconception tags appeared at least once across the 6 archetypes.
    all_tags = {tag for session in result["students"] for tag in session["tags"].values()}
    assert {"Y1", "Y2", "Y3"} <= all_tags


def test_synthetic_classroom_rejects_non_local_base_url():
    with pytest.raises(ValueError, match="yerel"):
        simulate_classroom(students=6, base_url="https://example.com")

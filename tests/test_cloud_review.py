from unittest.mock import Mock

import pytest

from backend.ai.review import review_questions


def verdict(index=1, **changes):
    return dict({"index": index, "correct": True, "appropriate": True, "feedback": ""}, **changes)


def test_review_covers_every_question():
    client = Mock()
    client.reason_json.return_value = {"reviews": [verdict(2), verdict()]}
    questions = [{"prompt": "2+2?"}, {"prompt": "3+3?"}]
    review_questions(client, questions, "Toplama")
    prompt = client.reason_json.call_args.args[0]
    assert "Toplama" in prompt and "3+3?" in prompt


@pytest.mark.parametrize("result", [
    {}, {"reviews": []}, {"reviews": [verdict(), verdict()]},
    {"reviews": [verdict(True)]}, {"reviews": [verdict(correct="true")]},
    {"reviews": [verdict(2)]}, {"reviews": [None]},
])
def test_review_fails_closed(result):
    client = Mock()
    client.reason_json.return_value = result
    with pytest.raises(ValueError):
        review_questions(client, [{"prompt": "2+2?"}])


@pytest.mark.parametrize("check", ["correct", "appropriate"])
def test_rejection_returns_feedback(check):
    client = Mock()
    client.reason_json.return_value = {"reviews": [verdict(**{check: False}, feedback="Düzelt")]}
    with pytest.raises(ValueError, match="Düzelt"):
        review_questions(client, [{"prompt": "2+2?"}])

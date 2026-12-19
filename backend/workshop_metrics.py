"""Paired observations for completed sessions, never estimates of causal impact."""

from collections import defaultdict

from .schemas import Input


class Outcomes(Input):
    wrong_to_correct: int
    wrong_to_wrong: int
    correct_to_correct: int
    correct_to_wrong: int


class TransferRate(Input):
    eligible: int
    successful: int
    rate: float | None


def _rate(values):
    total = len(values)
    success = sum(values)
    return {
        "eligible": total,
        "successful": success,
        "rate": success / total if total else None,
    }


def insights(completed):
    outcomes = dict.fromkeys(Outcomes.model_fields, 0)
    groups = {
        key: defaultdict(list)
        for key in (
            "transfer_by_route",
            "transfer_by_confidence",
            "transfer_by_misconception",
        )
    }
    recovery = []
    for state in completed:
        first = state["scores"]["initial"]
        last = state["scores"]["transfer"]
        before = "correct" if first else "wrong"
        after = "correct" if last else "wrong"
        outcomes[f"{before}_to_{after}"] += 1
        groups["transfer_by_route"][state["route"]].append(last)
        groups["transfer_by_confidence"][state["confidence"]["initial"]].append(last)
        if not first:
            recovery.append(last)
            tag = state.get("tags", {}).get("initial")
            if tag is not None:
                groups["transfer_by_misconception"][tag].append(last)
    return {
        "outcomes": outcomes,
        "recovery": _rate(recovery),
        **{
            key: {label: _rate(values) for label, values in group.items()}
            for key, group in groups.items()
        },
    }

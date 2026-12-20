"""Paired observations and anonymized error history for classroom sessions."""

from collections import Counter, defaultdict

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


def _tag_label(misconceptions, tag):
    if tag is None:
        return None
    ad = (misconceptions or {}).get(tag, {}).get("ad", tag)
    return ad.rsplit(" — ", 1)[-1] if ad.endswith("(öneri)") else ad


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


def error_history(events, misconceptions=None, recent_limit=20):
    """Aggregate anonymized wrong-answer events without exposing learner identity."""
    by_step_tags = defaultdict(Counter)
    by_step_options = defaultdict(Counter)
    by_step_errors = Counter()
    errors = []
    for row in events:
        if row.correct:
            continue
        step = row.step
        by_step_errors[step] += 1
        by_step_options[step][row.selected_option] += 1
        if row.tag is not None:
            by_step_tags[step][row.tag] += 1
        errors.append(row)

    by_step = {
        step: {
            "errors": count,
            "tags": dict(
                sorted(by_step_tags[step].items(), key=lambda pair: (-pair[1], pair[0]))
            ),
            "options": dict(
                sorted(
                    by_step_options[step].items(), key=lambda pair: (-pair[1], pair[0])
                )
            ),
        }
        for step, count in by_step_errors.items()
    }
    recent_errors = [
        {
            "step": row.step,
            "selected_option": row.selected_option,
            "confidence": row.confidence,
            "tag": row.tag,
            "tag_label": _tag_label(misconceptions, row.tag),
            "route": row.route,
            "listened": bool(row.listened),
            "created_at": row.created_at,
        }
        for row in reversed(errors[-recent_limit:])
    ]
    return {
        "total_errors": len(errors),
        "by_step": by_step,
        "recent_errors": recent_errors,
    }

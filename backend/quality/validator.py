from pydantic import ValidationError

from .concept_checker import concept_issues, missing_key_concepts
from .consistency_checker import consistency_issues, support_issues
from .fidelity import evidence, field_issues
from .issue_manager import Issue, Report
from .models import Activity, Context
from .numeric_checker import numeric_issues
from .readability import analyze, compare_texts
from .safety_checker import safety_issues
from .semantic_checker import semantic_issues
from .source_checker import source_issues


def validate(activity: dict | str, context: dict) -> Report:
    """v1. Only the backend supplies the trusted context."""
    try:
        ctx = Context.model_validate(context)
        item = (Activity.model_validate_json(activity) if isinstance(activity, str)
                else Activity.model_validate(activity))
    except ValidationError as exc:
        return Report([
            Issue("BLOCKED", "SCHEMA", ".".join(map(str, error["loc"])) or "$",
                  f"{exc.title} alanı geçersiz ({error['type']}).",
                  "Alan adını, veri tipini, uzunluğunu ve zorunlu alanları denetleyin.")
            for error in exc.errors(include_input=False)[:30]
        ], {})

    source = "\n".join(ctx.sources.values())
    text = item.adapted_text
    issues = list(field_issues(item, ctx))
    issues.extend(consistency_issues(item, ctx))
    issues.extend(numeric_issues(source, text, ctx.protected, "adapted_text"))
    issues.extend(semantic_issues(source, text, "adapted_text"))
    issues.extend(concept_issues(text, ctx.concepts, ctx.goal, [q.prompt for q in item.questions]))
    issues.extend(support_issues(item, ctx))
    issues.extend(safety_issues(item, ctx))
    issues.extend(source_issues(source, item, ctx))
    if not ctx.concepts and text.strip():
        issues.extend(missing_key_concepts(source, text, ctx.language))
    metrics = {name: analyze(value, ctx.language, ctx.genre)
               for name, value in [("source", source), ("adapted", text)]}
    metrics["comparison"] = compare_texts(source, text, ctx.language, ctx.genre)
    return Report([evidence(i, item, ctx) for i in issues], metrics)

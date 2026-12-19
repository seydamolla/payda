"""Teacher-only V4 validation boundary for the guide's job-result contract.

The backend supplies the V1 Context separately and assigns the job ID and rev.
The shortened example on guide page 21 is a question-only validation payload.
When adapted_text is absent, no adapted-text findings or readability metrics
are produced. Full variants may provide title, subject, instruction and
adapted_text. The shared teacher_keys map uses family IDs. Both variants must
contain the same families and source references. REVIEW does not grant approval.
"""

from dataclasses import asdict
import re
from typing import Literal

from pydantic import Field, ValidationError

from .concept_checker import concept_issues
from .consistency_checker import consistency_issues, support_issues
from .fidelity import evidence, field_issues
from .issue_manager import Issue, Report, summarize
from .models import Activity, Context, Id, Model, Paragraph, Text
from .numeric_checker import _tokens
from .readability import analyze
from .safety_checker import safety_issues
from .source_checker import source_issues
from .validator import validate


# Invalid as an external Id, so a real source block cannot collide with it.
_JOINED = "@joined@"


class VariantItem(Model):
    family_id: Id
    source_refs: list[Id] = Field(min_length=1, max_length=20)
    prompt: Text
    skill: Text | None = None
    hint: Text | None = None
    kind: Literal["short", "open"] = "short"


class Variant(Model):
    id: Literal["standard", "guided"]
    items: list[VariantItem] = Field(min_length=1, max_length=30)
    title: Text | None = Field(default=None, max_length=120)
    subject: Text | None = Field(default=None, max_length=80)
    instruction: Text | None = None
    adapted_text: Paragraph | None = None


class Job(Model):
    job_id: Id
    rev: int = Field(ge=1)
    variants: list[Variant] = Field(min_length=2, max_length=2)
    teacher_keys: dict[Id, Text] = Field(min_length=1, max_length=30)
    status: Literal["REVIEW", "BLOCKED"] = "REVIEW"
    findings: list = Field(default_factory=list, max_length=0)


def _family(issue: Issue) -> str:
    parts = issue.path.split(".")
    if len(parts) > 1 and parts[0] in {"questions", "answers"}:
        return parts[1]
    return issue.question_id


def _finding(issue, rev, variant_id="", family_id="", source_refs=(), path=None,
             source_id=None, source_line=None):
    result = asdict(issue)
    result.pop("question_id", None)
    result.update(rev=rev, variant_id=variant_id, family_id=family_id,
                  source_refs=list(source_refs), path=path or issue.path,
                  source_id=source_id or "", source_line=source_line)
    return result


def _path(variant_id, path):
    if path.startswith("questions."):
        path = "items." + path.removeprefix("questions.")
    if path.startswith("answers."):
        return "teacher_keys." + path.removeprefix("answers.")
    return f"variants.{variant_id}.{path}"


def _structure_issues(job, ctx):
    seen_variants = set()
    standard_refs = None
    for variant in job.variants:
        refs = {}
        if variant.id in seen_variants:
            yield (variant.id, "", (), "DUPLICATE_VARIANT", "id", "Varyant kimliği tekrarlanmış.")
        seen_variants.add(variant.id)
        for item in variant.items:
            family = item.family_id
            if family in refs:
                yield (variant.id, family, item.source_refs, "DUPLICATE_FAMILY",
                       f"items.{family}.family_id", "Soru ailesi aynı varyantta tekrarlanmış.")
            refs[family] = set(item.source_refs)
            if len(refs[family]) != len(item.source_refs) or refs[family] - ctx.sources.keys():
                yield (variant.id, family, item.source_refs, "SOURCE_REFS",
                       f"items.{family}.source_refs", "Kaynak referansı bulunamadı veya tekrarlanmış.")
        if set(refs) != set(job.teacher_keys):
            yield (variant.id, "", (), "KEY_IDS", "items", "Soru aileleri ve öğretmen anahtarı eşleşmiyor.")
        if standard_refs is None:
            standard_refs = refs
        elif standard_refs != refs:
            for family in sorted(set(standard_refs) | set(refs)):
                if standard_refs.get(family) != refs.get(family):
                    yield (variant.id, family, sorted(refs.get(family, ())), "FAMILY_REFS",
                           f"items.{family}.source_refs", "Ortak soru ailesi veya kaynak bağlantısı değişmiş.")


def _activity(variant, ctx, keys):
    return {
        "title": variant.title if variant.title is not None else "Etkinlik",
        "subject": variant.subject if variant.subject is not None else "Etkinlik",
        "instruction": variant.instruction if variant.instruction is not None else "Soruları yanıtla.",
        # A schema-valid placeholder is used only to construct V1's checker
        # input; the question-only path removes it before running any checks.
        "adapted_text": variant.adapted_text if variant.adapted_text is not None else "Etkinlik",
        "questions": [
            {"id": item.family_id, "source_id": item.source_refs[0], "prompt": item.prompt,
             "skill": item.skill or ctx.goal, "hint": item.hint, "kind": item.kind}
            for item in variant.items
        ],
        "answers": keys,
    }


def _question_only_report(activity, ctx, variant):
    """Run the V1 question/goal checks, without synthesizing an adapted text."""
    issues = [*field_issues(activity, ctx), *consistency_issues(activity, ctx)]
    issues.extend(concept_issues("", [], ctx.goal, [q.prompt for q in activity.questions]))
    supports = [support for support in ctx.supports if support != "short_sentences"
                and (support != "steps" or variant.instruction is not None)]
    issues.extend(support_issues(activity, ctx.model_copy(update={"supports": supports})))
    source = "\n".join(ctx.sources.values())
    issues.extend(safety_issues(activity, ctx))
    issues.extend(source_issues(source, activity, ctx))
    return Report([evidence(i, activity, ctx) for i in issues if i.path != "adapted_text"],
                  {"source": analyze(source, ctx.language, ctx.genre)})


def _joined_issues(activity, ctx, variant):
    """Recheck only question-linked fields without duplicating global source text."""
    for question, item in zip(activity.questions, variant.items):
        if len(item.source_refs) == 1:
            continue
        source = "\n".join(ctx.sources[sid] for sid in item.source_refs)
        joined = ctx.model_copy(update={"sources": {_JOINED: source}})
        projected = activity.model_copy(update={
            "questions": [question.model_copy(update={"source_id": _JOINED})],
            "answers": {question.id: activity.answers[question.id]},
        })
        for issue in [*field_issues(projected, joined), *consistency_issues(projected, joined)]:
            is_global = issue.path in {"instruction", "adapted_text"}
            if _family(issue) == question.id and (not is_global or set(item.source_refs) == set(ctx.sources)):
                yield evidence(issue, projected, joined)


def _source_location(issue, refs, ctx):
    if issue.code == "protected_number_changed":
        keys = {token.key for token in _tokens(issue.source)}
        matches = [(sid, number) for sid in refs
                   for number, line in enumerate(ctx.sources[sid].splitlines(), 1)
                   if keys & {token.key for token in _tokens(line)}]
        if len(matches) == 1:
            return matches[0]
        return (refs[0], None) if len(refs) == 1 else ("", None)
    if issue.source_line is not None:
        if issue.source_id == _JOINED and len(refs) > 1:
            line = issue.source_line
            for source_id in refs:
                count = ctx.sources[source_id].count("\n") + 1
                if 1 <= line <= count:
                    return source_id, line
                line -= count
        if issue.source_id in refs:
            return issue.source_id, issue.source_line
    # V1's source may be a literal amount or textual evidence. Only attribute
    # it to a line when the match is unique across the relevant blocks.
    matches = []
    if issue.source:
        pattern = re.compile(r"(?<!\w)" + re.escape(issue.source) + r"(?!\w)")
        matches = [(sid, number) for sid in refs
                   for number, line in enumerate(ctx.sources[sid].splitlines(), 1)
                   if pattern.search(line)]
    if len(matches) == 1:
        return matches[0]
    return (refs[0], None) if len(refs) == 1 else ("", None)


def _variant_findings(report, variant, job, ctx):
    families = {item.family_id: item.source_refs for item in variant.items}
    all_refs = list(dict.fromkeys(sid for refs in families.values() for sid in refs))
    for issue in report:
        family = "" if issue.code == "protected_number_changed" else _family(issue)
        refs = families.get(family, all_refs)
        source_id, source_line = _source_location(issue, refs, ctx)
        affected = [family] if family in families else [
            fid for fid, source_refs in families.items() if source_id in source_refs
        ] or [""]
        for fid in affected:
            yield _finding(issue, job.rev, variant.id, fid, families.get(fid, refs),
                           _path(variant.id, issue.path), source_id, source_line)


def validate_variants(job: dict, context: dict) -> dict:
    """Validate both V4 variants, retaining source/family/revision identifiers."""
    try:
        parsed = Job.model_validate(job)
        ctx = Context.model_validate(context)
    except ValidationError as exc:
        rev = job.get("rev") if isinstance(job, dict) else None
        rev = rev if type(rev) is int and rev >= 1 else None
        schema_findings = [
            _finding(Issue("BLOCKED", "SCHEMA", ".".join(map(str, error["loc"])) or "$",
                           f"{exc.title} alanı geçersiz ({error['type']}).",
                           "Zorunlu alanları ve veri tiplerini denetleyin."), rev)
            for error in exc.errors(include_input=False)[:30]
        ]
        return {"rev": rev, "status": "BLOCKED", "variants": [], "teacher_keys": {},
                "readability": {}, "findings": schema_findings,
                "summary": summarize(schema_findings)}

    result = parsed.model_dump(exclude_unset=True)
    findings = []
    for variant_id, family, refs, code, path, message in _structure_issues(parsed, ctx):
        findings.append(_finding(Issue("BLOCKED", code, path, message,
                                       "Her varyantta aynı soru ailesini, anahtarı ve geçerli kaynakları kullanın."),
                                 parsed.rev, variant_id, family, refs, _path(variant_id, path)))
    readability = {}
    if not findings:
        for variant in parsed.variants:
            activity = _activity(variant, ctx, parsed.teacher_keys)
            variant_ctx = ctx
            if variant.adapted_text is None:
                refs = {sid for item in variant.items for sid in item.source_refs}
                variant_ctx = ctx.model_copy(update={"sources": {
                    sid: text for sid, text in ctx.sources.items() if sid in refs
                }})
                projected = Activity.model_validate(activity).model_copy(update={"adapted_text": ""})
                report = _question_only_report(projected, variant_ctx, variant)
            else:
                report = validate(activity, ctx.model_dump())
                projected = Activity.model_validate(activity) if report.readability else None
            issues = report.issues
            multi_families = {item.family_id for item in variant.items if len(item.source_refs) > 1}
            if multi_families and report.readability:
                # Preserve global checks on the original context. Re-evaluate only
                # per-question checks that initially used the first source ID.
                issues = [i for i in issues if not (_family(i) in multi_families and (
                    i.path.startswith(("questions.", "answers.")) or
                    (i.path in {"instruction", "adapted_text"} and i.code in {"SOURCE_ROLE", "COMPARE_VALUES"})))]
                issues.extend(_joined_issues(projected, variant_ctx, variant))
            findings.extend(_variant_findings(issues, variant, parsed, variant_ctx))
            readability[variant.id] = report.readability
    result.update(status="BLOCKED" if any(i["severity"] == "BLOCKED" for i in findings) else "REVIEW",
                  findings=findings, readability=readability, summary=summarize(findings))
    return result

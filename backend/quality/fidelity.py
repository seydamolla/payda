"""Check linked source facts without requiring every prompt to repeat the source."""
import re
from dataclasses import replace

from .issue_manager import Issue
from .numeric_checker import _tokens
from .readability import _normalize


def evidence(issue, item, ctx):
    if issue.source_id:
        return issue
    parts = issue.path.split(".")
    qid = parts[1] if len(parts) > 1 and parts[0] in {"questions", "answers"} else ""
    refs = [q for q in item.questions if q.id == qid or not qid]
    matches = [(sid, n) for sid, text in ctx.sources.items()
               for n, line in enumerate(text.splitlines(), 1)
               if issue.source and issue.source in line and any(q.source_id == sid for q in refs)]
    if len(matches) == 1:
        sid, line = matches[0]
        refs = [q for q in refs if q.source_id == sid]
    else:
        sid, line = (refs[0].source_id if len(refs) == 1 else ""), None
    return replace(issue, source_id=sid, source_line=line,
                   question_id=refs[0].id if len(refs) == 1 else qid,
                   expected=issue.source if issue.code == "protected_number_changed" else issue.expected)


def _fact_line(source: str, raw: str) -> int | None:
    if "\n" not in source:
        return 1
    for number, line in enumerate(source.splitlines(), 1):
        if raw in line:
            return number
    return None


def field_issues(item, ctx):
    protected = {t.key for value in ctx.protected for t in _tokens(value)}
    if not protected:
        return
    visited = set()
    for q in item.questions:
        if q.source_id not in ctx.sources:
            continue
        source = ctx.sources[q.source_id]
        source_tokens = _tokens(source)
        source_keys = {t.key for t in source_tokens}
        facts = [t for t in source_tokens if t.key in protected]
        if not facts:
            continue
        if len(facts) > 100:
            yield Issue("REVIEW", "FACT_LIMIT", f"questions.{q.id}",
                        "Kaynakta çok fazla tekrarlanan değer var.",
                        "Kaynağı bölerek yeniden denetleyin.", source_id=q.source_id, question_id=q.id)
            continue
        fields = [(f"questions.{q.id}.prompt", q.prompt), (f"questions.{q.id}.hint", q.hint or "")]
        if q.source_id not in visited:
            visited.add(q.source_id)
            fields.extend([("instruction", item.instruction), ("adapted_text", item.adapted_text)])
        for path, text in fields:
            if path != "adapted_text":
                text = re.sub(r"(?<!\S)\d+[.)]\s+", "", text)
            values = _tokens(text)
            for fact in facts:
                # An explicit ordinal and time unit identify the same quantity.
                role = r"\b(\w{1,24}\s+(?:hafta|gün|ay|yıl|dönem|grup|sınıf|kutu|sepet))\s+"
                match = re.search(role + re.escape(_normalize(fact.raw)) + r"(?!\d)", _normalize(source))
                if not match:
                    continue
                candidate = re.search(r"\b" + re.escape(match[1]) + r"\s+(\d+)\b", _normalize(text))
                if candidate and fact.raw.isdigit() and candidate[1].lstrip("0") != fact.raw.lstrip("0"):
                    if len(ctx.sources) > 1 and path in ("instruction", "adapted_text"):
                        continue
                    yield Issue("BLOCKED", "SOURCE_ROLE", path,
                                f"{match[1].capitalize()} için kaynakta {fact.raw}, burada {candidate[1]} yazıyor.",
                                "İlgili kaynak değerini geri yükleyin.", source, candidate[1],
                                q.source_id, q.id, fact.raw, source.count("\n", 0, match.start()) + 1)
            if path != "adapted_text" and not (len(ctx.sources) > 1 and path == "instruction"):
                for fact in facts:
                    if fact.key[0] not in ("number", "date") and fact.number is not None:
                        for v in values:
                            if (v.number is not None and v.number == fact.number
                                    and v.key[0] != "number" and v.key != fact.key
                                    and v.key not in source_keys):
                                yield Issue("BLOCKED", "SOURCE_UNIT", path,
                                            f"Kaynakta {fact.raw} olan birim burada {v.raw} olarak değişmiş.",
                                            "Kaynakta belirtilen ölçü veya para birimini koruyun.",
                                            source, v.raw, q.source_id, q.id, fact.raw, _fact_line(source, fact.raw))
                    elif fact.key[0] == "date":
                        d_src = fact.key[1]
                        for v in values:
                            if v.key[0] == "date" and v.key not in source_keys:
                                d_val = v.key[1]
                                shared = ((d_val.year == d_src.year) + (d_val.month == d_src.month)
                                          + (d_val.day == d_src.day))
                                if shared >= 2:
                                    yield Issue("BLOCKED", "SOURCE_DATE", path,
                                                f"Kaynakta {fact.raw} olan tarih burada {v.raw} olarak değişmiş.",
                                                "Kaynaktaki tarihi aynen koruyun.",
                                                source, v.raw, q.source_id, q.id, fact.raw, _fact_line(source, fact.raw))
            if len(values) == len(facts) == 2 and "karşılaştır" in _normalize(text):
                if {v.key for v in values} != {v.key for v in facts}:
                    yield Issue("REVIEW", "COMPARE_VALUES", path, "Karşılaştırılan değerler kaynakla farklı.",
                                "Hangi iki değerin istendiğini kontrol edin.", source, text, q.source_id, q.id)
        if q.kind == "open" or len(facts) != 2 or not all(t.raw.isdigit() for t in facts):
            continue
        prompt_asks_diff = bool(re.search(
            r"\bfark(?:ı|ını)?\b|\bkaç\s+(?:\w+\s+){0,2}(?:fazla|eksik)\b", _normalize(q.prompt)
        ))
        goal_allows_diff = bool(re.search(r"\b(?:fark|karşılaştır)\w*\b", _normalize(ctx.goal)))
        if not (prompt_asks_diff and goal_allows_diff):
            continue
        answer = item.answers.get(q.id, "")
        numbers = _tokens(answer)
        expected = abs(int(facts[0].raw) - int(facts[1].raw))
        if q.hint and re.search(rf"\bfark(?:ı)?\s*[:=]?\s*{expected}\b", _normalize(q.hint)):
            yield Issue("BLOCKED", "HINT_RESULT", f"questions.{q.id}.hint",
                        "İpucu hesaplanacak farkı veriyor.", "Sonucu ipucundan kaldırın.",
                        source, q.hint, q.source_id, q.id)
        if len(numbers) != 1:
            claimed = re.search(r"\b(\d{1,50})\s+(?:\w+\s+)?(?:fazla|eksik|fark)\b", _normalize(answer))
            if claimed and int(claimed[1]) != expected and len(source_tokens) == 2:
                yield Issue("BLOCKED", "DIFFERENCE_KEY", f"answers.{q.id}",
                            "Açıklamada verilen fark hatalı.", "Açıklamayı işlemle eşleştirin.",
                            source, claimed[1], q.source_id, q.id, str(expected))
            elif all(v.number != expected for v in numbers):
                yield Issue("REVIEW", "DIFFERENCE_REASONING", f"answers.{q.id}",
                            "Açıklamadaki fark doğrulanamadı.", "Ara işlemleri kontrol edin.",
                            source, answer, q.source_id, q.id, str(expected))
            continue
        if numbers[0].number != expected:
            clear = numbers[0].raw.isdigit() and len(source_tokens) == 2
            yield Issue("BLOCKED" if clear else "REVIEW", "DIFFERENCE_KEY", f"answers.{q.id}",
                        "Cevap, kaynak değerlerinin farkıyla uyuşmuyor.",
                        "İki değerin farkını ve istenen işlemi kontrol edin.", source, numbers[0].raw,
                        q.source_id, q.id, str(expected), 1 if "\n" not in source else None)

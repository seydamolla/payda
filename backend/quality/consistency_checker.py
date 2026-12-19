import re
import unicodedata

from .issue_manager import Issue
from .numeric_checker import arithmetic_issues
from .semantic_checker import semantic_issues


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().replace("̇", "").split())


def consistency_issues(activity, ctx):
    ids = [q.id for q in activity.questions]
    if len(ids) != len(set(ids)) or set(ids) != set(activity.answers):
        yield Issue("BLOCKED", "KEY_IDS", "answers", "Sorular ve cevaplar bire bir eşleşmiyor.",
                    "Her soruya benzersiz kimlik ve aynı kimlikle bir cevap veya ölçüt verin.")
    fields = [("title", activity.title), ("subject", activity.subject),
              ("adapted_text", activity.adapted_text), ("instruction", activity.instruction)]
    for q in activity.questions:
        path = f"questions.{q.id}"
        fields.extend([(path + ".prompt", q.prompt), (path + ".hint", q.hint or "")])
        if q.source_id not in ctx.sources:
            yield Issue("BLOCKED", "SOURCE_ID", path, "Soru kaynağı bulunamadı.",
                        "Var olan bir kaynak parçası seçin.", actual=q.source_id)
            continue
        if q.id not in activity.answers:
            continue
        answer = activity.answers[q.id]
        if q.kind == "open":
            yield Issue("REVIEW", "RUBRIC", path, "Açık uçlu yanıt otomatik puanlanmadı.",
                        "Ölçütün farklı geçerli yanıtları kapsadığını inceleyin.", ctx.sources[q.source_id], answer)
        else:
            yield from arithmetic_issues(q.prompt, answer, path)
            yield from semantic_issues(ctx.sources[q.source_id], answer, f"answers.{q.id}")
            if re.search(r"\d\s*[+*/×÷−-]\s*\d+(?:[.,]\d+)?\s*=\s*[−-]?\d", q.prompt):
                yield from arithmetic_issues("", q.prompt, path)
                if re.search(r"=\s*" + re.escape(normalized(answer)) + r"(?!\w)", normalized(q.prompt)):
                    yield Issue("BLOCKED", "PROMPT_KEY", path, "İşlem sonucu soruda verilmiş.",
                                "Sonucu yalnızca cevap anahtarında gösterin.", actual=q.prompt)
        yield from semantic_issues(ctx.sources[q.source_id], q.prompt, path + ".prompt")
        if q.hint and re.search(r"(?<!\w)" + re.escape(normalized(answer)) + r"(?!\w)", normalized(q.hint)):
            yield Issue("BLOCKED", "HINT_KEY", path + ".hint", "İpucu cevapla eşleşiyor.",
                        "Cevabı vermeden yönteme yönlendirin.", actual=q.hint)
    for path, text in fields:
        if re.search(r"\b(?:cevap anahtarı|yanıt anahtarı|answer key|(?:doğru )?(?:cevap|yanıt|answer)\s*[:=])", normalized(text)):
            yield Issue("BLOCKED", "KEY_LEAK", path, "Öğrenci alanında cevap etiketi var.",
                        "Anahtarı yalnızca öğretmen alanına taşıyın.", actual=text)


def support_issues(activity, ctx):
    for support in set(ctx.supports):
        if support == "wide_spacing":
            continue
        if support == "short_sentences" and all(
            len(s.split()) <= 12 for s in re.split(r"[.!?]", activity.adapted_text)
        ):
            continue
        if support == "steps" and len(re.findall(r"(?:^|\s)\d+[.)]\s", activity.instruction)) >= 2:
            continue
        label = {"steps": "Numaralı adımlar", "short_sentences": "Kısa cümleler",
                 "visual": "Görsel ipuçları", "language": "Dil desteği"}[support]
        yield Issue("REVIEW", "SUPPORT_" + support.upper(), "supports",
                    f"{label} otomatik doğrulanamadı.", "Seçilen desteği etkinlikte kontrol edin.")

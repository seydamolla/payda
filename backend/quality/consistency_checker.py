import re
import unicodedata

from .issue_manager import Issue
from .numeric_checker import _tokens, arithmetic_issues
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
            prompt_key_emitted = False
            if re.search(r"\d\s*[+*/×÷−-]\s*\d+(?:[.,]\d+)?\s*=\s*[−-]?\d", q.prompt):
                yield from arithmetic_issues("", q.prompt, path)
                if re.search(r"=\s*" + re.escape(normalized(answer)) + r"(?!\w)", normalized(q.prompt)):
                    prompt_key_emitted = True
                    yield Issue("BLOCKED", "PROMPT_KEY", path, "İşlem sonucu soruda verilmiş.",
                                "Sonucu yalnızca cevap anahtarında gösterin.", actual=q.prompt)
            if not prompt_key_emitted:
                norm_ans = normalized(answer)
                ans_tokens = _tokens(answer)
                specific = (len(norm_ans.split()) >= 2) or any(t.key[0] != "number" for t in ans_tokens)
                if specific and re.search(r"(?<!\w)" + re.escape(norm_ans) + r"(?!\w)", normalized(q.prompt)):
                    yield Issue("BLOCKED", "PROMPT_KEY", path + ".prompt",
                                "Beklenen yanıt soru metninde doğrudan verilmiş.",
                                "Yanıtı soru metninden çıkarıp yalnızca öğretmen anahtarında tutun.",
                                actual=q.prompt)
        yield from semantic_issues(ctx.sources[q.source_id], q.prompt, path + ".prompt")
        if q.hint and re.search(r"(?<!\w)" + re.escape(normalized(answer)) + r"(?!\w)", normalized(q.hint)):
            yield Issue("BLOCKED", "HINT_KEY", path + ".hint", "İpucu cevapla eşleşiyor.",
                        "Cevabı vermeden yönteme yönlendirin.", actual=q.hint)
    for path, text in fields:
        if re.search(r"\b(?:cevap anahtarı|yanıt anahtarı|answer key|(?:doğru )?(?:cevap|yanıt|answer)\s*[:=])", normalized(text)):
            yield Issue("BLOCKED", "KEY_LEAK", path, "Öğrenci alanında cevap etiketi var.",
                        "Anahtarı yalnızca öğretmen alanına taşıyın.", actual=text)


_IMPERATIVE_VERB = re.compile(
    r"(?<!\w)(?:yaz|belirt|açıkla|bul|seç|işaretle|hesapla|karşılaştır|"
    r"göster|belirle|incele|oku|tartış|yorumla|sırala|tamamla|eşleştir|"
    r"çiz|çöz|tasarla|uygula|tanımla|anlat|söyle|cevapla|yanıtla|"
    r"değerlendir|öner|listele|tahmin et|örnek ver|gerekçelendir|"
    r"bak|çıkar|topla|böl|çarp|kontrol et)"
    r"(?:y?[ıiuü]n(?:[ıiuü]z)?|[ıiuü]nız|[ıiuü]niz)?(?!\w)"
)
_REASONING_STEP = re.compile(r"(?<!\w)(?:açıkla|gerekçelendir)(?:y?[ıiuü]n(?:[ıiuü]z)?|[ıiuü]nız|[ıiuü]niz)?(?!\w)")
_FINDING_STEP = re.compile(r"(?<!\w)(?:yaz|bul|belirle)(?:y?[ıiuü]n(?:[ıiuü]z)?|[ıiuü]nız|[ıiuü]niz)?(?!\w)")
_STEP_SPLIT = re.compile(r"(?:^|\s)(\d+)[.)]\s+")


def _extract_numbered_steps(text: str) -> list[str]:
    norm = normalized(text)
    matches = list(_STEP_SPLIT.finditer(norm))
    if len(matches) < 2:
        return []
    steps = []
    for idx, match in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(norm)
        steps.append(norm[match.end():end].strip())
    return steps


def _steps_out_of_order(steps: list[str]) -> bool:
    for i, step in enumerate(steps):
        has_reasoning = bool(_REASONING_STEP.search(step))
        has_finding = bool(_FINDING_STEP.search(step))
        if has_reasoning and not has_finding:
            if any(_FINDING_STEP.search(later) for later in steps[i + 1:]):
                return True
    return False


def _short_sentence_ok(text: str) -> bool:
    for sentence in re.split(r"[.!?]+", text):
        if len(sentence.split()) > 12:
            return False
        if len(_IMPERATIVE_VERB.findall(normalized(sentence))) > 1:
            return False
    return True


def support_issues(activity, ctx):
    for support in set(ctx.supports):
        if support == "wide_spacing":
            continue
        if support == "short_sentences":
            texts = [activity.adapted_text, activity.instruction, *(q.prompt for q in activity.questions)]
            if all(_short_sentence_ok(text) for text in texts if text):
                continue
        if support == "steps":
            step_sources = [
                ("instruction", activity.instruction),
                *((f"questions.{q.id}.prompt", q.prompt) for q in activity.questions),
            ]
            found_steps = False
            for path, text in step_sources:
                steps = _extract_numbered_steps(text)
                if len(steps) >= 2:
                    found_steps = True
                    if _steps_out_of_order(steps):
                        yield Issue(
                            "REVIEW",
                            "SUPPORT_STEPS_ORDER",
                            path,
                            "Adımlarda gerekçelendirme, bilgi bulma adımından önce geliyor.",
                            "Önce bilgiyi bulma veya yazma, sonra açıklama adımını yerleştirin.",
                            actual=text,
                        )
            if found_steps:
                continue
        label = {"steps": "Numaralı adımlar", "short_sentences": "Kısa cümleler",
                 "visual": "Görsel ipuçları", "language": "Dil desteği"}[support]
        yield Issue("REVIEW", "SUPPORT_" + support.upper(), "supports",
                    f"{label} otomatik doğrulanamadı.", "Seçilen desteği etkinlikte kontrol edin.")

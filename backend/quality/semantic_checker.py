"""Conservative, local text checks that surface suspicions for teacher review."""

import re

from .issue_manager import Issue
from .readability import _normalize, _sentences, _words


_STOPWORDS = {'ve', 'ile', 'bir', 'bu', 'birçok', 'da', 'de', 'şu', 'o', 'ki', 'için', 'çok', 'daha'}
_NEGATIVE_VERB = re.compile(r'(.{2,}?)(?:m[ae]z|m[ıiuü]yor|m[ae]d[ıiuü](?:lar|ler)?|m[ae]m[ıiuü]ş|m[ae]y[ae]c[ae]k|m[ae]m[ae]kt[ae]d[ıiuü]r)')
_POSITIVE_ENDING = re.compile(r'(?:[aeıiuü]?r|[ıiuü]?yor|[dt][ıiuü](?:lar|ler)?|m[ıiuü]ş|y?[ae]c[ae]k|m[ae]kt[ae]d[ıiuü]r|[dt][ıiuü]r)')
_COPULA = re.compile(r'(?:[dt][ıiuü]r|[dt][ıiuü]|m[ıiuü]ş)$')
_INSTRUCTION = re.compile(r'\b(?:yaz|belirt|açıkla|bul|seç|işaretle|hesapla|karşılaştır|göster|düşün|belirle|incele|oku|tartış|yorumla|sırala|tamamla|eşleştir|çiz|çöz|tasarla|uygula|tanımla|anlat|söyle|cevapla|yanıtla|değerlendir|kontrol et|öner|listele|tahmin et|örnek ver|gerekçelendir)(?:y?[ıiuü]n(?:[ıiuü]z)?|[ıiuü]nız|[ıiuü]niz|y?[ıiuü]n[ıiuü]z)?$')
_QUESTION = re.compile(r'\b(?:m[ıiuü](?:d[ıiuü]r)?|nedir|kimdir|kaçtır|nelerdir|neden|nasıl|hangisi|hangileri)$')
_CAUSAL = re.compile(r'\b(?:bu nedenle|bu yüzden|dolayısıyla|bu sebeple|nedeniyle|yüzünden|sebebiyle|sonucunda|etkisiyle|için|çünkü|zira|nedeni|sebebi)\b')
_CAUSE_AFTER_RESULT = {'çünkü', 'zira', 'nedeni', 'sebebi'}
_WHY = re.compile(r'\b(?:neden(?:i|ini|leri|lerini)?|niçin|niye|sebeb(?:i|ini)|sebepler(?:i|ini)|hangi nedenle|ne sebeple)\b')
_SPECULATION = re.compile(r'\b(?:olası|muhtemel|sence|sizce|olabilir\w*|tahmin et\w*|varsay\w*|öner\w*)\b')
_EFFECT_QUESTION = re.compile(r'\b(?:neye|nelere|hangi\s+\w+(?:\s+\w+){0,2})\s+neden\s+ol\w*')
_MISSING_REASON = re.compile(r'(?:henüz |tam olarak )?(?:bilinmiyor|bilinmez|bilinmemektedir|açıklanmamış\w*|belirtilmemiş\w*|belirtilmiyor|belirsiz\w*|açık değil\w*)')
_QUESTION_FILLER = {'metne', 'kaynağa', 'göre', 'nedir', 'nelerdir', 'ne', 'hangi', 'nedenle', 'sebeple', 'fazla'}
_ORDER = re.compile(r'\b(?:önce|ilk olarak)\b(.+?)\b(?:sonra|ardından|daha sonra)\b(.+)')
_FAMILY_RELATION = re.compile(r'\b(anne|baba|kardeş|abla|ağabey|oğl|kız|eş|kuzen|amca|dayı|teyze|hala)(?:s?[ıiuü])?(?:d[ıiuü]r)?\b')


def _content_words(text: str) -> list[str]:
    return [word for word in _words(text) if word not in _STOPWORDS and len(word) > 1]


def _related_word(a: str, b: str) -> bool:
    # A small prefix tolerance handles common suffixes, without a morphological model.
    return a == b or (min(len(a), len(b)) >= 4 and a[:4] == b[:4])


def _overlap(a: list[str], b: list[str]) -> int:
    return sum(any(_related_word(word, other) for other in b) for word in set(a))


def _negative_stems(words: list[str]) -> list[tuple[str, int, str]]:
    signals = []
    for index, word in enumerate(words):
        if word.startswith('değil') and index:
            signals.append((words[index - 1], index - 1, 'nominal'))
        elif word in {'yok', 'yoktur', 'yoktu'}:
            signals.append(('var', index, 'nominal'))
        elif match := _NEGATIVE_VERB.fullmatch(word):
            signals.append((match.group(1), index, 'verb'))
    return signals


def _has_opposite_polarity(negative: list[str], positive: list[str]) -> bool:
    positive_negations = _negative_stems(positive)
    negated_predicates = {(stem, kind) for stem, _, kind in positive_negations}
    negated_indices = {index for _, index, _ in positive_negations}
    for stem, index, kind in _negative_stems(negative):
        # Another negated predicate does not cancel a polarity change. If this
        # predicate is still negated, leave ambiguous multi-clause cases alone.
        if (stem, kind) in negated_predicates:
            continue
        for other_index, word in enumerate(positive):
            if other_index in negated_indices:
                continue
            if kind == 'nominal':
                match = word == stem or _COPULA.sub('', word) == stem
            else:
                match = word.startswith(stem) and _POSITIVE_ENDING.fullmatch(word[len(stem):])
            if not match:
                continue
            left = [w for w in negative[:index] + negative[index + 1:] if w not in _STOPWORDS and not w.startswith('değil')]
            right = [w for w in positive[:other_index] + positive[other_index + 1:] if w not in _STOPWORDS]
            if _overlap(left, right) or (not left and not right):
                return True
    return False


def _split_relation(sentence: str, pattern: re.Pattern) -> tuple[list[str], list[str]] | None:
    normalized = _normalize(sentence)
    if pattern is _ORDER:
        match = pattern.search(normalized)
        return (_content_words(match[1]), _content_words(match[2])) if match else None
    match = pattern.search(normalized)
    if match:
        left = _content_words(normalized[:match.start()])
        right = _content_words(normalized[match.end():])
        # Causal connectives can introduce either the cause or the result.
        return (right, left) if match.group() in _CAUSE_AFTER_RESULT else (left, right)
    return None


def _reversed(a: tuple[list[str], list[str]], b: tuple[list[str], list[str]]) -> bool:
    straight = _overlap(a[0], b[0]) + _overlap(a[1], b[1])
    first = _overlap(a[0], b[1])
    second = _overlap(a[1], b[0])
    return first > 0 and second > 0 and first + second > straight


def _is_assertion(sentence: str) -> bool:
    words = _words(sentence)
    if not words or '?' in sentence or _QUESTION.search(' '.join(words)):
        return False
    return not _INSTRUCTION.search(' '.join(words))


def _unsupported_causal_prompt(sentence: str, source_sentences: list[str]) -> bool:
    normalized = _normalize(sentence)
    if (not _WHY.search(normalized) or _SPECULATION.search(normalized)
            or _EFFECT_QUESTION.search(normalized)):
        return False
    topic = _content_words(_INSTRUCTION.sub('', ' '.join(_words(normalized))))
    topic = [word for word in topic if not _WHY.fullmatch(word) and word not in _QUESTION_FILLER]
    for index, part in enumerate(source_sentences):
        if not _is_assertion(part):
            continue
        relation = _split_relation(part, _CAUSAL)
        if relation is None:
            continue
        cause, result = relation
        # A connective at the start of a new sentence may refer to the
        # preceding sentence (e.g. "Yollar ıslandı. Çünkü yağmur yağdı.").
        if index and set(result) <= {'bunun', 'onun', 'şunun'}:
            result = _content_words(source_sentences[index - 1])
        if index and not cause:
            cause = _content_words(source_sentences[index - 1])
        if not cause or _MISSING_REASON.fullmatch(' '.join(cause)):
            continue
        if not topic or _overlap(topic, result):
            return False
    return True


def semantic_issues(source: str, text: str, path: str) -> list[Issue]:
    source_sentences = _sentences(source)
    adapted_sentences = _sentences(text)
    if not source_sentences or not adapted_sentences:
        return []
    source_words = _content_words(source)
    if (len(source_sentences) * len(adapted_sentences) > 20_000
            or len(source) * len(adapted_sentences) > 2_000_000
            or len(source_words) * len(_content_words(text)) > 2_000_000):
        return [Issue('REVIEW', 'SEMANTIC_LIMIT', path,
                      'Metin kapsamı otomatik anlam incelemesinin sınırını aşıyor.',
                      'Metni daha küçük bölümlerde karşılaştırın veya öğretmen incelemesi yapın.',
                      source[:500], text[:500])]
    issues = []
    for sentence in adapted_sentences:
        actual_words = _words(sentence)
        if any(actual_words == _words(part) for part in source_sentences):
            continue
        if not _is_assertion(sentence):
            if _unsupported_causal_prompt(sentence, source_sentences):
                issues.append(Issue('REVIEW', 'SEMANTIC_CAUSAL', path,
                                    'Sorunun istediği neden kaynakta açıkça bulunamadı.',
                                    'Nedenin kaynakta verildiğini kontrol edin veya soruyu çıkarım yapmaya yönlendirin.',
                                    source, sentence))
            continue
        found = False
        for part in source_sentences:
            source_part_words = _words(part)
            if (_has_opposite_polarity(source_part_words, actual_words)
                    or _has_opposite_polarity(actual_words, source_part_words)):
                issues.append(Issue('REVIEW', 'SEMANTIC_NEGATION', path,
                                    'Kaynak ile etkinlik arasında olumsuzluk değişimi olabilir.',
                                    'İki ifadeyi karşılaştırıp olumsuzluk ve yüklemi doğrulayın.', part, sentence))
                found = True
                break
            for pattern, code, message in (
                (_CAUSAL, 'SEMANTIC_CAUSAL', 'Neden ve sonuç yer değiştirmiş olabilir.'),
                (_ORDER, 'SEMANTIC_ORDER', 'Olay veya işlem sırası değişmiş olabilir.'),
            ):
                original = _split_relation(part, pattern)
                actual = _split_relation(sentence, pattern)
                if original and actual and _reversed(original, actual):
                    issues.append(Issue('REVIEW', code, path, message,
                                        'İlişkinin kaynakla aynı olduğunu kontrol edin.', part, sentence))
                    found = True
                    break
            if found:
                break
            original_relation = _FAMILY_RELATION.search(_normalize(part))
            actual_relation = _FAMILY_RELATION.search(_normalize(sentence))
            if original_relation and actual_relation and original_relation[1] != actual_relation[1]:
                if _overlap(_content_words(part), _content_words(sentence)) >= 2:
                    issues.append(Issue('REVIEW', 'SEMANTIC_UNSUPPORTED', path,
                                        'Kişiler arasındaki ilişki değişmiş olabilir.',
                                        'Kişi ilişkisini kaynakla karşılaştırın.', part, sentence))
                    found = True
                    break
        if found:
            continue
        if (_CAUSAL.search(_normalize(sentence)) and not _CAUSAL.search(_normalize(source))
                and _split_relation(sentence, _CAUSAL) and len(actual_words) >= 4):
            issues.append(Issue('REVIEW', 'SEMANTIC_CAUSAL', path,
                                'Kaynakta açıkça belirtilmeyen bir neden-sonuç ilişkisi olabilir.',
                                'Neden-sonuç ilişkisinin kaynak tarafından desteklendiğini doğrulayın.', source, sentence))
            continue
        candidate_words = _content_words(sentence)
        if (len(candidate_words) >= 2 and _overlap(candidate_words, source_words) < len(set(candidate_words)) / 2
                and (actual_words[-1] in {'var', 'yok', 'değil'} or _POSITIVE_ENDING.search(actual_words[-1])
                     or _NEGATIVE_VERB.fullmatch(actual_words[-1]))):
            nearest = max(source_sentences, key=lambda part: _overlap(_content_words(part), candidate_words))
            issues.append(Issue('REVIEW', 'SEMANTIC_UNSUPPORTED', path,
                                'Bu ifadenin kaynak tarafından desteklendiği doğrulanamadı.',
                                'Kaynak desteğini veya öğretmen açıklamasını kontrol edin.', nearest, sentence))
    return list(dict.fromkeys(issues))

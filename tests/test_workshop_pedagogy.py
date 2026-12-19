from types import SimpleNamespace

import pytest

from backend import tutor


def findings(lesson, **kwargs):
    from backend.quality.workshop_pedagogy import pedagogical_issues

    return pedagogical_issues(lesson, **kwargs)


def verbal_lesson():
    def question(prompt, correct, wrong):
        return tutor.Question(prompt=prompt, correct=correct, wrong=wrong, explanation="Sözcüklerin anlamlarını karşılaştır.")

    lesson = tutor.example()
    lesson.skill = "Eş anlamlı sözcükleri ayırt etme"
    lesson.initial = question("Aşağıdaki sözlerden hangisi “hızlı” ile aynı anlamdadır?", "Süratli", ["Yavaş", "Durgun"])
    lesson.plain = lesson.initial.model_copy(update={"prompt": "“Hızlı” ile eş anlamlı söz hangisi?"})
    lesson.probe = question("“Yaşlı” sözcüğünün eş anlamlısı hangisi?", "İhtiyar", ["Genç", "Çocuk"])
    lesson.transfer = question("“Mutluluk” sözcüğünün eş anlamlısı hangisi?", "Sevinç", ["Öfke", "Hüzün"])
    lesson.foundation = "Anlamları aynı olan sözcükleri eş anlamlı kabul et."
    lesson.strategy = "Her seçeneği sözcüğün yerine koyup cümleyi kontrol et."
    lesson.reading = "Sorulan sözcüğü bul."
    lesson.misconceptions = None
    return lesson


def test_canonical_example_and_intended_plain_twin_have_no_findings():
    assert findings(tutor.example()) == []
    assert findings(verbal_lesson()) == []


@pytest.mark.parametrize("prompt", [
    "“Hızlı” ile zıt anlamlı söz hangisi?",
    "“Yavaş” ile eş anlamlı söz hangisi?",
])
def test_plain_changed_verbal_meaning_blocks(prompt):
    lesson = verbal_lesson()
    lesson.plain.prompt = prompt
    assert any(step == "plain" and level == "blocking" for step, level, _ in findings(lesson))


def test_plain_changed_requested_quantity_blocks_even_with_identical_numbers():
    lesson = tutor.example()
    lesson.plain.prompt = "100 TL. Önce %20 zam. Yeni fiyata %20 indirim. İndirim tutarı kaç TL?"
    assert any(step == "plain" and level == "blocking" for step, level, _ in findings(lesson))


@pytest.mark.parametrize("step", ["probe", "transfer"])
def test_explicit_unrelated_skill_blocks(step):
    lesson = tutor.example()
    getattr(lesson, step).prompt = "Türkiye'nin başkenti neresidir?"
    assert any(s == step and level == "blocking" for s, level, _ in findings(lesson))


def test_difficulty_gap_requires_review():
    lesson = tutor.example()
    lesson.probe.prompt = ("100 TL önce %20 zam, sonra %10 indirim, ardından %30 zam, "
                           "sonra %15 indirim ve son olarak %40 zam görürse son fiyat kaç TL?")
    assert any(s == "probe" and level == "review" and "zor" in msg for s, level, msg in findings(lesson))


def test_exact_repetition_blocks():
    lesson = tutor.example()
    lesson.transfer.prompt = " " + lesson.initial.prompt.upper().replace("?", "!") + " "
    assert any(s == "transfer" and level == "blocking" and "tekrar" in msg for s, level, msg in findings(lesson))


def test_numbered_repetition_blocks():
    lesson = tutor.example()
    lesson.transfer.prompt = "Soru 3: " + lesson.initial.prompt
    assert any(s == "transfer" and level == "blocking" and "tekrar" in msg for s, level, msg in findings(lesson))


def test_preserve_arithmetic_parentheses_in_duplicate_detection():
    lesson = tutor.example()
    lesson.initial.prompt = "(2 + 3) × 4 kaçtır?"
    lesson.transfer.prompt = "2 + (3 × 4) kaçtır?"
    assert not any(s == "transfer" and level == "blocking" and "tekrar" in msg for s, level, msg in findings(lesson))


def test_near_repetition_requires_review():
    lesson = tutor.example()
    lesson.transfer.prompt = lesson.initial.prompt.replace("bir ürün", "bir çanta")
    assert any(s == "transfer" and level == "review" and "tekrar" in msg for s, level, msg in findings(lesson))


def test_high_semantic_similarity_can_flag_paraphrase_at_configured_threshold():
    lesson = tutor.example()

    def similarity(a, b):
        return .92 if {a, b} == {lesson.initial.prompt, lesson.transfer.prompt} else .2

    assert findings(lesson, similarity=similarity, similarity_threshold=.94) == []
    assert any(s == "transfer" and level == "review" and "tekrar" in msg
               for s, level, msg in findings(lesson, similarity=similarity, similarity_threshold=.90))


def test_identical_option_set_flags_even_if_shuffled_and_correct_rotates():
    lesson = verbal_lesson()
    lesson.transfer.correct = lesson.initial.wrong[0]
    lesson.transfer.wrong = [lesson.initial.wrong[1], lesson.initial.correct]
    assert any(s == "transfer" and "seçenek" in msg.lower() for s, _, msg in findings(lesson))


@pytest.mark.parametrize("prompt", ["Yukarıdaki metne göre hangisi doğrudur?", "100 TL önce %20 zam ve sonra ..."])
def test_incomplete_question_stem_blocks(prompt):
    lesson = tutor.example()
    lesson.probe.prompt = prompt
    assert any(s == "probe" and level == "blocking" and "eksik" in msg for s, level, msg in findings(lesson))


def test_garbled_turkish_blocks():
    lesson = tutor.example()
    lesson.transfer.prompt = "YÃ¼zde iÅŸlemiyle son fiyat kaÃ§ TL?"
    assert any(s == "transfer" and level == "blocking" and "Türkçe" in msg for s, level, msg in findings(lesson))


@pytest.mark.parametrize("field,step", [("foundation", "probe"), ("strategy", "probe"), ("reading", "plain")])
def test_unrelated_support_is_flagged(field, step):
    lesson = tutor.example()
    setattr(lesson, field, "Başkentleri ve ülkeleri harita üzerinden eşleştir.")
    assert any(s == step and level == "blocking" and "destek" in msg.lower() for s, level, msg in findings(lesson))


def test_misconception_hint_on_different_topic_requires_review():
    lesson = tutor.example()
    lesson.misconceptions["Y1"] = SimpleNamespace(
        ad="Başlangıç tutarını kullanma yanılgısı",
        note="Başlangıç tutarını kontrol et.",
        hint="Türkiye'nin başkenti neresidir? Haritadan bul.",
    )
    assert any(s == "initial" and level == "review" and "ipucu" in msg.lower()
               for s, level, msg in findings(lesson))

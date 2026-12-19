from types import SimpleNamespace

import pytest

from backend.output.leak_guard import assert_no_leak


def _proj(
    title="Kütüphanede iki hafta",
    subject="Matematik",
    instruction="Metni oku ve soruyu yanıtla.",
    adapted_text="Okul kütüphanesinde ilk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi.",
    prompt="Hangi hafta daha fazla kitap ödünç verildi?",
    hint="Sayıları karşılaştır.",
):
    return SimpleNamespace(
        title=title,
        subject=subject,
        instruction=instruction,
        adapted_text=adapted_text,
        questions=[SimpleNamespace(prompt=prompt, hint=hint)],
    )


@pytest.mark.parametrize(
    "label",
    [
        "kolay",
        "zayıf öğrenci",
        "BEP",
        "özel eğitim",
        "tanı",
        "disleksi",
        "DEHB",
        "otizm",
        "destekli sürüm",
        "standart sürüm",
        "adım adım sürüm",
        "guided",
        "standard",
    ],
)
def test_forbidden_pedagogical_labels_blocked(label):
    proj = _proj(instruction=f"Bu {label} için yönergedir.")
    with pytest.raises(PermissionError):
        assert_no_leak(proj, {"q1": "İkinci hafta daha fazla."})


def test_forbidden_label_allowed_if_present_in_source_text():
    source = "Ali bu bulmacayı çok kolay buldu ve otizm farkındalık gününe katıldı."
    proj = _proj(adapted_text=source, prompt="Ali bulmacayı nasıl buldu?")
    assert_no_leak(proj, {"q1": "Çok beğendi."}, source_text=source)


@pytest.mark.parametrize(
    "marker",
    ["cevap anahtarı", "yanıt anahtarı", "beklenen yanıt", "öğretmene özel", "rubrik"],
)
def test_explicit_answer_markers_always_blocked(marker):
    source = f"Metinde {marker} kelimesi geçiyor olsa bile yasaktır."
    proj = _proj(adapted_text=source, title="Okuma")
    with pytest.raises(PermissionError):
        assert_no_leak(proj, {"q1": "Farklı bir yanıt."}, source_text=source)


def test_teacher_answer_leak_in_non_passage_fields_blocked():
    keys = {"q1": "İkinci hafta, 13 kitap fazla."}
    for field_kwargs in (
        {"title": "İkinci hafta, 13 kitap fazla."},
        {"instruction": "Sonuç ikinci hafta, 13 kitap fazla olur."},
        {"prompt": "İkinci hafta, 13 kitap fazla değil mi?"},
        {"hint": "İpucu: İkinci hafta, 13 kitap fazla."},
    ):
        with pytest.raises(PermissionError):
            assert_no_leak(_proj(**field_kwargs), keys)


def test_short_two_digit_answer_leak_blocked():
    with pytest.raises(PermissionError):
        assert_no_leak(_proj(hint="Fark 13 olmalı."), {"q1": "13"})


def test_reading_answer_inside_adapted_text_allowed():
    source = "Güneş doğarken kuşlar şakıdı ve ağaçlar yeşerdi."
    proj = _proj(
        adapted_text=source,
        prompt="Güneş doğarken ne oldu?",
        hint="İlk cümleyi dikkatle oku.",
    )
    assert_no_leak(proj, {"q1": "kuşlar şakıdı"}, source_text=source)


def test_rubric_criterion_leak_in_non_passage_blocked():
    keys = {
        "q1": {
            "answer": "İkinci hafta daha fazla.",
            "rubric": [
                {"criterion": "doğru haftayı seçme", "points": 1},
                {"criterion": "sayılara dayalı açıklama", "points": 1},
            ],
        }
    }
    with pytest.raises(PermissionError):
        assert_no_leak(_proj(instruction="Doğru haftayı seçme gerekir."), keys)
    # Clean projection passes
    assert_no_leak(_proj(), keys)


def test_turkish_casefold_word_boundary():
    # "tanı" must NOT falsely match "tanım"
    proj = _proj(prompt="Kavramın tanımını yaz.")
    assert_no_leak(proj, {"q1": "Kısa açıklama."})
    # "TANı" / "TANI" MUST match "tanı"
    proj_bad = _proj(prompt="TANI bilgisi eklendi.")
    with pytest.raises(PermissionError):
        assert_no_leak(proj_bad, {"q1": "Kısa açıklama."})

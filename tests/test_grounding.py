import pytest

from backend.quality.grounding import relevant


@pytest.mark.parametrize("question,evidence,expected", [
    ("Tepside satılan kesir nedir? 5/8 satıldı.", "Tepsinin 3/8 kesri satıldı.", True),
    ("Tepside satılan kesir nedir? 5/8 satıldı.", "Gezegenlerin 5/8 oranı gözlemlendi.", False),
    ("Bir ürün 20 TL'nin üstündedir.", "Bir gezi 20 TL'nin altındadır.", False),
    ("Soru 5: Güneş tutulması nedir?", "5 olayda tutulma gözlendi.", False),
    ("Ankara Türkiye'nin başkentidir.", "Ankara", True),
    ("Soru 3: Yanıtı bul.", "3", False),
])
def test_local_relevance_requires_a_subject_relationship(question, evidence, expected):
    assert relevant(question, evidence) is expected

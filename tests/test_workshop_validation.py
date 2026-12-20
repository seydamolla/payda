"""Publication must check the edited lesson, even after the teacher ticks review."""
import pytest
from fastapi.testclient import TestClient

from backend import tutor
from backend.main import create_app
from backend.quality.workshop import lesson_issues, memorization_error, source_error
from tests.lesson_fixture import example
from .test_jobs import prepare

ROOT = "/api/v1/learn"


def llm_lesson():
    lesson = example()
    lesson.generation_method = "llm"
    return lesson.model_dump()


@pytest.fixture()
def client(tmp_path):
    with TestClient(create_app(tmp_path / "quality.db"), base_url="http://localhost") as c:
        yield c


def publish(client, lesson, **extra):
    return client.post(ROOT + "/publish", json={
        "name": "8-A", "approved": True, "lesson": lesson,
        "reviewed": ["initial", "plain", "probe", "transfer"], **extra,
    })


def test_teacher_fields_stay_private(client):
    lesson = llm_lesson()
    lesson["misconceptions"]["Y1"].update(
        hint="İkinci yüzde hangi tutar üzerinden hesaplanıyor?",
        follow_up="Öğretmen için kontrol sorusu",
    )
    result = publish(client, lesson)
    assert result.status_code == 201, result.text
    student = client.post(f"{ROOT}/rooms/{result.json()['code']}/join")
    assert student.status_code == 200
    assert "follow_up" not in student.text and "Öğretmen için" not in student.text


@pytest.mark.parametrize("hint", ["Yeni tutar 198 TL olacak.", "Son fiyat 198,00 ₺ olur.", "96 TL seç."])
def test_hint_cannot_disclose_key_even_if_reviewed(client, hint):
    lesson = llm_lesson()
    lesson["misconceptions"]["Y1"]["hint"] = hint
    result = publish(client, lesson)
    assert result.status_code == 422
    assert "ipucu" in result.text.replace("İ", "i").lower()


def test_mixed_source_evidence_cannot_be_published(client):
    path = prepare(client)
    project = client.get(path).json()
    src = project["sources"][0]
    blocks = src["blocks"]
    lesson = llm_lesson()
    for block in blocks:
        block.pop("source_id")
    blocks[0]["text"] = " ".join(lesson[k]["prompt"] for k in ("initial", "probe", "transfer"))
    blocks[1].update(text="Bitkiler güneş ışığından yararlanır.", included=True, teacher_confirmed=True)
    client.put(path + "/sources/" + src["id"], json={"base_rev": project["rev"], "blocks": blocks}).raise_for_status()
    project = client.get(path).json()
    link = dict(project_id=project["id"], project_rev=project["rev"])
    for step in ("initial", "probe", "transfer"):
        lesson[step]["source_refs"] = [{"block_id": blocks[0]["id"], "excerpt": lesson[step]["prompt"]}]
    lesson["plain"]["source_refs"] = lesson["initial"]["source_refs"].copy()
    ok = publish(client, lesson, **link)
    assert ok.status_code == 201, ok.text
    assert publish(client, lesson).status_code == 422
    assert publish(client, lesson, **dict(link, project_rev=0)).status_code == 409
    refs = lesson["initial"]["source_refs"]
    refs.append({"block_id": blocks[1]["id"], "excerpt": blocks[1]["text"]})
    assert publish(client, lesson, **link).status_code == 422
    refs.pop()
    refs[0]["excerpt"] = "Bir ürüne önce zam yapılır."
    assert publish(client, lesson, **link).status_code == 422


def test_teacher_cannot_override_fraction_equivalence(client):
    lesson = llm_lesson()
    lesson["probe"].update(prompt="Kesrin yarısını hangi seçenek gösterir?",
                           correct="1/2", wrong=["0,5", "1/3"], explanation="İki eş parçadan biri.")
    assert publish(client, lesson).status_code == 422


def test_semantic_similarity_is_reviewable_and_not_a_hard_block(client):
    lesson = llm_lesson()
    client.app.state.question_similarity = lambda a, b: .97 if "çanta" in b else .15
    payload = dict(lesson=lesson, name="8-B", approved=True)
    result = client.post(ROOT + "/publish", json=payload)
    assert result.status_code == 422
    assert "tekrar" in result.json()["detail"] and result.json()["detail"].endswith("[transfer]")
    result = client.post(ROOT + "/publish", json=dict(payload, reviewed=["transfer"]))
    assert result.status_code == 201, result.text


def test_numbered_plain_twin_does_not_change_operands(client):
    lesson = llm_lesson()
    lesson["initial"]["prompt"] = "Soru 17: " + lesson["initial"]["prompt"]
    result = publish(client, lesson)
    assert result.status_code == 201, result.text


def test_source_cannot_be_justified_by_an_unrelated_explanation():
    lesson = example()
    question = lesson.initial
    unrelated = "Dünya Güneş çevresinde döner."
    question.explanation += " " + unrelated
    question.source_refs = [tutor.SourceRef(block_id="B1", excerpt=unrelated)]
    assert "initial" in source_error(lesson, {"B1": unrelated})


def test_incompatible_currency_or_empty_choice_blocks_even_after_review(client):
    lesson = llm_lesson()
    lesson["transfer"]["wrong"][0] = "198 USD"
    assert publish(client, lesson).status_code == 422
    lesson["transfer"]["wrong"][0] = " "
    assert publish(client, lesson).status_code == 422


def test_review_if_optional_similarity_service_times_out(client):
    def unavailable(a, b):
        raise TimeoutError("internal context")
    client.app.state.question_similarity = unavailable
    lesson = llm_lesson()
    result = client.post(ROOT + "/publish", json=dict(lesson=lesson, name="A", approved=True))
    assert result.status_code == 422
    assert "benzerlik" in result.text and "internal context" not in result.text


def test_explanation_cannot_leak_equivalent_transfer_amount(client):
    lesson = llm_lesson()
    lesson["initial"]["explanation"] += " Bir sonraki değeri 396/2 TL al."
    assert publish(client, lesson).status_code == 422


def test_web_citation_checks_each_excerpt():
    from backend.review import valid_citations

    text = "Güneş ışığı bitkilerin besin üretiminde kullanılır."
    other = "Dünya kendi ekseninde döner."
    blocks = {("src", "a"): text, ("src", "b"): other}
    item = dict(prompt="Bitkilerin besin üretiminde hangi enerji kaynağı kullanılır?",
                teacher_answer="Güneş ışığı", source_refs=[dict(source_id="src", block_id="a", excerpt=text)])
    assert valid_citations(item, blocks)
    item["source_refs"].append(dict(source_id="src", block_id="b", excerpt=other))
    assert not valid_citations(item, blocks)


def test_memorization_error_rejects_example_generation_method():
    lesson = example()
    lesson.generation_method = "example"
    assert memorization_error(lesson) == (
        "Hazır örnek ders kullanılamaz; kaynaktan veya konudan yeni soru üretin."
    )
    assert memorization_error(lesson, source="Fotosentez bitkilerin besin üretmesidir.") == (
        "Hazır örnek ders kullanılamaz; kaynaktan veya konudan yeni soru üretin."
    )


@pytest.mark.parametrize("step", ["initial", "plain", "probe", "transfer"])
def test_memorization_error_rejects_verbatim_prompt_copy_with_turkish_normalization(step):
    lesson = example()
    lesson.generation_method = "llm"
    copied = "BİTKİLER IŞIK ENERJİSİYLE BESİN ÜRETİR VE OKSİJEN VERİR..."
    getattr(lesson, step).prompt = copied
    source = "Fen notu:  Bitkiler   ışık enerjisiyle besin üretir ve oksijen verir.  Kloroplastta olur."
    assert memorization_error(lesson, source=source) is not None


def test_memorization_error_allows_short_source_or_non_verbatim_questions():
    lesson = example()
    lesson.generation_method = "llm"
    lesson.initial.prompt = "Fotosentez hangi organelde gerçekleşir?"
    lesson.initial.correct = "Kloroplast"
    lesson.initial.wrong = ["Mitokondri", "Ribozom"]
    lesson.plain.prompt = "Fotosentez nerede olur?"
    lesson.plain.correct = "Kloroplast"
    lesson.plain.wrong = ["Mitokondri", "Ribozom"]
    lesson.probe.prompt = "Bitkiler ışık enerjisini hangi süreçte kullanır?"
    lesson.probe.correct = "Fotosentez"
    lesson.probe.wrong = ["Solunum", "Boşaltım"]
    lesson.transfer.prompt = "Karanlıkta kalan bitki neden besin üretemez?"
    lesson.transfer.correct = "Işık olmadığı için"
    lesson.transfer.wrong = ["Su arttığı için", "Toprak soğuduğu için"]
    assert memorization_error(lesson, source="Bitkiler güneş ışığı ile kloroplastta besin üretir.") is None
    assert memorization_error(lesson, source="Kısa not") is None
    assert memorization_error(lesson, source=None) is None


@pytest.mark.parametrize("prompt,correct", [
    ("100 TL’lik bir ürün önce %20 zamlanıyor, sonra yeni fiyatı üzerinden %20 indirime giriyor. Son fiyat kaç TL?", "96 TL"),
    ("100 TL tutarındaki ürüne önce yüzde 20 zam sonra yüzde 20 indirim uygulanırsa sonuç nedir?", "96"),
    ("Başlangıç fiyatı 100 TL olan ürüne %20 zam ve %20 indirim yapılırsa ne kadar olur?", "₺96"),
])
def test_memorization_error_rejects_canned_percentage_leakage(prompt, correct):
    lesson = example()
    lesson.generation_method = "llm"
    lesson.initial.prompt = prompt
    lesson.initial.correct = correct
    unrelated_source = "Osmanlı Devleti 1299 yılında Söğüt çevresinde kurulmuştur."
    assert memorization_error(lesson, source=unrelated_source) == (
        "Kaynakla ilgisiz ezber soru algılandı. Verilen kaynağı kullanın."
    )


@pytest.mark.parametrize("source", [
    "Mağazada 100 TL olan gömleğe indirim yapıldı.",
    "Fiyatlara %20 oranında güncelleme uygulandı.",
    "Yeni dönemde YÜZDE 20 artış planlanıyor.",
    "Kısa not",
])
def test_memorization_error_allows_percentage_lesson_when_source_mentions_numbers_or_is_short(source):
    lesson = example()
    lesson.generation_method = "llm"
    assert memorization_error(lesson, source=source) is None


def test_lesson_issues_catches_wrong_math_answer_leaks_and_pedagogy():
    lesson = example()
    lesson.generation_method = "llm"
    lesson.probe.correct = "25 TL"
    lesson.initial.explanation += " Yeni soruda 198 TL ödenir."
    lesson.transfer.prompt = "Yukarıdaki metne göre hangisi doğrudur?"
    issues = list(lesson_issues(lesson))
    assert any(step == "probe" and level == "blocking" for step, level, _ in issues)
    assert any(step == "initial" and level == "blocking" and "yanıt" in msg.lower() for step, level, msg in issues)
    assert any(step == "transfer" and level == "blocking" and "eksik" in msg.lower() for step, level, msg in issues)

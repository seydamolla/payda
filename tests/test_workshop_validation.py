"""Publication must check the edited lesson, even after the teacher ticks review."""
import pytest
from fastapi.testclient import TestClient

from backend import tutor
from backend.main import create_app
from .test_jobs import prepare

ROOT = "/api/v1/learn"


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
    lesson = tutor.example().model_dump()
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
    lesson = tutor.example().model_dump()
    lesson["misconceptions"]["Y1"]["hint"] = hint
    result = publish(client, lesson)
    assert result.status_code == 422
    assert "ipucu" in result.text.lower()


def test_mixed_source_evidence_cannot_be_published(client):
    path = prepare(client)
    project = client.get(path).json()
    src = project["sources"][0]
    blocks = src["blocks"]
    lesson = tutor.example().model_dump()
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
    lesson = tutor.example().model_dump()
    lesson["probe"].update(prompt="Kesrin yarısını hangi seçenek gösterir?",
                           correct="1/2", wrong=["0,5", "1/3"], explanation="İki eş parçadan biri.")
    assert publish(client, lesson).status_code == 422


def test_semantic_similarity_is_reviewable_and_not_a_hard_block(client):
    lesson = tutor.example().model_dump()
    client.app.state.question_similarity = lambda a, b: .97 if "çanta" in b else .15
    payload = dict(lesson=lesson, name="8-B", approved=True)
    result = client.post(ROOT + "/publish", json=payload)
    assert result.status_code == 422
    assert "tekrar" in result.json()["detail"] and result.json()["detail"].endswith("[transfer]")
    result = client.post(ROOT + "/publish", json=dict(payload, reviewed=["transfer"]))
    assert result.status_code == 201, result.text


def test_numbered_plain_twin_does_not_change_operands(client):
    lesson = tutor.example().model_dump()
    lesson["initial"]["prompt"] = "Soru 17: " + lesson["initial"]["prompt"]
    result = publish(client, lesson)
    assert result.status_code == 201, result.text


def test_source_cannot_be_justified_by_an_unrelated_explanation():
    from backend.quality.workshop import source_error

    lesson = tutor.example()
    question = lesson.initial
    unrelated = "Dünya Güneş çevresinde döner."
    question.explanation += " " + unrelated
    question.source_refs = [tutor.WorkshopRef(block_id="B1", excerpt=unrelated)]
    assert "initial" in source_error(lesson, {"B1": unrelated})


def test_incompatible_currency_or_empty_choice_blocks_even_after_review(client):
    lesson = tutor.example().model_dump()
    lesson["transfer"]["wrong"][0] = "198 USD"
    assert publish(client, lesson).status_code == 422
    lesson["transfer"]["wrong"][0] = " "
    assert publish(client, lesson).status_code == 422


def test_review_if_optional_similarity_service_times_out(client):
    def unavailable(a, b):
        raise TimeoutError("internal context")
    client.app.state.question_similarity = unavailable
    lesson = tutor.example().model_dump()
    result = client.post(ROOT + "/publish", json=dict(lesson=lesson, name="A", approved=True))
    assert result.status_code == 422
    assert "benzerlik" in result.text and "internal context" not in result.text


def test_explanation_cannot_leak_equivalent_transfer_amount(client):
    lesson = tutor.example().model_dump()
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

import pytest
import pymupdf
from fastapi.testclient import TestClient

from backend.ai import AnswerKeyEntry, GenerationOutput
from backend.api.main import create_app
from backend.api.schemas import ProjectModel
from backend.main import create_app as create_web

ROOT = "/api/v1/projects"
GOAL = "Kaynakları karşılaştırır."
SOURCES = ["Kütüphanede roman ve hikâye kitapları bulunur.",
           "Kütüphanede roman ve hikâye kitapları ödünç verilir."]


def answer_key(item_id, points):
    return AnswerKeyEntry(
        item_id=item_id,
        answer="Roman ve hikâye kitapları",
        explanation=f"Açıklama {points}",
        total_points=points,
        rubric=[
            dict(
                criterion=f"Ölçüt {points}", points=points, expected_evidence="Gerekçe"
            )
        ],
    )


@pytest.fixture
def mobile(tmp_path):
    app = create_app(data_dir=tmp_path, run_jobs_in_thread=False)
    with TestClient(app) as client:
        yield client, app.state.store
    app.state.store.close()


def seed(store):
    blocks = [
        dict(
            id=f"b{i}",
            source_id="s",
            text=SOURCES[i - 1],
            order=i,
            teacher_confirmed=True,
        )
        for i in (1, 2)
    ]
    items = [
        dict(
            id=f"q{i}",
            order=i,
            prompt="Kütüphanede hangi kitaplar bulunur?" if i == 1 else "Kütüphanede hangi kitaplar ödünç verilir?",
            teacher_answer="Roman ve hikâye kitapları",
            source_refs=[dict(source_id="s", block_id=f"b{i}", excerpt=SOURCES[i - 1])],
        )
        for i in (1, 2)
    ]
    project = ProjectModel(
        id="demo",
        subject="Türkçe",
        grade_level=6,
        status="IN_REVIEW",
        question_count=2,
        learning_goal=GOAL,
        support_preferences={"standard": {}},
        created_at="2026",
        updated_at="2026",
        sources=[
            dict(
                id="s", project_id="demo", kind="text", blocks=blocks, created_at="2026"
            )
        ],
        current_revision=dict(
            rev=0,
            learning_goal=GOAL,
            updated_at="2026",
            variants=[
                dict(
                    id="v",
                    kind="standard",
                    label="Standart",
                    supports={},
                    items=items,
                    estimated_pages=1,
                )
            ],
        ),
    )
    store.save_project(
        project, answer_keys={"standard": [answer_key("q2", 20), answer_key("q1", 25)]}
    )
    return project


@pytest.mark.parametrize(
    "case",
    ["empty", "missing", "foreign", "excluded", "unconfirmed", "excerpt", "valid"],
)
def test_approval_checks_every_source(mobile, case):
    client, store = mobile
    project = seed(store)
    item = project.current_revision.variants[0].items[0]
    ref = item.source_refs[0]
    second = project.sources[0].blocks[1]
    item.source_refs.append(
        ref.model_copy(update={"block_id": "b2", "excerpt": SOURCES[1]})
    )
    if case == "empty":
        item.source_refs.clear()
    elif case == "missing":
        ref.block_id = "unknown"
    elif case == "foreign":
        ref.source_id = "another"
    elif case == "excluded":
        second.included = False
    elif case == "unconfirmed":
        second.teacher_confirmed = False
    elif case == "excerpt":
        ref.excerpt = SOURCES[1]
    store.save_project(project, expected_rev=project.rev)
    response = client.post(ROOT + "/demo/approve", json={"base_rev": 0})
    assert response.status_code == (200 if case == "valid" else 422), response.text
    saved = store.get_project("demo")
    assert (saved.status == "APPROVED") == (case == "valid")
    if case != "valid":
        checks = client.post(ROOT + "/demo/checks", json={"base_rev": saved.rev}).json()
        expected = "MISSING_SOURCE_REF" if case == "empty" else "INVALID_SOURCE_REF"
        assert any(f["code"] == expected for f in checks["findings"])
    if case == "valid":
        assert len(saved.current_revision.variants[0].items[0].source_refs) == 2


def test_review_cannot_override_invalid_reference(mobile):
    client, store = mobile
    project = seed(store)
    project.current_revision.variants[0].items[0].source_refs.clear()
    store.save_project(project, expected_rev=project.rev)
    path = ROOT + "/demo"
    checks = client.post(path + "/checks", json={"base_rev": 0}).json()
    finding = next(f for f in checks["findings"] if f["code"] == "MISSING_SOURCE_REF")
    review = client.post(
        path + "/findings/" + finding["id"] + "/review",
        json={
            "base_rev": checks["rev"],
            "status": "RESOLVED",
            "rationale": "Öğretmen bu soruyu gözden geçirdi.",
        },
    )
    assert review.status_code == 200
    rev = store.get_project("demo").rev
    assert client.post(path + "/approve", json={"base_rev": rev}).status_code == 422


@pytest.mark.parametrize("target", [None, "q2"])
def test_regeneration_preserves_stored_rubric_and_pdf(mobile, target, monkeypatch):
    client, store = mobile
    project = seed(store)
    variant = project.current_revision.variants[0]
    variant.items[0].is_locked = target is None
    store.save_project(project, expected_rev=project.rev)
    old = store.get_answer_keys("demo")["standard"][1]
    variant.items[1].prompt = "Kütüphaneden hangi kitapları ödünç alabiliriz?"
    output = GenerationOutput(
        variants=[variant],
        teacher_answer_keys={"standard": [answer_key("q1", 10), answer_key("q2", 15)]},
    )

    class Generator:
        def generate(self, request):
            return output

    monkeypatch.setattr(client.app.state.service, "_generator_factory", Generator)
    body = dict(base_rev=0, learning_goal=GOAL, support_preferences={"standard": {}})
    if target:
        body.update(regenerate_item_id=target, variant_kind="standard")
    response = client.post(ROOT + "/demo/generate", json=body)
    assert response.status_code == 202 and response.json()["status"] == "SUCCEEDED"
    entries = store.get_answer_keys("demo")["standard"]
    assert entries[0] == old
    assert entries[1] == answer_key("q2", 15).model_dump()
    rev = store.get_project("demo").rev
    approved = client.post(ROOT + "/demo/approve", json={"base_rev": rev})
    assert approved.status_code == 200, approved.text
    export = client.post(
        ROOT + "/demo/exports",
        json={
            "base_rev": approved.json()["rev"],
            "kind": "teacher_key",
            "preview_confirmed": True,
        },
    )
    assert export.status_code == 201, export.text
    pdf = client.get(ROOT + "/demo/exports/" + export.json()["id"] + "/download")
    with pymupdf.open(stream=pdf.content, filetype="pdf") as doc:
        text = " ".join(page.get_text().replace("\xa0", " ") for page in doc)
        assert all(
            part in text for part in ("25 puan", "Açıklama 25", "Ölçüt 25", "15 puan")
        ), text


@pytest.mark.parametrize("length", [4, 5, 800, 801])
def test_mobile_goal_before_enqueue(mobile, monkeypatch, length):
    client, store = mobile
    seed(store)
    calls = []

    def record(project, payload):
        from types import SimpleNamespace

        calls.append(payload.learning_goal)
        return SimpleNamespace(id="test", status="QUEUED")

    monkeypatch.setattr(client.app.state.service, "enqueue_generation_job", record)
    goal = "ö" * length
    response = client.post(
        ROOT + "/demo/generate",
        json={
            "base_rev": 0,
            "learning_goal": "  " + goal + "  ",
            "support_preferences": {"standard": {}},
        },
    )
    valid = length in (5, 800)
    assert response.status_code == (202 if valid else 422)
    assert calls == ([goal] if valid else [])


def test_equal_subjects_are_independent(mobile, tmp_path):
    client, store = mobile
    with TestClient(
        create_web(tmp_path / "web.sqlite"), base_url="http://localhost"
    ) as web:
        body = dict(
            base_rev=0,
            subject="Türkçe",
            grade_level=6,
            estimated_minutes=20,
            question_count=1,
            output_language="tr",
        )
        a = client.post(ROOT, json=body).json()
        b = web.post(ROOT, json=body).json()
        assert a["id"] != b["id"]
        assert [p["id"] for p in web.get(ROOT).json()] == [b["id"]]
        assert [p.id for p in store.list_projects()] == [a["id"]]
        assert web.delete(ROOT + "/" + b["id"]).is_success
        assert client.get(ROOT + "/" + a["id"]).status_code == 200


def test_fully_locked_variant_skips_generation(mobile, monkeypatch):
    client, store = mobile
    project = seed(store)
    project.question_count = 1
    items = project.current_revision.variants[0].items
    items.pop()
    items[0].is_locked = True
    store.save_project(project, expected_rev=0)
    monkeypatch.setattr(
        client.app.state.service,
        "_generator_factory",
        lambda: pytest.fail("unexpected AI call"),
    )
    response = client.post(
        ROOT + "/demo/generate",
        json={
            "base_rev": 0,
            "learning_goal": GOAL,
            "support_preferences": {"standard": {}},
        },
    )
    assert response.json()["status"] == "SUCCEEDED"
    saved = store.get_project("demo")
    assert saved.current_revision.variants[0].items == items
    assert store.get_answer_keys("demo") == {
        "standard": [answer_key("q1", 25).model_dump()]
    }


def test_edited_question_loses_only_its_own_rubric(mobile):
    client, store = mobile
    seed(store)
    response = client.patch(
        ROOT + "/demo/revisions",
        json={
            "base_rev": 0,
            "variant_kind": "standard",
            "item_id": "q2",
            "teacher_answer": "Yeni yanıt",
        },
    )
    assert response.status_code == 200
    assert store.get_answer_keys("demo") == {
        "standard": [answer_key("q1", 25).model_dump()]
    }


@pytest.mark.parametrize("second_language", [True, False])
def test_locked_and_generated_variants_keep_separate_keys(mobile, monkeypatch, second_language):
    client, store = mobile
    project = seed(store)
    locked = project.current_revision.variants[0]
    generated = locked.model_copy(deep=True, update={"id": "v2", "kind": "supported"})
    locked.material_intro = "Önce soruyu okuyun."
    locked.supports.second_language = True
    locked.second_language_note = "Read the question first."
    for item in locked.items:
        item.is_locked = True
    store.save_project(project, expected_rev=0)

    class Generator:
        def generate(self, request):
            assert set(request.support_preferences) == {"supported"}
            assert {k.item_id: k.total_points for k in request.existing_answer_keys["standard"]} == {
                "q1": 25, "q2": 20,
            }
            return GenerationOutput(
                variants=[generated],
                teacher_answer_keys={"supported": [answer_key("q2", 15), answer_key("q1", 10)]},
            )

    monkeypatch.setattr(client.app.state.service, "_generator_factory", Generator)
    response = client.post(ROOT + "/demo/generate", json={
        "base_rev": 0, "learning_goal": GOAL,
        "support_preferences": {"standard": {"second_language": second_language}, "supported": {}},
    })
    assert response.status_code == 202 and response.json()["status"] == "SUCCEEDED"
    standard, supported = store.get_project("demo").current_revision.variants
    assert standard.items == locked.items
    assert standard.material_intro == locked.material_intro
    assert standard.supports.second_language is second_language
    assert standard.second_language_note == (locked.second_language_note if second_language else None)
    assert supported == generated
    assert store.get_answer_keys("demo") == {
        "standard": [answer_key("q1", 25).model_dump(), answer_key("q2", 20).model_dump()],
        "supported": [answer_key("q1", 10).model_dump(), answer_key("q2", 15).model_dump()],
    }

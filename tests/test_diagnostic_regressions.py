"""H3/H4 counterexamples using the local engine with mocked Ollama responses."""

import json
from unittest.mock import patch

import pymupdf
import pytest
from fastapi.testclient import TestClient

from backend.ai import ContentGenerator, HardwareProfile, RetryManager, VariantSupportConfig
from backend.ai.schemas import AnswerKeyEntry, GeneratedItem, GeneratedVariant, SourceRef
from backend.api.main import create_app
from backend.api.schemas import BlockModel, ProjectModel, RevisionModel, SourceModel
from backend.tests.test_ai_engine import _mock_ollama_client, _sample_concept_json, _sample_variant_json


GOAL = "Kesirlerle kalan miktarı hesaplayın."
NOW = "2026-12-19T00:00:00Z"
SUPPORTS = {"standard": VariantSupportConfig()}
REAL_REF = SourceRef(source_id="source-2", block_id="block-2")


@pytest.fixture(autouse=True)
def fixed_hardware(monkeypatch):
    monkeypatch.setattr("backend.ai.model_manager.ModelManager.detect_hardware", lambda self: HardwareProfile(
        gpu_available=False, ram_total_gb=16, ram_available_gb=10, cpu_logical_cores=8,
    ))


def _seed_project(app, items=None, keys=(), supports=SUPPORTS, first_text="Bitkiler su ve ışığa ihtiyaç duyar."):
    sources = [
        SourceModel(
            id=source_id, project_id="p", kind="text", created_at=NOW,
            blocks=[BlockModel(id=block_id, source_id=source_id, order=1, text=content,
                               included=included, teacher_confirmed=True)],
        )
        for source_id, block_id, content, included in [
            ("source-1", "block-1", first_text, True),
            ("source-2", "block-2", "Tepsinin sabah 3/8, öğleden sonra 2/8 kesri satıldı.", True),
            ("source-3", "block-3", "Başka bir tepside 7/8 börek var.", False),
        ]
    ]
    revision = None if items is None else RevisionModel(
        rev=1, learning_goal=GOAL, updated_at=NOW,
        variants=[GeneratedVariant(id="var-1", kind="standard", label="Standart",
                                   supports=supports["standard"], items=items, estimated_pages=1.0,
                                   material_intro="Önceki giriş", second_language_note="Read the question." if supports["standard"].second_language else None)],
    )
    return app.state.store.save_project(
        ProjectModel(id="p", rev=1, status="SOURCES_READY" if items is None else "IN_REVIEW",
                     subject="Matematik", grade_level=5, support_preferences=supports,
                     learning_goal=GOAL, question_count=len(items) if items else 1,
                     sources=sources, current_revision=revision, created_at=NOW, updated_at=NOW),
        answer_keys={"standard": list(keys)},
    )


def _generate(client, project, **extra):
    response = client.post("/api/v1/projects/p/generate", json={
        "base_rev": project.rev, "learning_goal": GOAL,
        "support_preferences": {kind: config.model_dump() for kind, config in project.support_preferences.items()}, **extra,
    })
    assert response.status_code == 202, response.text
    job = client.get(f"/api/v1/jobs/{response.json()['job_id']}").json()
    assert job["status"] == "SUCCEEDED", job
    return client.get("/api/v1/projects/p").json()


def _mock_generator(responses):
    return ContentGenerator(
        client=_mock_ollama_client(responses),
        retry_manager=RetryManager(max_attempts=2, base_backoff_seconds=0, sleep_fn=lambda _: None),
    )


@pytest.mark.parametrize("refs", [None, [], ["unknown"], ["block-3"], ["block-2", "unknown"],
                                  ["block-2", "block-1"], ["block-1", "block-2"]])
def test_h3_invalid_model_references_retry_and_prevent_approval(tmp_path, refs):
    draft = json.loads(_sample_variant_json(count=1, with_supports=False))
    if refs is None:
        del draft["items"][0]["source_block_ids"]
    else:
        draft["items"][0]["source_block_ids"] = refs
    generator = _mock_generator([_sample_concept_json("block-2"), json.dumps(draft), json.dumps(draft)])
    app = create_app(data_dir=tmp_path, generator_factory=lambda: generator, run_jobs_in_thread=False)
    project = _seed_project(app)
    client = TestClient(app)
    with patch.object(generator.client, "generate_structured", wraps=generator.client.generate_structured) as calls:
        updated = _generate(client, project)
        assert calls.call_count == 3  # one concept call and two attempts to repair the source references
    revision = updated["current_revision"]
    assert revision["variants"][0]["items"][0]["source_refs"] == []
    assert revision["checks"]["failed_count"] > 0
    approval = client.post("/api/v1/projects/p/approve", json={"base_rev": updated["rev"]})
    assert approval.status_code == 422


@pytest.mark.parametrize("refs", [["block-2"], ["block-2", "block-1"]])
def test_h3_valid_model_references_preserved(tmp_path, refs):
    draft = json.loads(_sample_variant_json(count=1, with_supports=False))
    draft["items"][0]["source_block_ids"] = refs
    generator = _mock_generator([_sample_concept_json("block-2"), json.dumps(draft)])
    app = create_app(data_dir=tmp_path, generator_factory=lambda: generator, run_jobs_in_thread=False)
    client = TestClient(app)
    updated = _generate(client, _seed_project(app, first_text="Tepsinin kalan kesrini bütünden çıkararak bul."))
    revision = updated["current_revision"]
    assert [ref["block_id"] for ref in revision["variants"][0]["items"][0]["source_refs"]] == refs
    assert revision["checks"]["failed_count"] == 0
    assert client.post("/api/v1/projects/p/approve", json={"base_rev": updated["rev"]}).status_code == 200


def _existing_item(item_id, order=1, locked=True):
    return GeneratedItem(id=item_id, order=order, prompt="Tepside satılan kesir nedir?", teacher_answer="5/8 satıldı.",
                         source_refs=[REAL_REF], is_locked=locked)


@pytest.mark.parametrize("ref", [SourceRef(source_id="source-1", block_id="block-2"),
                                 SourceRef(source_id="source-3", block_id="block-3"),
                                 SourceRef(source_id="source-1", block_id="unknown")])
def test_h3_stored_reference_must_match_source_and_included_block(tmp_path, ref):
    app = create_app(data_dir=tmp_path, run_jobs_in_thread=False)
    project = _seed_project(app, [_existing_item("q1").model_copy(update={"source_refs": [REAL_REF, ref]})])
    client = TestClient(app)
    checks = client.post("/api/v1/projects/p/checks", json={"base_rev": project.rev}).json()
    assert checks["checks"]["failed_count"] > 0
    assert client.post("/api/v1/projects/p/approve", json={"base_rev": checks["rev"]}).status_code == 422
    finding = next(f for f in checks["findings"] if f["code"] == "INVALID_SOURCE_REF")
    reviewed = client.post(f"/api/v1/projects/p/findings/{finding['id']}/review", json={
        "base_rev": checks["rev"], "status": "ACKNOWLEDGED", "rationale": "Kaynak kontrol edildi.",
    })
    # The reference itself still needs to be repaired before approval.
    assert reviewed.status_code == 200
    current = client.get("/api/v1/projects/p").json()
    assert client.post("/api/v1/projects/p/approve", json={"base_rev": current["rev"]}).status_code == 422


@pytest.mark.parametrize("source_text,excerpt,valid", [
    ("Tepsinin kalan kesri bütünden satılan kesir çıkarılarak bulunur.", None, True),
    ("Tepsinin kalan kesri bütünden satılan kesir çıkarılarak bulunur.", "satılan kesir", True),
    ("Gezegenlerin 5/8 oranı gözlemlendi.", None, False),
    ("Tepsinin kalan kesri bütünden satılan kesir çıkarılarak bulunur. Gezegenlerin 5/8 oranı gözlemlendi.",
     "Gezegenlerin 5/8 oranı gözlemlendi.", False),
    ("Tepsinin kalan kesri bütünden satılan kesir çıkarılarak bulunur.", "Satılan kesir", False),
])
def test_h3_stored_each_reference_requires_relevant_exact_evidence(tmp_path, source_text, excerpt, valid):
    app = create_app(data_dir=tmp_path, run_jobs_in_thread=False)
    item = _existing_item("q1")
    item.source_refs.append(SourceRef(source_id="source-1", block_id="block-1", excerpt=excerpt))
    project = _seed_project(app, [item], first_text=source_text)
    client = TestClient(app)
    checks = client.post("/api/v1/projects/p/checks", json={"base_rev": project.rev}).json()
    assert (checks["checks"]["failed_count"] == 0) is valid
    approval = client.post("/api/v1/projects/p/approve", json={"base_rev": checks["rev"]})
    assert approval.status_code == (200 if valid else 422)
    if not valid:
        finding = next(f for f in checks["findings"] if f["code"] == "INVALID_SOURCE_REF")
        reviewed = client.post(f"/api/v1/projects/p/findings/{finding['id']}/review", json={
            "base_rev": checks["rev"], "status": "ACKNOWLEDGED", "rationale": "Kaynak kontrol edildi.",
        })
        assert reviewed.status_code == 200
        current = client.get("/api/v1/projects/p").json()
        assert client.post("/api/v1/projects/p/approve", json={"base_rev": current["rev"]}).status_code == 422


def _old_key(item_id, points):
    return AnswerKeyEntry(item_id=item_id, answer="5/8 satıldı.", explanation="Önceki açıklama: 3/8 + 2/8 = 5/8.",
                          total_points=points, rubric=[{"criterion": "Önceki ölçüt", "points": points,
                                                       "expected_evidence": "Önceki kanıt"}])


def test_h4_fully_locked_regeneration_skips_model_and_preserves_key(tmp_path):
    generator = _mock_generator([_sample_concept_json("block-2"),
                                 _sample_variant_json(count=1, block_id="block-2", with_supports=False)])
    app = create_app(data_dir=tmp_path, generator_factory=lambda: generator, run_jobs_in_thread=False)
    key = _old_key("q1", 25)
    project = _seed_project(app, [_existing_item("q1")], [key],
                            supports={"standard": VariantSupportConfig(second_language=True)})
    client = TestClient(app)
    with (
        patch.object(generator.client, "generate_structured", wraps=generator.client.generate_structured) as calls,
        patch.object(generator.model_manager, "select_best_available_model", side_effect=AssertionError("No model needed")),
    ):
        updated = _generate(client, project, variant_kind="standard")
        assert calls.call_count == 0
    variant = updated["current_revision"]["variants"][0]
    items = variant["items"]
    assert len(items) == 1 and items[0]["id"] == "q1"
    assert variant["material_intro"] == "Önceki giriş"
    assert variant["second_language_note"] == "Read the question."
    assert app.state.store.get_answer_keys("p")["standard"] == [key.model_dump()]
    approved = client.post("/api/v1/projects/p/approve", json={"base_rev": updated["rev"]})
    assert approved.status_code == 200
    artifact = client.post("/api/v1/projects/p/exports", json={
        "base_rev": approved.json()["rev"], "kind": "teacher_key", "preview_confirmed": True,
    })
    assert artifact.status_code == 201
    pdf = client.get(artifact.json()["download_url"])
    assert pdf.status_code == 200
    with pymupdf.open(stream=pdf.content, filetype="pdf") as doc:
        content = "\n".join(page.get_text() for page in doc).replace("\xa0", " ")
    assert "25 puan" in content and "Önceki açıklama" in content and "Önceki ölçüt" in content


@pytest.mark.parametrize("old_key_present", [True, False])
def test_h4_partial_regeneration_preserves_untouched_key_by_id(tmp_path, old_key_present):
    generator = _mock_generator([_sample_variant_json(count=1, block_id="block-2", with_supports=False)])
    app = create_app(data_dir=tmp_path, generator_factory=lambda: generator, run_jobs_in_thread=False)
    retained = _old_key("q1", 25)
    replaced = _old_key("q2", 50)
    # Deliberately reverse the key order to require matching by ID, and include legacy missing keys.
    old_keys = [replaced, retained] if old_key_present else [replaced]
    project = _seed_project(app, [_existing_item("q1", locked=False), _existing_item("q2", 2, False)], old_keys)
    updated = _generate(TestClient(app), project, variant_kind="standard", regenerate_item_id="q2")
    items = updated["current_revision"]["variants"][0]["items"]
    assert items[0]["prompt"] == project.current_revision.variants[0].items[0].prompt
    assert items[1]["id"] == "q2" and items[1]["prompt"] != project.current_revision.variants[0].items[1].prompt
    keys = {key["item_id"]: key for key in app.state.store.get_answer_keys("p")["standard"]}
    if old_key_present:
        assert keys["q1"] == retained.model_dump()
    else:
        assert "q1" not in keys
    assert keys["q2"]["total_points"] == 10
    assert keys["q2"]["rubric"][0]["criterion"] == "Satılan toplam kesri bulma"


@pytest.mark.parametrize("mode", ["unrelated", "too_many", "broken", "corrected"])
def test_h3_h4_grounding_and_regen_edge_cases(tmp_path, mode):
    draft = json.loads(_sample_variant_json(count=1, block_id="block-2", with_supports=False))
    if mode == "unrelated":
        draft["items"][0]["source_block_ids"] = ["block-1"]
    if mode == "too_many":
        draft["items"] *= 2
    raw = json.dumps(draft)
    replies = {
        "unrelated": [_sample_concept_json("block-2"), raw, raw],
        "too_many": [_sample_concept_json("block-2"), raw, raw],
        "broken": ["{", "{"],
        "corrected": ["{", raw],
    }
    generator = _mock_generator(replies[mode])
    app = create_app(data_dir=tmp_path, generator_factory=lambda: generator, run_jobs_in_thread=False)
    old = _old_key("q1", 25)
    project = _seed_project(app, [_existing_item("q1"), _existing_item("q2", 2, False)], [old])
    with TestClient(app) as client:
        payload = {
            "base_rev": project.rev,
            "learning_goal": GOAL,
            "support_preferences": {"standard": {}},
            "variant_kind": "standard",
        }
        if mode in ("broken", "corrected"):
            payload["regenerate_item_id"] = "q2"
        res = client.post("/api/v1/projects/p/generate", json=payload)
        assert res.status_code == 202
        job = client.get(f"/api/v1/jobs/{res.json()['job_id']}").json()
        final = client.get("/api/v1/projects/p").json()
        rev = final["current_revision"]
        items = rev["variants"][0]["items"]
        keys = app.state.store.get_answer_keys("p")["standard"]
        approval = client.post("/api/v1/projects/p/approve", json={"base_rev": final["rev"]})
        assert old.model_dump() in keys
        if mode == "unrelated":
            assert job["status"] == "SUCCEEDED"
            assert items[-1]["source_refs"] == []
            assert any(f["code"] == "MISSING_SOURCE_REF" and f["severity"] == "blocking" for f in rev["findings"])
            assert approval.status_code == 422
        elif mode == "too_many":
            # The generator rejects excess items before a new revision is saved.
            assert job["status"] == "FAILED"
            assert [i["id"] for i in items] == ["q1", "q2"]
            assert items == project.current_revision.variants[0].model_dump(mode="json")["items"]
        elif mode == "broken":
            assert job["status"] == "FAILED"
            assert [i["id"] for i in items] == ["q1", "q2"]
        elif mode == "corrected":
            assert job["status"] == "SUCCEEDED"
            assert len(items) == 2
            assert approval.status_code == 200


def test_stored_revision_still_checks_count_and_weak_references(tmp_path):
    # A previously saved revision need not have passed the current generator.
    from backend.api.service import run_deterministic_checks

    app = create_app(data_dir=tmp_path, run_jobs_in_thread=False)
    item = _existing_item("q1").model_copy(update={
        "prompt": "Tepsinin satılan ve kalan kesrini bulunuz.",
        "source_refs": [SourceRef(source_id="source-1", block_id="block-1")],
    })
    project = _seed_project(app, [item]).model_copy(update={"question_count": 2})
    _, findings = run_deterministic_checks(project)
    issues = {(f.code, f.severity) for f in findings}
    assert ("INVALID_SOURCE_REF", "blocking") in issues
    assert ("QUESTION_COUNT_MISMATCH", "blocking") in issues

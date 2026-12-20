"""Integration tests for PAYDA V4 FastAPI backend (backend/api)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from backend.tests.test_ai_engine import _mock_cloud_client
import pymupdf
from fastapi.testclient import TestClient
from PIL import Image

from backend.ai import CloudError, ContentGenerator, RetryManager
from backend.api.main import create_app


def _make_png_bytes(width: int = 240, height: int = 160) -> bytes:
    img = Image.new("RGB", (width, height), color=(210, 210, 210))
    for x in range(40, 200):
        img.putpixel((x, 80), (40, 40, 40))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_text((50, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _mock_ai_generator(block_id_holder: dict[str, str], *, inject_forbidden: bool = False) -> ContentGenerator:
    def _concept_json() -> str:
        bid = block_id_holder["id"]
        return json.dumps(
            {
                "analysis": {
                    "subject": "Matematik",
                    "detected_topic": "Eşit paydalı kesirler",
                    "subtopics": ["Kesir toplama"],
                    "estimated_difficulty": "intermediate",
                    "language": "tr",
                    "summary": "Tepside satılan ve kalan payların hesaplanması.",
                    "prerequisites": ["Bütün-parça"],
                },
                "concepts": [
                    {
                        "term": "Payda",
                        "definition": "Bütünün bölündüğü eş parça sayısı.",
                        "importance": "core",
                        "source_block_ids": [bid],
                    }
                ],
                "suggested_learning_goals": [
                    {
                        "statement": "Öğrenci eşit paydalı kesir problemlerini çözer.",
                        "bloom_level": "apply",
                        "measurable_indicator": "Kalan kesri doğru bulur.",
                    }
                ],
            },
            ensure_ascii=False,
        )

    def _variant_json(include_supports: bool) -> str:
        bid = block_id_holder["id"]
        extra = " kolay" if inject_forbidden else ""
        return json.dumps(
            {
                "material_intro": "Kesir problemini adım adım inceleyelim.",
                "second_language_note": None,
                "items": [
                    {
                        "prompt": f"Fırında sabah 3/8, öğleden sonra 2/8 börek satıldı. Kaçta kaçı kaldı?{extra}",
                        "question_type": "step_problem",
                        "choices": None,
                        "hints": ["Satılan payları önce toplayın."] if include_supports else [],
                        "step_guides": (
                            ["1. 3/8 ile 2/8 kesrini topla.", "2. 8/8 kesrinden çıkar."]
                            if include_supports
                            else []
                        ),
                        "glossary_terms": [],
                        "source_block_ids": [bid],
                        "teacher_answer": "GIZLI_OGRETMEN_CEVABI_3_BOLU_8",
                        "explanation": "Toplam 5/8 satıldı, geriye 3/8 kaldı.",
                        "total_points": 10,
                        "rubric": [
                            {
                                "criterion": "Doğru işlem ve sonuç",
                                "points": 10,
                                "expected_evidence": "5/8 ve 3/8 değerlerini gösterir.",
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        )

    responses = [_concept_json(), _variant_json(False), _variant_json(True)]

    return ContentGenerator(
        client=_mock_cloud_client(responses),
        retry_manager=RetryManager(max_attempts=1, base_backoff_seconds=0.0, sleep_fn=lambda _: None),
    )


def test_full_api_workflow_and_export_separation(tmp_path: Path) -> None:
    block_id_holder = {"id": ""}
    app = create_app(
        data_dir=tmp_path,
        generator_factory=lambda: _mock_ai_generator(block_id_holder),
        run_jobs_in_thread=False,
    )
    client = TestClient(app)

    # 1. Health check
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["service"] == "payda-mobile"
    assert "sync-draft" in client.get("/api/v1/capabilities").json()["capabilities"]

    # 2. Forbidden term blocked on project creation (422)
    bad_proj = client.post(
        "/api/v1/projects",
        json={
            "base_rev": 0,
            "subject": "BEP Matematik",
            "grade_level": 5,
            "output_language": "tr",
            "estimated_minutes": 20,
            "question_count": 1,
        },
    )
    assert bad_proj.status_code == 422

    # 3. Create project
    create_res = client.post(
        "/api/v1/projects",
        json={
            "base_rev": 0,
            "subject": "Matematik",
            "grade_level": 5,
            "output_language": "tr",
            "estimated_minutes": 25,
            "question_count": 1,
        },
    )
    assert create_res.status_code == 201
    proj = create_res.json()
    project_id = proj["id"]
    assert proj["rev"] == 0

    # 4. Add text source + verify base_rev conflict (409)
    src_res = client.post(
        f"/api/v1/projects/{project_id}/sources",
        json={
            "base_rev": 0,
            "kind": "text",
            "text": "Bir fırında sabah 3/8 börek, öğleden sonra 2/8 börek satılmıştır.",
        },
    )
    assert src_res.status_code == 201
    src = src_res.json()
    block_id_holder["id"] = src["blocks"][0]["id"]

    conflict_res = client.post(
        f"/api/v1/projects/{project_id}/sources",
        json={"base_rev": 0, "kind": "text", "text": "Eski sürüm isteği"},
    )
    assert conflict_res.status_code == 409
    assert conflict_res.json()["current_rev"] == 1

    # 5. Confirm block (rev 1 -> 2)
    confirm_res = client.put(
        f"/api/v1/projects/{project_id}/sources/{src['id']}",
        json={
            "base_rev": 1,
            "blocks": [
                {
                    "id": src["blocks"][0]["id"],
                    "text": src["blocks"][0]["text"],
                    "order": 1,
                    "included": True,
                    "teacher_confirmed": True,
                }
            ],
        },
    )
    assert confirm_res.status_code == 200
    proj = client.get(f"/api/v1/projects/{project_id}").json()
    assert proj["rev"] == 2

    # 6. Generate via mocked cloud providers
    gen_res = client.post(
        f"/api/v1/projects/{project_id}/generate",
        json={
            "base_rev": proj["rev"],
            "learning_goal": "Öğrenci eşit paydalı kesir problemini çözer.",
            "support_preferences": proj["support_preferences"],
        },
    )
    assert gen_res.status_code == 202
    job_id = gen_res.json()["job_id"]
    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "SUCCEEDED"

    proj = client.get(f"/api/v1/projects/{project_id}").json()
    assert proj["status"] == "IN_REVIEW"
    assert len(proj["current_revision"]["variants"]) == 2
    assert proj["current_revision"]["variants"][0]["material_intro"]
    premature = client.post(
        f"/api/v1/projects/{project_id}/exports",
        json={"base_rev": proj["rev"], "kind": "student_pdf", "preview_confirmed": True},
    )
    assert premature.status_code == 422

    # 7. Patch item lock + run checks + approve
    first_item = proj["current_revision"]["variants"][0]["items"][0]
    patch_res = client.patch(
        f"/api/v1/projects/{project_id}/revisions",
        json={
            "base_rev": proj["rev"],
            "variant_kind": "standard",
            "item_id": first_item["id"],
            "is_locked": True,
        },
    )
    assert patch_res.status_code == 200
    proj = client.get(f"/api/v1/projects/{project_id}").json()

    checks_res = client.post(
        f"/api/v1/projects/{project_id}/checks",
        json={"base_rev": proj["rev"]},
    )
    assert checks_res.status_code == 200
    proj = client.get(f"/api/v1/projects/{project_id}").json()

    approve_res = client.post(
        f"/api/v1/projects/{project_id}/approve",
        json={"base_rev": proj["rev"]},
    )
    assert approve_res.status_code == 200
    proj = approve_res.json()
    assert proj["status"] == "APPROVED"

    # 8. Export student_pdf, board, teacher_key and verify strict answer separation
    for kind in ("student_pdf", "board", "teacher_key"):
        exp_res = client.post(
            f"/api/v1/projects/{project_id}/exports",
            json={
                "base_rev": proj["rev"],
                "kind": kind,
                "variant_kind": "supported" if kind == "student_pdf" else None,
                "copy_count": 3 if kind == "student_pdf" else 1,
                "preview_confirmed": True,
            },
        )
        assert exp_res.status_code == 201
        artifact = exp_res.json()
        dl = client.get(f"/api/v1/projects/{project_id}/exports/{artifact['id']}/download")
        assert dl.status_code == 200
        assert dl.headers["content-type"] == "application/pdf"

        pdf = pymupdf.open(stream=dl.content, filetype="pdf")
        full_text = "\n".join(pg.get_text("text") for pg in pdf).replace("\xa0", " ")
        pdf.close()

        if kind in ("student_pdf", "board"):
            assert "GIZLI_OGRETMEN_CEVABI_3_BOLU_8" not in full_text
            assert "Kesir problemini" in full_text
        else:
            assert "GIZLI_OGRETMEN_CEVABI_3_BOLU_8" in full_text
            assert "Doğru işlem ve sonuç" in full_text


def test_media_upload_contrast_pdf_limits_and_oversized(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, run_jobs_in_thread=False)
    client = TestClient(app)
    proj = client.post(
        "/api/v1/projects",
        json={
            "base_rev": 0,
            "subject": "Fen Bilimleri",
            "grade_level": 6,
            "output_language": "tr",
            "estimated_minutes": 20,
            "question_count": 2,
        },
    ).json()
    project_id = proj["id"]

    # Image upload with document contrast preset
    img_bytes = _make_png_bytes()
    img_res = client.post(
        f"/api/v1/projects/{project_id}/sources",
        data={"base_rev": "0", "kind": "image", "contrast_preset": "document"},
        files={"file": ("sayfa.png", img_bytes, "image/png")},
    )
    assert img_res.status_code == 201
    assert img_res.json()["contrast_preset"] == "document"
    assert img_res.json()["mime_type"] == "image/jpeg"

    # Valid 2-page PDF extracts real text blocks
    valid_pdf = _make_pdf_bytes(["Birinci sayfa hucre konusu", "Ikinci sayfa kloroplast"])
    pdf_res = client.post(
        f"/api/v1/projects/{project_id}/sources",
        data={"base_rev": "1", "kind": "pdf"},
        files={"file": ("ders.pdf", valid_pdf, "application/pdf")},
    )
    assert pdf_res.status_code == 201
    assert pdf_res.json()["page_count"] == 2
    assert any("kloroplast" in b["text"].lower() for b in pdf_res.json()["blocks"])

    # 6-page PDF rejected (422)
    too_many_pages = _make_pdf_bytes([f"Sayfa {i}" for i in range(1, 7)])
    bad_pdf = client.post(
        f"/api/v1/projects/{project_id}/sources",
        data={"base_rev": "2", "kind": "pdf"},
        files={"file": ("uzun.pdf", too_many_pages, "application/pdf")},
    )
    assert bad_pdf.status_code == 422

    # >10 MB payload rejected (413)
    huge_bytes = b"0" * (10 * 1024 * 1024 + 10)
    big_res = client.post(
        f"/api/v1/projects/{project_id}/sources",
        data={"base_rev": "2", "kind": "pdf"},
        files={"file": ("buyuk.pdf", huge_bytes, "application/pdf")},
    )
    assert big_res.status_code == 413


def test_approve_blocked_when_open_blocking_finding_exists(tmp_path: Path) -> None:
    holder = {"id": ""}
    app = create_app(
        data_dir=tmp_path,
        generator_factory=lambda: _mock_ai_generator(holder, inject_forbidden=True),
        run_jobs_in_thread=False,
    )
    client = TestClient(app)
    proj = client.post(
        "/api/v1/projects",
        json={
            "base_rev": 0,
            "subject": "Matematik",
            "grade_level": 5,
            "output_language": "tr",
            "estimated_minutes": 20,
            "question_count": 1,
        },
    ).json()
    src = client.post(
        f"/api/v1/projects/{proj['id']}/sources",
        json={"base_rev": 0, "kind": "text", "text": "Fırında 3/8 ve 2/8 börek satıldı."},
    ).json()
    holder["id"] = src["blocks"][0]["id"]

    client.post(
        f"/api/v1/projects/{proj['id']}/generate",
        json={
            "base_rev": 1,
            "learning_goal": "Öğrenci kesirleri toplar ve çıkarır.",
            "support_preferences": proj["support_preferences"],
        },
    )
    latest = client.get(f"/api/v1/projects/{proj['id']}").json()
    blocking = [
        f
        for f in latest["current_revision"]["findings"]
        if f["status"] == "OPEN" and f["severity"] == "blocking"
    ]
    assert len(blocking) >= 1

    # Approve must fail while blocking finding is OPEN
    blocked = client.post(
        f"/api/v1/projects/{proj['id']}/approve",
        json={"base_rev": latest["rev"]},
    )
    assert blocked.status_code == 422

    # Review finding with rationale resolves it
    review_res = client.post(
        f"/api/v1/projects/{proj['id']}/findings/{blocking[0]['id']}/review",
        json={
            "base_rev": latest["rev"],
            "status": "RESOLVED",
            "rationale": "Öğretmen tarafından metin gözden geçirildi.",
        },
    )
    assert review_res.status_code == 200
    assert review_res.json()["status"] == "RESOLVED"


def test_provider_failure_keeps_source_and_hides_raw_error(tmp_path: Path) -> None:
    def unavailable():
        raise CloudError("private provider text")

    with TestClient(create_app(data_dir=tmp_path, generator_factory=unavailable,
                               run_jobs_in_thread=False)) as client:
        project = client.post("/api/v1/projects", json={
            "subject": "Matematik", "grade_level": 5, "question_count": 1, "estimated_minutes": 20,
        }).json()
        url = f"/api/v1/projects/{project['id']}"
        source = client.post(url + "/sources", json={
            "base_rev": 0, "kind": "text", "text": "Fırında 3/8 ve 2/8 börek satıldı.",
        }).json()
        job = client.post(url + "/generate", json={
            "base_rev": 1, "learning_goal": "Öğrenci kesirleri toplar.",
            "support_preferences": project["support_preferences"],
        }).json()
        result = client.get("/api/v1/jobs/" + job["job_id"]).json()
        assert result["status"] == "FAILED"
        assert result["error_message"] and "private" not in result["error_message"]
        latest = client.get(url).json()
        assert latest["status"] == "SOURCES_READY"
        assert latest["sources"][0]["id"] == source["id"]
        assert latest["current_revision"] is None


def test_draft_sync_preserves_blocks_and_is_idempotent(tmp_path: Path) -> None:
    client = TestClient(create_app(data_dir=tmp_path, run_jobs_in_thread=False))
    project = client.post("/api/v1/projects", json={
        "subject": "Matematik", "grade_level": 5, "question_count": 1, "estimated_minutes": 20,
    }).json()
    draft = dict(project, id="local-test-draft", sources=[{
        "id": "local-src-1", "project_id": "local-test-draft", "kind": "text", "created_at": project["created_at"],
        "blocks": [{"id": "local-block-1", "source_id": "local-src-1", "order": 1,
                    "text": "Bir bütünün yarısı.", "included": True, "teacher_confirmed": True}],
    }])
    payload = {"base_rev": 0, "project_snapshot": draft}
    first = client.post("/api/v1/projects/sync-draft", json=payload)
    assert first.status_code == 200
    synced = first.json()
    assert synced["id"] != draft["id"]
    assert synced["sources"][0]["blocks"][0]["teacher_confirmed"] is True
    assert client.post("/api/v1/projects/sync-draft", json=payload).json()["id"] == synced["id"]
    synced["sources"][0]["blocks"][0]["text"] = "Bir bütünün dörtte biri."
    updated = client.post("/api/v1/projects/sync-draft", json={"base_rev": synced["rev"], "project_snapshot": synced})
    assert updated.status_code == 200
    assert updated.json()["sources"][0]["blocks"][0]["text"] == "Bir bütünün dörtte biri."
    assert client.post("/api/v1/projects/sync-draft", json={"base_rev": synced["rev"], "project_snapshot": synced}).status_code == 409


def test_sync_replay_and_conflicting_payload(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, run_jobs_in_thread=False))
    project = client.post("/api/v1/projects", json={
        "subject": "Matematik", "grade_level": 5, "question_count": 1, "estimated_minutes": 20,
    }).json()
    url = "/api/v1/projects/sync-draft"
    for identifier in ("local-42", project["id"]):
        draft = dict(project, id=identifier, learning_goal="Bir bütünün yarısını hesaplar.")
        data = dict(project_snapshot=draft, base_rev=0, operation_id="op-" + identifier)
        result = client.post(url, json=data)
        assert result.status_code == 200
        assert client.post(url, json=data).json() == result.json()
        draft["learning_goal"] = "Bir bütünün çeyreğini hesaplar."
        assert client.post(url, json=data).status_code == 409
        data["operation_id"] += "-new"
        assert client.post(url, json=data).status_code == 409
    assert len(client.get("/api/v1/projects").json()) == 2

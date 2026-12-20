"""Cloud transport failures remain actionable at synchronous and queued boundaries."""

from contextlib import nullcontext
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import generation, teacher_content, tutor
from backend.ai import CloudConnectionError, CloudError
from backend.ai.model_manager import ModelUnavailable
from backend.main import create_app
from tests.test_jobs import client, prepare, result, submit
from tests.test_unified_flow import J, KEY, _wait_job


PRIVATE = "private provider response body"
CONTEXT = {
    "beceri": "Yüzde hesabı",
    "kaynak": ["Yüzde, bir bütünün yüz eş parçaya ayrılmasıyla hesaplanır."],
}


def _provider_error(status, *, retry_after=None):
    error = CloudError(PRIVATE, retryable=status >= 500 or status == 429)
    error.status_code = status
    error.retry_after = retry_after
    return error


@pytest.mark.parametrize(("status", "guidance"), [
    (401, "API anahtar"),
    (403, "erişim"),
    (413, "Daha kısa"),
    (429, "12 saniye"),
    (503, "geçici olarak"),
])
def test_assist_gives_safe_guidance_for_provider_http_errors(monkeypatch, status, guidance):
    transport = Mock()
    transport.generate_structured.side_effect = _provider_error(status, retry_after=12)
    monkeypatch.setattr(tutor, "_model", lambda *args, **kwargs: "test")

    with pytest.raises(HTTPException) as caught:
        tutor.assist("class_summary", context=CONTEXT, client=transport)

    assert caught.value.status_code == 503
    assert guidance in caught.value.detail
    assert PRIVATE not in caught.value.detail
    assert (caught.value.headers or {}).get("Retry-After") == ("12" if status == 429 else None)
    assert transport.generate_structured.call_count == 1


def test_assist_reports_missing_provider_configuration(monkeypatch):
    def unconfigured(*args, **kwargs):
        raise ModelUnavailable(PRIVATE)

    monkeypatch.setattr(tutor, "_model", unconfigured)

    with pytest.raises(HTTPException) as caught:
        tutor.assist("class_summary", context=CONTEXT, client=Mock())

    assert caught.value.status_code == 503
    assert "API anahtar" in caught.value.detail
    assert PRIVATE not in caught.value.detail


def test_teacher_content_reports_transport_timeout(monkeypatch):
    error = CloudConnectionError(PRIVATE)
    error.timed_out = True
    transport = Mock()
    transport.generate_structured.side_effect = error
    monkeypatch.setattr(tutor, "CloudClient", lambda **kwargs: nullcontext(transport))
    monkeypatch.setattr(tutor, "_model", lambda *args, **kwargs: "test")

    with pytest.raises(HTTPException) as caught:
        teacher_content.question(CONTEXT, focus="Oran", level="orta", avoid=[])

    assert caught.value.status_code == 503
    assert "yanıt süresi doldu" in caught.value.detail
    assert PRIVATE not in caught.value.detail
    assert transport.generate_structured.call_count == 1


def test_workshop_draft_delivers_retry_after_header(tmp_path, monkeypatch):
    transport = Mock()
    transport.generate_structured.side_effect = _provider_error(429, retry_after=20)
    monkeypatch.setattr(tutor, "CloudClient", lambda **kwargs: nullcontext(transport))

    with TestClient(create_app(tmp_path / "draft.db"), base_url="http://localhost") as api:
        response = api.post("/api/v1/learn/draft", json={
            "goal": "Yüzde hesabı", "source_mode": "topic", "topic": "Yüzdeler",
        })

    assert response.status_code == 503
    assert response.headers.get("Retry-After") == "20"
    assert "20 saniye" in response.json()["detail"]
    assert PRIVATE not in response.text


def test_project_job_persists_quota_failure_without_retrying_generation(tmp_path, monkeypatch):
    transport = Mock()
    transport.generate.side_effect = _provider_error(429, retry_after=25)
    monkeypatch.setattr(generation, "CloudClient", lambda **kwargs: nullcontext(transport))

    with client(tmp_path, generation.generate) as api:
        path = prepare(api)
        saved = result(api, submit(api, path))

        assert saved["status"] == "FAILED"
        assert "25 saniye" in saved["error_message"]
        assert PRIVATE not in saved["error_message"]
        assert saved["attempts"] == 1
        assert transport.generate.call_count == 1
        assert api.get(path).json()["rev"] == 2


def test_workshop_topic_job_persists_safe_auth_failure(tmp_path, monkeypatch):
    transport = Mock()
    transport.generate_structured.side_effect = _provider_error(401)
    monkeypatch.setattr(tutor, "CloudClient", lambda **kwargs: nullcontext(transport))

    with TestClient(create_app(tmp_path / "workshop.db"), base_url="http://localhost") as api:
        response = api.post(
            J, headers={**KEY, "Idempotency-Key": "topic-auth"},
            json={"goal": "Yüzde hesabı", "source_mode": "topic", "topic": "Yüzdeler"},
        )
        assert response.status_code == 202
        saved = _wait_job(api, response.headers["Location"], "FAILED")

    assert "API anahtar" in saved["error"]
    assert PRIVATE not in saved["error"]
    assert "lesson" not in saved
    assert transport.generate_structured.call_count == 1

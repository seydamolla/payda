"""Cloud transport integration tests using only synthetic HTTP responses."""
import json

import httpx
import pytest
from pydantic import BaseModel

from backend.ai import cloud_client
from backend.ai.cloud_client import CloudClient, CloudError, CloudResponseError
from backend.ai.model_manager import ModelUnavailable, select_model


def _client(handler, **kwargs):
    options = {
        "groq_api_key": "groq-test-secret",
        "groq_model": "gpt-test",
        "gemini_api_key": "gemini-test-secret",
        "gemini_model": "gemini-test",
        "openrouter_api_key": "",
    }
    options.update(kwargs)
    return CloudClient(http_client=httpx.Client(transport=httpx.MockTransport(handler)), **options)


def _groq(content='{"answer": 4}', reason="stop", model="gpt-test"):
    return httpx.Response(200, json={
        "model": model, "choices": [{"finish_reason": reason, "message": {"content": content}}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25},
    })


def _gemini():
    return httpx.Response(200, json={
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"answer": 4}'}]}}],
        "usageMetadata": {"promptTokenCount": 21, "candidatesTokenCount": 6},
    })


class Answer(BaseModel):
    answer: int


def test_groq_analysis_structured_output():
    def handler(request):
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer groq-test-secret"
        assert "x-goog-api-key" not in request.headers
        body = json.loads(request.content)
        assert body["model"] == "gpt-test"
        assert body["response_format"]["type"] == "json_object"
        assert "answer" in json.dumps(body["messages"])
        assert body["messages"][-1]["content"] == "2+2?"
        return _groq()

    answer, result = _client(handler).generate_structured(
        model="gpt-test", prompt="2+2?", response_model=Answer,
    )
    assert answer.answer == 4
    assert result.model == "gpt-test"
    assert result.prompt_tokens == 20 and result.eval_tokens == 5


def test_generation_prefers_gemini():
    def handler(request):
        assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent"
        assert request.headers["x-goog-api-key"] == "gemini-test-secret"
        assert "authorization" not in request.headers
        assert json.loads(request.content)["generationConfig"]["responseMimeType"] == "application/json"
        return _gemini()

    answer, result = _client(handler).generate_structured(
        model="gpt-test", prompt="2+2?", response_model=Answer, purpose="generation",
    )
    assert answer.answer == 4
    assert result.model == "gemini-test"
    assert result.eval_tokens == 6


@pytest.mark.parametrize("status", [408, 429, 503])
def test_gemini_transient_generation_fallback_to_groq(status):
    requests = []

    def handler(request):
        requests.append(request.url.host)
        if request.url.host == "generativelanguage.googleapis.com":
            return httpx.Response(status)
        return _groq()

    answer, result = _client(handler).generate_structured(
        model="gpt-test", prompt="2+2?", response_model=Answer, purpose="generation",
    )
    assert answer.answer == 4 and result.model == "gpt-test"
    assert requests == ["generativelanguage.googleapis.com", "api.groq.com"]


@pytest.mark.parametrize("status", [408, 429, 503])
def test_groq_analysis_never_falls_back_to_gemini(status):
    def handler(request):
        assert request.url.host == "api.groq.com"
        return httpx.Response(status)

    with pytest.raises(CloudError) as caught:
        _client(handler).reason_json("analysis")
    assert caught.value.retryable


def test_connection_timeout_is_sanitized():
    def handler(request):
        assert request.url.host == "api.groq.com"
        raise httpx.ReadTimeout("private source groq-test-secret", request=request)

    with pytest.raises(CloudError) as caught:
        _client(handler).generate(model="gpt-test", prompt="2+2?")
    assert caught.value.retryable
    assert caught.value.timed_out
    assert caught.value.status_code is None
    assert "private source" not in str(caught.value)
    assert "groq-test-secret" not in str(caught.value)


def test_generation_timeout_reserves_fallback_time():
    providers = []

    def handler(request):
        assert request.extensions["timeout"]["read"] == 20.0
        providers.append(request.url.host)
        if request.url.host == "generativelanguage.googleapis.com":
            raise httpx.ReadTimeout("timeout", request=request)
        return _groq()

    assert _client(handler).generate(
        model="gpt-test", prompt="2+2?", purpose="generation",
    ).model == "gpt-test"
    assert providers == ["generativelanguage.googleapis.com", "api.groq.com"]


def test_gemini_thinking_reserves_room_for_short_answer():
    from backend.ai.schemas import RuntimeOptions

    def handler(request):
        config = json.loads(request.content)["generationConfig"]
        assert config["thinkingConfig"]["thinkingLevel"] == "LOW"
        assert config["maxOutputTokens"] >= 200 + 2048
        return _gemini()

    result = _client(handler, gemini_model="gemini-3.8-flash").generate(
        model="gemini-3.8-flash", prompt="2+2?",
        purpose="generation", options=RuntimeOptions(num_predict=200),
    )
    assert result.model == "gemini-3.8-flash"


@pytest.mark.parametrize("status", [302, 400, 401, 403, 404, 413])
def test_permanent_errors_do_not_fail_over_or_leak_details(status):
    def handler(request):
        assert request.url.host == "api.groq.com"
        return httpx.Response(status, headers={"location": "https://example.com"},
                              json={"error": "private source groq-test-secret"})

    with pytest.raises(CloudError) as caught:
        _client(handler, openrouter_api_key="router-test-secret").reason_json("private source")
    assert caught.value.status_code == status
    assert not caught.value.retryable
    assert not isinstance(caught.value, CloudResponseError)
    assert "private source" not in str(caught.value)
    assert "groq-test-secret" not in str(caught.value)


@pytest.mark.parametrize("response", [
    lambda: _groq("not json"),
    lambda: _groq('{"answer": "private source"}'),
    lambda: _groq(reason="length"),
    lambda: httpx.Response(200, json={"choices": []}),
])
def test_invalid_structured_response_rejected_without_payload_leak(response):
    def handler(request):
        assert request.url.host == "api.groq.com"
        return response()

    with pytest.raises(CloudError) as caught:
        _client(handler).generate_structured(
            model="gpt-test", prompt="2+2?", response_model=Answer,
        )
    assert "private source" not in str(caught.value)
    assert caught.value.__context__ is None


def test_model_selection_by_purpose():
    client = _client(lambda _: pytest.fail("unexpected external request"))
    assert select_model(client) == "gpt-test"
    assert select_model(client, purpose="generation") == "gemini-test"
    gemini_only = _client(lambda _: pytest.fail("unexpected external request"), groq_api_key="")
    assert select_model(gemini_only, purpose="generation") == "gemini-test"
    with pytest.raises(ModelUnavailable):
        select_model(gemini_only)


def test_groq_throttle_uses_free_router():
    requests = []

    def handler(request):
        requests.append(request.url.host)
        if request.url.host == "api.groq.com":
            return httpx.Response(429)
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer router-test-secret"
        body = json.loads(request.content)
        assert body["model"] == "openrouter/free"
        assert body["provider"]["data_collection"] == "deny"
        assert body["messages"][-1]["content"] == "2+2?"
        return _groq(model="test/free:free")

    answer, result = _client(handler, openrouter_api_key="router-test-secret").generate_structured(
        model="gpt-test", prompt="2+2?", response_model=Answer,
    )
    assert answer.answer == 4
    assert result.model == "test/free:free"
    assert requests == ["api.groq.com", "openrouter.ai"]


def test_groq_retry_after_is_shared_by_key_and_expires(monkeypatch):
    requests = []
    now = 100.0
    monkeypatch.setattr(cloud_client, "monotonic", lambda: now, raising=False)

    def handler(request):
        requests.append(request.headers["authorization"])
        if len(requests) == 1:
            return httpx.Response(429, headers={"Retry-After": "10"})
        return _groq()

    primary = dict(groq_api_key="cooldown-key", gemini_api_key="")
    with pytest.raises(CloudError) as original:
        _client(handler, **primary).reason_json("x")
    assert original.value.status_code == 429
    assert original.value.retry_after == 10

    now += 4
    with pytest.raises(CloudError) as cooling_down:
        _client(handler, **primary).reason_json("x")
    assert cooling_down.value.status_code == 429
    assert cooling_down.value.retry_after == 6
    assert cooling_down.value.retryable

    assert _client(handler, groq_api_key="different-cooldown-key").reason_json("x") == {"answer": 4}
    now += 6
    assert _client(handler, **primary).reason_json("x") == {"answer": 4}
    assert requests == ["Bearer cooldown-key", "Bearer different-cooldown-key", "Bearer cooldown-key"]


@pytest.mark.parametrize("retry_after,expected", [("36000", 60), ("junk", None)])
def test_groq_retry_after_is_sanitized_and_bounded(retry_after, expected):
    def handler(request):
        return httpx.Response(429, headers={"Retry-After": retry_after})

    with pytest.raises(CloudError) as caught:
        _client(handler, groq_api_key=f"retry-after-test-{retry_after}").reason_json("x")
    assert caught.value.retry_after == expected


@pytest.mark.parametrize("response", [
    lambda: httpx.Response(200, content=b"not-json"),
    lambda: httpx.Response(200, json=[]),
    lambda: httpx.Response(200, json={"choices": []}),
    lambda: _groq(content=" "),
    lambda: _groq(reason="length"),
])
def test_incomplete_groq_http_response_gets_one_fallback(response):
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        if request.url.host == "api.groq.com":
            return response()
        return _groq(model="mock/free:free")

    result = _client(handler, gemini_api_key="", openrouter_api_key="router-test-secret").generate(
        model="gpt-test", prompt="x", purpose="generation",
    )
    assert result.model == "mock/free:free"
    assert hosts == ["api.groq.com", "openrouter.ai"]


def test_failed_fallback_reports_router_failure_without_model_repair():
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        if request.url.host == "api.groq.com":
            return httpx.Response(503)
        return _groq(content=" ")

    with pytest.raises(CloudError) as caught:
        _client(handler, openrouter_api_key="router-test-secret").reason_json("x")
    assert "OpenRouter" in str(caught.value)
    assert not isinstance(caught.value, CloudResponseError)
    assert hosts == ["api.groq.com", "openrouter.ai"]


def test_groq_filtered_response_does_not_fall_back():
    def handler(request):
        assert request.url.host == "api.groq.com"
        return _groq(reason="content_filter")

    with pytest.raises(CloudError) as caught:
        _client(handler, openrouter_api_key="router-test-secret").reason_json("x")
    assert not caught.value.retryable
    assert not isinstance(caught.value, CloudResponseError)


def test_malformed_local_groq_key_does_not_fall_back():
    def handler(request):
        pytest.fail(f"Unexpected request to {request.url.host}")

    with pytest.raises(CloudError) as caught:
        _client(handler, groq_api_key="invalid test key", openrouter_api_key="router-test-secret").reason_json("x")
    assert not caught.value.retryable
    assert caught.value.status_code == 401


def test_missing_credentials_fail_before_http_request():
    client = _client(lambda _: pytest.fail("unexpected external request"),
                     groq_api_key="", gemini_api_key="")
    assert not client.is_available()
    with pytest.raises(CloudError):
        client.generate(model="gpt-test", prompt="x")


def test_invalid_gemini_model_cannot_change_endpoint():
    with pytest.raises(CloudError):
        _client(lambda _: pytest.fail("unexpected external request"), gemini_model="../../other")

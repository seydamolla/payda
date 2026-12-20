import json

import httpx
import pytest

from backend.ai.free_router import free_completion


def test_free_route_keeps_schema_and_drops_provider_specific_options():
    original = {"model": "paid", "messages": [{"role": "user", "content": "test"}],
                "max_completion_tokens": 310, "reasoning_effort": "high",
                "response_format": {"type": "json_object"}}

    def handle(request):
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer fake"
        assert json.loads(request.content) == {
            "model": "openrouter/free", "provider": {"data_collection": "deny"},
            "messages": original["messages"], "response_format": original["response_format"],
            "max_tokens": 310,
        }
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        assert free_completion(http, "fake", original, 5)["choices"]
    assert original["model"] == "paid"


@pytest.mark.parametrize("status,body", [(429, "secret"), (200, "secret"), (200, "[]"), (200, '{"error":"secret"}')])
def test_free_route_sanitizes_errors(status, body):
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status, text=body))) as http:
        with pytest.raises(httpx.HTTPError) as exc:
            free_completion(http, "secret", {"messages": []}, 5)
        assert "secret" not in str(exc.value)

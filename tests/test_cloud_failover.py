"""Test the complete production provider chain without network access."""
import json

import httpx

from backend.ai import CloudClient, CloudError
from backend.ai.review import review_questions
from tests.test_jobs import client, prepare, result, submit


def test_generation_and_review_survive_primary_outage():
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        if request.url.host != "openrouter.ai":
            return httpx.Response(429)
        assert json.loads(request.content)["model"] == "openrouter/free"
        reply = ({"prompt": "2+2?", "answer": "4"} if len(hosts) == 3 else
                 {"reviews": [{"index": 1, "correct": True, "appropriate": True}]})
        return httpx.Response(200, json={"model": "mock/free:free", "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(reply)}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        cloud = CloudClient(http_client=http, groq_api_key="groq", gemini_api_key="gemini",
                            openrouter_api_key="router")
        answer = cloud.generate(model=cloud.gemini_model, prompt="Toplama", purpose="generation",
                                json_schema="json")
        review_questions(cloud, [json.loads(answer.content)])
    assert hosts == ["generativelanguage.googleapis.com", "api.groq.com", "openrouter.ai",
                     "api.groq.com", "openrouter.ai"]


def test_groq_cooldown_routes_generation_and_review_once_each():
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        if len(hosts) == 1:
            return httpx.Response(429, headers={"Retry-After": "30"})
        assert request.url.host == "openrouter.ai"
        assert json.loads(request.content)["model"] == "openrouter/free"
        reply = ({"prompt": "2+2?", "answer": "4"} if len(hosts) == 2 else
                 {"reviews": [{"index": 1, "correct": True, "appropriate": True}]})
        return httpx.Response(200, json={"model": "mock/free:free", "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(reply)}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        cloud = CloudClient(http_client=http, groq_api_key="groq-generation-cooldown", gemini_api_key="",
                            openrouter_api_key="router")
        answer = cloud.generate(model=cloud.groq_model, prompt="Toplama", purpose="generation",
                                json_schema="json")
        review_questions(cloud, [json.loads(answer.content)])
    assert hosts == ["api.groq.com", "openrouter.ai", "openrouter.ai"]


def test_provider_error_does_not_publish_or_leak(tmp_path):
    async def unavailable(task, feedback):
        raise CloudError("private provider message")

    with client(tmp_path, unavailable) as api:
        project = prepare(api)
        job = result(api, submit(api, project))
        assert job["status"] == "FAILED"
        assert "Bulut" in job["error_message"]
        assert "private" not in job["error_message"]
        assert not api.get(project).json().get("current_revision")

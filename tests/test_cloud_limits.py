import asyncio
from threading import Event

import httpx
import pytest

from backend import generation
from backend.ai import CloudClient
from backend.api.exporter import _render_lines_to_pdf
from backend.documents.document_parser import processing_slot
from backend.documents.file_validator import DocumentError


def test_export_uses_same_slot_as_import(tmp_path):
    with processing_slot(), pytest.raises(DocumentError) as caught:
        _render_lines_to_pdf(tmp_path / "busy.pdf", "Title", "Subtitle", [])
    assert caught.value.status == 429
    assert not (tmp_path / "busy.pdf").exists()


def test_cancelled_web_job_stops_before_provider_fallback(monkeypatch):
    started, release = Event(), Event()
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        started.set()
        release.wait(5)
        return httpx.Response(429)

    async def cancel():
        task = asyncio.create_task(generation.generate({
            "blocks": [{"block": 1, "text": "Su sıfır derecede donar."}], "question_count": 1,
            "output_language": "tr", "grade_level": 5, "subject": "Fen",
            "pedagogical_plan": {"learning_goal": "Donma", "protected_facts": []},
        }, ""))
        try:
            assert await asyncio.to_thread(started.wait, 3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            release.set()

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        monkeypatch.setattr(generation, "CloudClient", lambda **kw: CloudClient(
            http_client=http, gemini_api_key="test", groq_api_key="test", openrouter_api_key="test", **kw))
        asyncio.run(cancel())
    assert hosts == ["generativelanguage.googleapis.com"]

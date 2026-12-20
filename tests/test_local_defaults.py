from unittest.mock import Mock

from backend.ai import OllamaClient, OllamaRuntimeOptions
from backend.ai.model_manager import select_local_model
from backend.ai.source_tools import select_embedding_model


def test_local_model_pair_and_overrides(monkeypatch):
    monkeypatch.delenv("PAYDA_MODEL", raising=False)
    monkeypatch.delenv("PAYDA_EMBED_MODEL", raising=False)
    previous = ["qwen3-embedding:0.6b", "qwen3:4b-instruct"]
    installed = previous + ["bge-m3:latest", "qwen3:8b"]
    assert select_local_model(installed) == "qwen3:8b"
    assert select_embedding_model(installed) == "bge-m3:latest"
    assert select_local_model(previous) == previous[1]
    assert select_embedding_model(previous) == previous[0]
    assert select_embedding_model(["bge-m3"]) == "bge-m3"
    monkeypatch.setenv("PAYDA_MODEL", previous[1])
    monkeypatch.setenv("PAYDA_EMBED_MODEL", previous[0])
    assert select_local_model(installed) == previous[1]
    assert select_embedding_model(installed) == previous[0]
    for value in ("", "missing", "my-embed:cloud"):
        monkeypatch.setenv("PAYDA_EMBED_MODEL", value)
        assert select_embedding_model(installed + ["my-embed:cloud"]) is None


def test_context_grows_only_when_needed(monkeypatch):
    with OllamaClient() as client:
        request = Mock(return_value={"response": "ok"})
        monkeypatch.setattr(client, "_request", request)
        for length, expected in [(100, 4096), (8000, 8192)]:
            client.generate(model="qwen3:8b", prompt="x" * length,
                            options=OllamaRuntimeOptions(num_predict=600))
            payload = request.call_args.kwargs["json_body"]
            assert payload["options"]["num_ctx"] == expected
            assert payload["think"] is False

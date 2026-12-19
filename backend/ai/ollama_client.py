"""Offline-first local Ollama HTTP client for PAYDA V4.

Enforces loopback-only connections by default so student or teacher materials
never leave the local machine. Supports structured JSON output backed by
Pydantic schemas and collects speed/token telemetry per call.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Callable, TypeVar
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError

from .schemas import OllamaRuntimeOptions

logger = logging.getLogger("payda.ai.ollama")

ModelT = TypeVar("ModelT", bound=BaseModel)

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
_LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def is_qwen3(model: str) -> bool:
    """Match family tags and local namespace aliases without matching qwen30."""
    name = model.rsplit("/", 1)[-1].casefold()
    return bool(re.match(r"^qwen3(?:$|[:._-])", name))


def response_truncated(data: dict, context: int) -> bool:
    tokens = int(data.get("prompt_eval_count") or 0) + int(data.get("eval_count") or 0)
    return (data.get("done_reason") == "length" or data.get("truncated") is True
            or tokens > context or (tokens == context and data.get("done_reason") != "stop"))


class OllamaError(RuntimeError):
    """Base error for local Ollama communication or response issues."""


class OllamaOfflineSecurityError(OllamaError):
    """Raised when a non-local URL is configured without allow_remote=True."""


class OllamaConnectionError(OllamaError):
    """Raised when the local Ollama daemon cannot be reached."""


class OllamaResponseError(OllamaError):
    """Raised when Ollama returns a non-2xx response or malformed payload."""


@dataclass(frozen=True)
class OllamaGenerateResult:
    """Raw generation response accompanied by Ollama performance telemetry."""

    model: str
    content: str
    duration_ms: float
    prompt_tokens: int
    eval_tokens: int
    eval_duration_ns: int
    load_duration_ns: int
    total_duration_ns: int

    @property
    def tokens_per_second(self) -> float:
        if self.eval_duration_ns <= 0 or self.eval_tokens <= 0:
            if self.duration_ms <= 0 or self.eval_tokens <= 0:
                return 0.0
            return round(self.eval_tokens / (self.duration_ms / 1000.0), 2)
        return round(self.eval_tokens / (self.eval_duration_ns / 1_000_000_000.0), 2)


def _ensure_local_url(base_url: str, allow_remote: bool) -> str:
    parsed = urlparse(base_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise OllamaError(f"Invalid Ollama base URL: {base_url!r}")

    if allow_remote:
        return base_url.rstrip("/")

    hostname = parsed.hostname.lower()
    if hostname in _LOCAL_HOSTNAMES:
        return base_url.rstrip("/")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        ip = None

    if ip is not None and ip.is_loopback:
        return base_url.rstrip("/")

    raise OllamaOfflineSecurityError(
        f"Blocked non-local Ollama endpoint {hostname!r}. "
        "PAYDA runs offline-first against loopback (127.0.0.1/localhost) by default."
    )


def extract_json_payload(raw_text: str) -> str:
    """Extract JSON object/array from raw model text, handling code fences."""
    stripped = raw_text.strip()
    if not stripped:
        raise OllamaResponseError("Ollama returned an empty response.")

    fence_match = _FENCED_JSON_RE.search(stripped)
    if fence_match:
        stripped = fence_match.group(1).strip()

    if stripped.startswith(("{", "[")):
        return stripped

    first_brace = stripped.find("{")
    last_brace = stripped.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        return stripped[first_brace : last_brace + 1]

    first_bracket = stripped.find("[")
    last_bracket = stripped.rfind("]")
    if first_bracket != -1 and last_bracket > first_bracket:
        return stripped[first_bracket : last_bracket + 1]

    return stripped


class OllamaClient:
    """Synchronous local HTTP client for Ollama's REST API."""

    def __init__(
        self,
        base_url: str = DEFAULT_OLLAMA_URL,
        timeout_seconds: float = 120.0,
        allow_remote: bool = False,
        offline_mode: bool = True,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = _ensure_local_url(base_url, allow_remote=allow_remote)
        self.timeout_seconds = timeout_seconds
        self.offline_mode = offline_mode
        self._owns_client = http_client is None
        # Disable environment proxies so local traffic never routes externally.
        self._client = http_client or httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            trust_env=False,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OllamaClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            response = self._client.request(
                method,
                url,
                json=json_body,
                timeout=timeout or self.timeout_seconds,
            )
        except httpx.RequestError as exc:
            raise OllamaConnectionError(
                f"Could not connect to local Ollama at {self.base_url}: {type(exc).__name__}"
            ) from exc

        if response.status_code >= 400:
            detail = response.text[:300].strip()
            raise OllamaResponseError(
                f"Ollama {method} {path} returned HTTP {response.status_code}: {detail}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise OllamaResponseError(f"Ollama returned non-JSON body on {path}") from exc

        if not isinstance(data, dict):
            raise OllamaResponseError(f"Unexpected Ollama JSON payload type on {path}")
        return data

    def is_available(self) -> bool:
        """Return True if the local Ollama daemon responds to /api/tags."""
        try:
            self._request("GET", "/api/tags", timeout=5.0)
            return True
        except OllamaError:
            return False

    def get_version(self) -> str | None:
        try:
            data = self._request("GET", "/api/version", timeout=5.0)
            ver = data.get("version")
            return str(ver) if ver is not None else None
        except OllamaError:
            return None

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """Batch local passages without sending source text to an external service."""
        from math import isfinite

        data = self._request(
            "POST", "/api/embed",
            json_body={"model": model, "input": texts, "truncate": False, "keep_alive": "2m"},
            timeout=60,
        )
        rows = data.get("embeddings")
        if not isinstance(rows, list) or len(rows) != len(texts) or not rows:
            raise OllamaResponseError("Eksik kaynak vektörü.")
        for row in rows:
            if (not isinstance(row, list) or not row or len(row) != len(rows[0])
                    or not all(isinstance(x, (int, float)) and isfinite(x) for x in row)):
                raise OllamaResponseError("Geçersiz kaynak vektörü.")
        return rows

    def list_models(self) -> list[dict[str, Any]]:
        """List locally installed models without contacting the internet."""
        data = self._request("GET", "/api/tags", timeout=10.0)
        models = data.get("models", [])
        return models if isinstance(models, list) else []

    def list_model_names(self) -> list[str]:
        return [
            str(item["name"])
            for item in self.list_models()
            if isinstance(item, dict) and item.get("name")
        ]

    def list_running_models(self) -> list[dict[str, Any]]:
        """Return models currently loaded in memory via /api/ps."""
        data = self._request("GET", "/api/ps", timeout=10.0)
        models = data.get("models", [])
        return models if isinstance(models, list) else []

    def pull_model(self, model_name: str) -> dict[str, Any]:
        """Explicitly download a model. Blocked when offline_mode=True."""
        if self.offline_mode:
            raise OllamaOfflineSecurityError(
                "Model downloading is disabled in offline_mode=True. "
                "Set offline_mode=False explicitly when internet access is allowed."
            )
        return self._request(
            "POST",
            "/api/pull",
            json_body={"name": model_name, "stream": False},
            timeout=600.0,
        )

    def unload_model(self, model_name: str) -> None:
        """Release model weights from VRAM/RAM immediately using keep_alive=0."""
        self._request(
            "POST",
            "/api/generate",
            json_body={"model": model_name, "prompt": "", "keep_alive": 0, "stream": False},
            timeout=15.0,
        )

    def generate(
        self,
        *,
        model: str,
        prompt: str,
        system: str | None = None,
        options: OllamaRuntimeOptions | None = None,
        json_schema: dict[str, Any] | LiteralJSON | None = None,
    ) -> OllamaGenerateResult:
        """Call /api/generate without logging raw prompt/source text."""
        opts = options or OllamaRuntimeOptions()
        # Reserve response space as well as input. This is a conservative preflight,
        # not a tokenizer. Never shrink an explicitly requested context.
        budget = (len(prompt) + len(system or "")) // 2 + 256 + opts.num_predict
        if budget > max(8192, opts.num_ctx):
            raise OllamaResponseError("İstek bağlam sınırını aşıyor. Kaynağı kısaltın.")
        if budget > opts.num_ctx:
            opts = opts.model_copy(update={"num_ctx": 4096 if budget <= 4096 else 8192})
        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": opts.keep_alive,
            "options": opts.to_ollama_options(),
        }
        if is_qwen3(model):
            payload["think"] = False
        if system:
            payload["system"] = system
        if json_schema is not None:
            payload["format"] = json_schema

        logger.info(
            "Ollama generate started model=%s num_ctx=%s structured=%s prompt_chars=%d",
            model,
            opts.num_ctx,
            json_schema is not None,
            len(prompt),
        )
        started = time.perf_counter()
        data = self._request("POST", "/api/generate", json_body=payload)
        elapsed_ms = (time.perf_counter() - started) * 1000.0

        content = str(data.get("response", ""))
        result = OllamaGenerateResult(
            model=str(data.get("model", model)),
            content=content,
            duration_ms=round(elapsed_ms, 2),
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            eval_tokens=int(data.get("eval_count") or 0),
            eval_duration_ns=int(data.get("eval_duration") or 0),
            load_duration_ns=int(data.get("load_duration") or 0),
            total_duration_ns=int(data.get("total_duration") or 0),
        )
        logger.info(
            "Ollama generate finished model=%s prompt_eval_count=%d num_ctx=%d ms=%.1f eval_tokens=%d tps=%.2f",
            result.model,
            result.prompt_tokens,
            opts.num_ctx,
            result.duration_ms,
            result.eval_tokens,
            result.tokens_per_second,
        )
        if response_truncated(data, opts.num_ctx):
            raise OllamaResponseError("Model bağlam veya yanıt sınırına ulaştı.")
        return result

    def generate_structured(
        self,
        *,
        model: str,
        prompt: str,
        response_model: type[ModelT],
        system: str | None = None,
        options: OllamaRuntimeOptions | None = None,
        use_json_schema_format: bool = True,
        repair_invalid: Callable[[dict], ModelT] | None = None,
    ) -> tuple[ModelT, OllamaGenerateResult]:
        """Generate and validate a Pydantic model directly from Ollama JSON output."""
        fmt: dict[str, Any] | LiteralJSON = (
            response_model.model_json_schema() if use_json_schema_format else "json"
        )
        raw_result = self.generate(
            model=model,
            prompt=prompt,
            system=system,
            options=options,
            json_schema=fmt,
        )
        extracted = extract_json_payload(raw_result.content)
        try:
            parsed_dict = json.loads(extracted)
        except json.JSONDecodeError:
            parsed_dict = None
        if parsed_dict is None:
            raise OllamaResponseError("Invalid JSON from local model")

        try:
            return response_model.model_validate(parsed_dict), raw_result
        except ValidationError:
            # Leave the handler before raising or repairing. Pydantic errors retain
            # original inputs and may include arbitrary model text in locations.
            pass
        if repair_invalid is not None and isinstance(parsed_dict, dict):
            return repair_invalid(parsed_dict), raw_result
        raise OllamaResponseError(f"Schema validation failed for {response_model.__name__}")


LiteralJSON = str

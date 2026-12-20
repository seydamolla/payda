"""Fixed-endpoint cloud LLM transport for Groq and Gemini."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from math import ceil, isfinite
from threading import Event, Lock
from time import monotonic
from typing import Any, Callable, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .schemas import RuntimeOptions

logger = logging.getLogger("payda.ai.cloud")
ModelT = TypeVar("ModelT", bound=BaseModel)
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
Purpose = Literal["analysis", "generation"]
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)
_MAX_RETRY_AFTER = 60
_MAX_COOLDOWN_KEYS = 256
_groq_cooldowns: OrderedDict[bytes, float] = OrderedDict()
_groq_cooldowns_lock = Lock()


class CloudError(RuntimeError):
    """Provider failure with a sanitized, user-safe message."""

    def __init__(
        self, message: str, *, retryable: bool = False, status_code: int | None = None,
        retry_after: int | None = None, timed_out: bool = False,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code
        self.retry_after = retry_after
        self.timed_out = timed_out


class CloudConnectionError(CloudError):
    def __init__(self, message: str, *, timed_out: bool = False) -> None:
        super().__init__(message, retryable=True, timed_out=timed_out)


class CloudResponseError(CloudError):
    """Invalid model output that a caller can repair."""


class _ProviderResponseError(CloudError):
    """Incomplete or invalid provider response, before model output validation."""


class _HTTPError(CloudError):
    """Non-successful HTTP response, as opposed to invalid model output."""

    def __init__(self, provider: str, status: int, *, retry_after: int | None = None) -> None:
        super().__init__(
            f"{provider} returned HTTP {status}.",
            retryable=status in {408, 429} or 500 <= status < 600,
            status_code=status,
            retry_after=retry_after,
        )

    @classmethod
    def from_response(cls, provider: str, response: httpx.Response) -> _HTTPError:
        status = response.status_code
        delay = _retry_after_seconds(response.headers.get("Retry-After", "")) if status in {429, 503} else None
        return cls(provider, status, retry_after=delay)


def _retry_after_seconds(value: str) -> int | None:
    value = value.strip()
    try:
        if re.fullmatch(r"[0-9]+", value):
            return min(int(value), _MAX_RETRY_AFTER)
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(0, min(ceil(date.timestamp() - time.time()), _MAX_RETRY_AFTER))
    except (ValueError, OverflowError, OSError):
        return None


def _groq_cooldown_remaining(key_hash: bytes) -> int | None:
    with _groq_cooldowns_lock:
        deadline = _groq_cooldowns.get(key_hash)
        if deadline is None:
            return None
        remaining = deadline - monotonic()
        if remaining > 0:
            return ceil(remaining)
        del _groq_cooldowns[key_hash]
        return None


def _set_groq_cooldown(key_hash: bytes, delay: int) -> None:
    with _groq_cooldowns_lock:
        deadline = monotonic() + delay
        if deadline <= _groq_cooldowns.get(key_hash, 0):
            return
        _groq_cooldowns[key_hash] = deadline
        _groq_cooldowns.move_to_end(key_hash)
        if len(_groq_cooldowns) > _MAX_COOLDOWN_KEYS:
            _groq_cooldowns.popitem(last=False)


@dataclass(frozen=True)
class CloudGenerateResult:
    model: str
    content: str
    duration_ms: float
    prompt_tokens: int
    eval_tokens: int
    eval_duration_ns: int = 0
    load_duration_ns: int = 0
    total_duration_ns: int = 0

    @property
    def tokens_per_second(self) -> float:
        seconds = self.eval_duration_ns / 1_000_000_000 or self.duration_ms / 1000
        return round(self.eval_tokens / seconds, 2) if seconds > 0 else 0.0


def extract_json_payload(raw_text: str) -> str:
    """Extract JSON object/array from model text, handling code fences."""
    stripped = raw_text.strip()
    if not stripped:
        raise CloudResponseError("Model returned an empty response.", retryable=True)
    fence = _FENCED_JSON_RE.search(stripped)
    if fence:
        stripped = fence.group(1).strip()
    if stripped.startswith(("{", "[")):
        return stripped
    for opening, closing in (("{", "}"), ("[", "]")):
        first, last = stripped.find(opening), stripped.rfind(closing)
        if first >= 0 and last > first:
            return stripped[first:last + 1]
    return stripped


def _configured(value: str | None, env: str, default: str = "") -> str:
    return (value if value is not None else os.getenv(env, default)).strip()


def _gemini_model_name(value: str) -> str:
    name = value.removeprefix("models/")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise CloudError("Invalid Gemini model configuration.")
    return name


def _token_count(value: Any) -> int:
    return value if type(value) is int and value >= 0 else 0


def _json_instructions(system: str | None, schema: dict[str, Any] | str | None) -> str:
    if schema is None:
        return system or ""
    instruction = "Return a single valid JSON object."
    if isinstance(schema, dict):
        instruction += " Follow this JSON schema exactly:\n" + json.dumps(schema, ensure_ascii=False)
    return "\n\n".join(filter(None, [system, instruction]))


def _validate_key(provider: str, key: str) -> None:
    if not key:
        raise CloudError(f"{provider} API key is not configured.", status_code=401)
    if not re.fullmatch(r"[!-~]+", key):
        raise CloudError(f"{provider} API key is invalid.", status_code=401)


def _chat_result(data: dict[str, Any], provider: str, model: str) -> tuple[str, int, int, str]:
    if "error" in data:
        raise _ProviderResponseError(f"{provider} rejected the request.")
    choices = data.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else None
    if not isinstance(choice, dict):
        raise _ProviderResponseError(f"{provider} returned an invalid response.", retryable=True)
    reason = choice.get("finish_reason")
    if reason != "stop":
        raise _ProviderResponseError(
            f"{provider} did not complete the response.", retryable=reason in (None, "length", "error"),
        )
    message = choice.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise _ProviderResponseError(f"{provider} returned an empty response.", retryable=True)
    usage = data.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    return content, _token_count(usage.get("prompt_tokens")), _token_count(usage.get("completion_tokens")), model


class CloudClient:
    """Synchronous provider client. API keys stay in headers."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 120.0,
        cancelled: Event | None = None,
        http_client: httpx.Client | None = None,
        groq_api_key: str | None = None,
        groq_model: str | None = None,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        openrouter_api_key: str | None = None,
    ) -> None:
        if not isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("Timeout must be finite and positive.")
        self.cancelled = cancelled
        self.timeout_seconds = timeout_seconds
        self.groq_api_key = _configured(groq_api_key, "GROQ_API_KEY")
        self.groq_model = _configured(groq_model, "GROQ_MODEL", DEFAULT_GROQ_MODEL)
        self.gemini_api_key = _configured(gemini_api_key, "GEMINI_API_KEY")
        self.gemini_model = _gemini_model_name(
            _configured(gemini_model, "GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        )
        self.openrouter_api_key = _configured(openrouter_api_key, "OPENROUTER_API_KEY")
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(trust_env=False, follow_redirects=False)

    @property
    def attempt_timeout_seconds(self) -> float:
        if self.cancelled is not None and self.cancelled.is_set():
            raise CloudError("Generation cancelled.")
        # Leave time for fallback within the generation job's overall deadline.
        if self.openrouter_api_key or (self.gemini_api_key and self.groq_api_key):
            return min(self.timeout_seconds, 20.0)
        return self.timeout_seconds

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> CloudClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def list_model_names(self) -> list[str]:
        """Configured chat models in primary/fallback order."""
        names = []
        if (self.groq_api_key or self.openrouter_api_key) and self.groq_model:
            names.append(self.groq_model)
        if self.gemini_api_key and self.gemini_model not in names:
            names.append(self.gemini_model)
        return names

    def is_available(self) -> bool:
        """Check configuration readiness without a billable provider request."""
        return bool(self.list_model_names())

    def _request(
        self, provider: str, url: str, payload: dict[str, Any],
    ) -> dict[str, Any]:
        key = self.groq_api_key if provider == "Groq" else self.gemini_api_key
        _validate_key(provider, key)
        timeout = self.attempt_timeout_seconds
        key_hash = sha256(key.encode("ascii")).digest() if provider == "Groq" else None
        if key_hash is not None:
            remaining = _groq_cooldown_remaining(key_hash)
            if remaining is not None:
                raise _HTTPError(provider, 429, retry_after=remaining)
        headers = (
            {"Authorization": f"Bearer {key}"}
            if provider == "Groq" else {"x-goog-api-key": key}
        )
        try:
            response = self._client.request(
                "POST", url, headers=headers, json=payload,
                timeout=timeout, follow_redirects=False,
            )
        except httpx.RequestError as exc:
            raise CloudConnectionError(
                f"{provider} connection failed.", timed_out=isinstance(exc, httpx.TimeoutException),
            ) from None
        if not 200 <= response.status_code < 300:
            error = _HTTPError.from_response(provider, response)
            if key_hash is not None and error.status_code == 429 and error.retry_after:
                _set_groq_cooldown(key_hash, error.retry_after)
            raise error
        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise _ProviderResponseError(f"{provider} returned an invalid response.", retryable=True)
        return data

    def _groq_generate(
        self, *, model: str, prompt: str, system: str | None,
        options: RuntimeOptions, schema: dict[str, Any] | str | None,
    ) -> tuple[str, int, int, str]:
        instruction = _json_instructions(system, schema)
        messages = [{"role": "system", "content": instruction}] if instruction else []
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {
            "model": model, "messages": messages, "temperature": options.temperature,
            "top_p": options.top_p, "max_completion_tokens": options.num_predict,
            "stream": False,
        }
        # GPT-OSS requires room for reasoning in addition to the visible response.
        if model.startswith("openai/gpt-oss-"):
            payload["reasoning_effort"] = "low"
            payload["max_completion_tokens"] += 2048
        if options.seed is not None:
            payload["seed"] = options.seed
        if schema is not None:
            payload["response_format"] = {"type": "json_object"}
        if self.groq_api_key:
            try:
                data = self._request("Groq", GROQ_CHAT_URL, payload)
                return _chat_result(data, "Groq", model)
            except (CloudConnectionError, _HTTPError, _ProviderResponseError) as exc:
                if not exc.retryable or not self.openrouter_api_key:
                    raise
                logger.warning("Groq unavailable; trying free router.")
        elif not self.openrouter_api_key:
            _validate_key("Groq", self.groq_api_key)
        data, actual_model = self._free_generate(payload)
        return _chat_result(data, "OpenRouter", actual_model)

    def _free_generate(self, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        from .free_router import free_completion

        _validate_key("OpenRouter", self.openrouter_api_key)
        try:
            data = free_completion(
                self._client, self.openrouter_api_key, payload, self.attempt_timeout_seconds,
            )
        except httpx.HTTPStatusError as exc:
            raise _HTTPError.from_response("OpenRouter", exc.response) from None
        except httpx.RequestError as exc:
            raise CloudConnectionError(
                "OpenRouter connection failed.", timed_out=isinstance(exc, httpx.TimeoutException),
            ) from None
        except httpx.HTTPError:
            raise _ProviderResponseError("OpenRouter returned an invalid response.", retryable=True) from None
        model = data.get("model")
        if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,160}", model):
            model = "openrouter"
        return data, model

    def _gemini_generate(
        self, *, prompt: str, system: str | None,
        options: RuntimeOptions, schema: dict[str, Any] | str | None,
    ) -> tuple[str, int, int]:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        config: dict[str, Any] = {
            "temperature": options.temperature, "topP": options.top_p,
            "maxOutputTokens": options.num_predict,
        }
        if self.gemini_model.startswith("gemini-3"):
            config["thinkingConfig"] = {"thinkingLevel": "LOW", "includeThoughts": False}
            config["maxOutputTokens"] += 2048
        if schema is not None:
            config["responseMimeType"] = "application/json"
        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}], "generationConfig": config,
        }
        instruction = _json_instructions(system, schema)
        if instruction:
            payload["systemInstruction"] = {"parts": [{"text": instruction}]}
        data = self._request(
            "Gemini", f"{GEMINI_API_URL}/{self.gemini_model}:generateContent", payload,
        )
        try:
            candidate = data["candidates"][0]
            if candidate["finishReason"] != "STOP":
                raise CloudResponseError("Gemini did not complete the response.", retryable=True)
            content = "".join(
                part["text"] for part in candidate["content"]["parts"]
                if "text" in part and not part.get("thought")
            )
        except (KeyError, IndexError, TypeError, AttributeError):
            content = ""
        if not content.strip():
            raise CloudResponseError("Gemini returned an empty response.", retryable=True)
        usage = data.get("usageMetadata")
        usage = usage if isinstance(usage, dict) else {}
        generated_tokens = _token_count(usage.get("candidatesTokenCount")) + _token_count(usage.get("thoughtsTokenCount"))
        return content, _token_count(usage.get("promptTokenCount")), generated_tokens

    def generate(
        self, *, model: str, prompt: str, system: str | None = None,
        options: RuntimeOptions | None = None, json_schema: dict[str, Any] | str | None = None,
        purpose: Purpose = "analysis",
    ) -> CloudGenerateResult:
        """Choose Groq for analysis and Gemini for generation."""
        opts = options or RuntimeOptions()
        started = time.perf_counter()
        if purpose not in ("analysis", "generation"):
            raise CloudError("Invalid cloud request purpose.")
        arguments = dict(prompt=prompt, system=system, options=opts, schema=json_schema)
        if purpose == "generation" and self.gemini_api_key:
            try:
                content, input_tokens, output_tokens = self._gemini_generate(**arguments)
                model = self.gemini_model
            except (CloudConnectionError, _HTTPError) as exc:
                if not exc.retryable or not (self.groq_api_key or self.openrouter_api_key):
                    raise
                logger.warning("Gemini unavailable; trying Groq.")
                content, input_tokens, output_tokens, model = self._groq_generate(model=self.groq_model, **arguments)
        else:
            content, input_tokens, output_tokens, model = self._groq_generate(model=self.groq_model, **arguments)
        elapsed_ms = (time.perf_counter() - started) * 1000
        return CloudGenerateResult(
            model=model, content=content, duration_ms=round(elapsed_ms, 2),
            prompt_tokens=input_tokens, eval_tokens=output_tokens,
            total_duration_ns=int(elapsed_ms * 1_000_000),
        )

    def generate_structured(
        self, *, model: str, prompt: str, response_model: type[ModelT],
        system: str | None = None, options: RuntimeOptions | None = None,
        use_json_schema_format: bool = True, repair_invalid: Callable[[dict], ModelT] | None = None,
        purpose: Purpose = "analysis",
    ) -> tuple[ModelT, CloudGenerateResult]:
        fmt = response_model.model_json_schema() if use_json_schema_format else "json"
        result = self.generate(model=model, prompt=prompt, system=system, options=options, json_schema=fmt, purpose=purpose)
        parsed = self._parse_json(result.content)
        try:
            return response_model.model_validate(parsed), result
        except ValidationError:
            pass
        if repair_invalid is not None and isinstance(parsed, dict):
            return repair_invalid(parsed), result
        raise CloudResponseError(
            f"Schema validation failed for {response_model.__name__}.", retryable=True
        )

    @staticmethod
    def _parse_json(content: str) -> Any:
        try:
            return json.loads(extract_json_payload(content))
        except json.JSONDecodeError:
            pass
        raise CloudResponseError("Model returned invalid JSON.", retryable=True)

    def reason_json(self, prompt: str) -> dict:
        """Request a Groq JSON object from text."""
        text, _, _, _ = self._groq_generate(
            model=self.groq_model,
            prompt=prompt, system=None, options=RuntimeOptions(num_predict=8192),
            schema="json",
        )
        result = self._parse_json(text)
        if not isinstance(result, dict):
            raise CloudResponseError("Model returned a non-object JSON response.", retryable=True)
        return result

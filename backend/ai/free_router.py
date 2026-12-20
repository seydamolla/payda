"""Opt-in failover for Groq using only OpenRouter's free model pool."""

import httpx


def free_completion(http: httpx.Client, api_key: str, payload: dict, timeout: float) -> dict:
    body = {
        "model": "openrouter/free",
        "provider": {"data_collection": "deny"},
        "messages": payload["messages"],
    }
    for key in ("temperature", "response_format", "max_tokens"):
        if key in payload:
            body[key] = payload[key]
    if "max_completion_tokens" in payload:
        body["max_tokens"] = payload["max_completion_tokens"]
    response = http.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json=body,
        timeout=timeout,
        follow_redirects=False,
    )
    response.raise_for_status()
    try:
        result = response.json()
    except ValueError:
        result = None
    if not isinstance(result, dict) or not result.get("choices") or "error" in result:
        raise httpx.HTTPError("Ücretsiz yedek sağlayıcı geçerli yanıt vermedi.")
    return result

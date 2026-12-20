"""Select configured providers without local hardware checks."""

from __future__ import annotations

from .cloud_client import CloudClient, CloudError, Purpose
from .schemas import RuntimeOptions


class ModelUnavailable(CloudError):
    """A cloud provider is not configured for the requested purpose."""


def select_model(client: CloudClient, *, purpose: Purpose = "analysis") -> str:
    if purpose == "generation" and client.gemini_api_key:
        return client.gemini_model
    if client.groq_api_key or client.openrouter_api_key:
        return client.groq_model
    raise ModelUnavailable("AI provider configuration is missing.")


class ModelManager:
    def __init__(self, client: CloudClient | None = None) -> None:
        self.client = client

    def list_configured_models(self) -> list[str]:
        return self.client.list_model_names() if self.client else []

    def select_best_available_model(
        self, preferred_model: str | None = None, *, purpose: Purpose = "generation",
    ) -> str:
        if self.client is None:
            raise ModelUnavailable("AI provider configuration is missing.")
        selected = select_model(self.client, purpose=purpose)
        if preferred_model and preferred_model not in self.list_configured_models():
            raise ModelUnavailable("Selected cloud model is not configured.")
        return selected

    def build_runtime_options(
        self, *, temperature: float = 0.25, num_predict: int = 2048,
        seed: int | None = None,
    ) -> RuntimeOptions:
        return RuntimeOptions(temperature=temperature, num_predict=num_predict, seed=seed)

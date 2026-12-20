"""Retry orchestration with schema feedback and terminology repair loops."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from .cloud_client import CloudGenerateResult, CloudResponseError
from .schemas import GenerationTelemetry

logger = logging.getLogger("payda.ai.retry")

T = TypeVar("T")


class RetryExhaustedError(RuntimeError):
    """Raised when all generation/repair attempts fail."""

    def __init__(self, message: str, errors: list[str], attempts: int) -> None:
        super().__init__(message)
        self.errors = errors
        self.attempts = attempts


@dataclass
class RetryOutcome:
    value: object
    telemetry: GenerationTelemetry
    warnings: list[str] = field(default_factory=list)


class RetryManager:
    """Executes cloud AI calls with backoff and error-guided regeneration."""

    def __init__(
        self,
        max_attempts: int = 3,
        base_backoff_seconds: float = 0.4,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.max_attempts = max_attempts
        self.base_backoff_seconds = base_backoff_seconds
        self._sleep = sleep_fn

    def run_with_repair(
        self,
        *,
        model: str,
        operation_name: str,
        call_fn: Callable[[int, str | None], tuple[T, CloudGenerateResult]],
        validator_fn: Callable[[T], list[str]] | None = None,
        approval_fn: Callable[[T], None] | None = None,
    ) -> tuple[T, GenerationTelemetry, list[str]]:
        """Invoke call_fn up to max_attempts, feeding validation failures back.

        Returns `(validated_value, telemetry, remaining_non_fatal_warnings)`.
        """
        errors_history: list[str] = []
        feedback: str | None = None
        total_duration_ms = 0.0
        total_eval_tokens = 0
        total_prompt_tokens = 0
        last_valid_value: T | None = None
        last_valid_model = model
        last_validation_issues: list[str] = []
        started_all = time.perf_counter()

        for attempt in range(1, self.max_attempts + 1):
            try:
                value, raw_meta = call_fn(attempt, feedback)
                total_duration_ms += raw_meta.duration_ms
                total_eval_tokens += raw_meta.eval_tokens
                total_prompt_tokens += raw_meta.prompt_tokens
                response_model = raw_meta.model
            # Transport failover is complete before this content repair loop.
            except CloudResponseError as exc:
                if not exc.retryable:
                    raise
                err_text = str(exc)
                errors_history.append(f"Deneme {attempt}: {err_text}")
                feedback = f"Önceki yanıtta teknik/şema hatası oluştu: {err_text[:400]}"
                logger.warning(
                    "Operation %s failed attempt %d/%d: %s",
                    operation_name,
                    attempt,
                    self.max_attempts,
                    type(exc).__name__,
                )
                if attempt < self.max_attempts:
                    self._sleep(self.base_backoff_seconds * (2 ** (attempt - 1)))
                continue

            issues = validator_fn(value) if validator_fn is not None else []
            if approval_fn is not None:
                try:
                    approval_fn(value)
                except ValueError as exc:
                    # Rejected candidates cannot be used by the schema-valid
                    # fallback. Provider errors propagate to the job boundary.
                    feedback = str(exc)
                    errors_history.append(f"Deneme {attempt}: {feedback}")
                    if attempt < self.max_attempts:
                        self._sleep(self.base_backoff_seconds * (2 ** (attempt - 1)))
                    continue
            if not issues:
                elapsed_ms = max(total_duration_ms, (time.perf_counter() - started_all) * 1000.0)
                tps = (
                    round(total_eval_tokens / (elapsed_ms / 1000.0), 2)
                    if elapsed_ms > 0 and total_eval_tokens > 0
                    else 0.0
                )
                telemetry = GenerationTelemetry(
                    model=response_model,
                    total_attempts=attempt,
                    total_duration_ms=round(elapsed_ms, 2),
                    eval_tokens=total_eval_tokens,
                    prompt_tokens=total_prompt_tokens,
                    tokens_per_second=tps,
                )
                return value, telemetry, []

            last_valid_value = value
            last_valid_model = response_model
            last_validation_issues = issues
            errors_history.append(f"Deneme {attempt}: {'; '.join(issues)}")
            feedback = "\n".join(f"- {issue}" for issue in issues[:8])
            logger.warning(
                "Operation %s validation issues on attempt %d/%d (count=%d)",
                operation_name,
                attempt,
                self.max_attempts,
                len(issues),
            )
            if attempt < self.max_attempts:
                self._sleep(self.base_backoff_seconds * (2 ** (attempt - 1)))

        if last_valid_value is not None:
            # Return the last schema-valid payload along with its warnings so caller
            # can surface findings to the teacher instead of discarding usable work.
            elapsed_ms = max(total_duration_ms, (time.perf_counter() - started_all) * 1000.0)
            tps = (
                round(total_eval_tokens / (elapsed_ms / 1000.0), 2)
                if elapsed_ms > 0 and total_eval_tokens > 0
                else 0.0
            )
            telemetry = GenerationTelemetry(
                model=last_valid_model,
                total_attempts=self.max_attempts,
                total_duration_ms=round(elapsed_ms, 2),
                eval_tokens=total_eval_tokens,
                prompt_tokens=total_prompt_tokens,
                tokens_per_second=tps,
            )
            return last_valid_value, telemetry, last_validation_issues

        raise RetryExhaustedError(
            f"{operation_name} failed after {self.max_attempts} attempts.",
            errors=errors_history,
            attempts=self.max_attempts,
        )

"""LLM dispatcher with primary → fallback failover.

Stages B/C/D/E all want the same pattern: try the ModelPlan's primary
model with retry-with-backoff, and on terminal failure automatically
retry the *same prompt* against the plan's fallback model. Historically
only Stage B implemented this; C/D/E silently ignored the fallback
column, turning single-provider outages into full task failures.

This module centralises the failover so every stage behaves the same.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Callable

from app.infra.retry import LLMNetworkError, retry_with_backoff
from app.llm.adapter import LLMResponse, create_adapter
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)


@dataclass
class FallbackOutcome:
    response: LLMResponse
    model_name: str
    used_fallback: bool


def _non_empty(resp: LLMResponse) -> bool:
    """A successful response must contain at least one character of output."""
    return bool((resp.content or "").strip()) or (resp.output_tokens or 0) > 0


async def call_with_fallback(
    primary_model: str,
    fallback_model: str | None,
    *,
    system: str,
    user: str,
    max_tokens: int,
    timeout_sec: float | None = None,
    on_attempt: Callable[[str, bool], None] | None = None,
) -> FallbackOutcome:
    """Run ``adapter.generate`` against ``primary_model``; on failure retry
    once with ``fallback_model``.

    "Failure" means any exception, or an empty-content response (silent
    provider failure mode — see ``model_health._probe_model`` for the
    same logic). ``retry_with_backoff`` still handles 429/5xx retries
    inside each model attempt.

    Raises the fallback's exception (or ``LLMNetworkError``) if both
    models fail. Callers are expected to catch and degrade.
    """
    attempts: list[tuple[str, bool]] = [(primary_model, False)]
    if fallback_model and fallback_model != primary_model:
        attempts.append((fallback_model, True))

    last_exc: Exception | None = None
    for model_name, is_fallback in attempts:
        if on_attempt is not None:
            try:
                on_attempt(model_name, is_fallback)
            except Exception:  # noqa: BLE001 — telemetry callback, not fatal
                logger.exception("call_with_fallback: on_attempt callback raised")
        try:
            api_key = await _get_api_key(model_name)
            adapter = create_adapter(model_name, api_key)

            async def _call() -> LLMResponse:
                coro = adapter.generate(system=system, user=user, max_tokens=max_tokens)
                if timeout_sec is not None:
                    return await asyncio.wait_for(coro, timeout=timeout_sec)
                return await coro

            resp = await retry_with_backoff(_call)
        except Exception as e:  # noqa: BLE001 — promote to fallback
            last_exc = e
            logger.warning(
                "call_with_fallback: %s failed (%s); %s",
                model_name,
                f"{type(e).__name__}: {e}"[:200],
                "trying fallback" if not is_fallback and fallback_model else "no more attempts",
            )
            continue

        if not _non_empty(resp):
            last_exc = LLMNetworkError(
                RuntimeError(f"{model_name}: empty response (model may not exist)")
            )
            logger.warning(
                "call_with_fallback: %s returned empty content; %s",
                model_name,
                "trying fallback" if not is_fallback and fallback_model else "no more attempts",
            )
            continue

        return FallbackOutcome(
            response=resp, model_name=model_name, used_fallback=is_fallback
        )

    assert last_exc is not None
    raise last_exc

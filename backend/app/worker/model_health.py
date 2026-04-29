"""Periodic model-health prober.

Every ``SWEEP_INTERVAL_SEC`` seconds, pings each unique model referenced by
any active ``ModelPlan`` with a trivial prompt and upserts the outcome into
``model_health``. The admin API surfaces those rows so operators can spot
provider outages / wrong API keys / renamed models before a task fails.
"""
import asyncio
import logging
import time
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import async_session_factory
from app.llm.adapter import create_adapter
from app.models.model_health import ModelHealth
from app.models.model_plan import ModelPlan
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

# 30 min between probes — small enough to detect outages fast, large enough
# to keep provider spend negligible (a handful of 8-token calls per model).
SWEEP_INTERVAL_SEC = 1800

# Short, innocuous ping. max_tokens is tiny so cost stays near zero. The
# prompt asks for JSON because the Gemini adapter pins
# ``response_mime_type=application/json`` for pipeline consistency — asking
# it to emit plain "ok" yields an empty body and false-positives the probe.
_PING_SYSTEM = 'Health probe. Reply with JSON: {"status":"ok"}'
_PING_USER = 'ping'
# Large enough to survive thinking-model overhead. Gemini 2.5 Pro routinely
# consumes 500–1500 tokens on internal reasoning before emitting any visible
# output under JSON mime — 512 tripped false "empty response" flags. 2048
# costs fractions of a cent per probe and stays reliable across providers.
_PING_MAX_TOKENS = 2048
_PING_TIMEOUT_SEC = 30


def _collect_model_names(plans: list[ModelPlan]) -> set[str]:
    names: set[str] = set()
    for p in plans:
        for field in (
            p.stage_b_primary,
            p.stage_b_fallback,
            p.stage_cd_primary,
            p.stage_cd_fallback,
            p.stage_e_primary,
            p.stage_e_fallback,
        ):
            if field:
                names.add(field)
    return names


async def _probe_model(model_name: str) -> tuple[bool, str | None, int | None]:
    """Return (is_ok, error_message, latency_ms)."""
    try:
        api_key = await _get_api_key(model_name)
    except ValueError as e:
        return False, str(e), None

    try:
        adapter = create_adapter(model_name, api_key)
    except Exception as e:
        return False, f"{type(e).__name__}: {e}", None

    started = time.monotonic()
    try:
        resp = await asyncio.wait_for(
            adapter.generate(
                system=_PING_SYSTEM,
                user=_PING_USER,
                max_tokens=_PING_MAX_TOKENS,
            ),
            timeout=_PING_TIMEOUT_SEC,
        )
    except asyncio.TimeoutError:
        elapsed = int((time.monotonic() - started) * 1000)
        return False, f"probe timed out after {_PING_TIMEOUT_SEC}s", elapsed
    except Exception as e:
        elapsed = int((time.monotonic() - started) * 1000)
        msg = f"{type(e).__name__}: {e}"
        return False, msg[:500], elapsed

    elapsed = int((time.monotonic() - started) * 1000)
    # Treat an empty response as unhealthy. A working model responding to
    # a trivial "reply ok" prompt should always produce at least one token
    # of visible output. An empty body means either the model identifier
    # doesn't exist on the provider (OpenAI-compatible endpoints silently
    # accept unknown model names and return empty choices) or a safety
    # filter is permanently blocking — either way the model is unusable.
    content = (resp.content or "").strip()
    if not content and (resp.output_tokens or 0) == 0:
        return False, "empty response — model may not exist or is blocked", elapsed
    return True, None, elapsed


async def _upsert(
    model_name: str, is_ok: bool, error: str | None, latency_ms: int | None
) -> None:
    now = datetime.utcnow()
    async with async_session_factory() as session:
        stmt = pg_insert(ModelHealth).values(
            model_name=model_name,
            checked_at=now,
            is_ok=is_ok,
            error_message=error,
            latency_ms=latency_ms,
        ).on_conflict_do_update(
            index_elements=[ModelHealth.model_name],
            set_=dict(
                checked_at=now,
                is_ok=is_ok,
                error_message=error,
                latency_ms=latency_ms,
            ),
        )
        await session.execute(stmt)
        await session.commit()


async def _sweep_once() -> int:
    async with async_session_factory() as session:
        rows = await session.execute(select(ModelPlan))
        plans = list(rows.scalars().all())
    names = _collect_model_names(plans)
    if not names:
        return 0
    for name in sorted(names):
        ok, err, latency = await _probe_model(name)
        try:
            await _upsert(name, ok, err, latency)
        except Exception:
            logger.exception("model_health: upsert failed for %s", name)
            continue
        if ok:
            logger.info("model_health: %s ok (%sms)", name, latency)
        else:
            logger.warning("model_health: %s FAIL (%s)", name, err)
    return len(names)


async def model_health_sweeper() -> None:
    """Forever loop; probe every ``SWEEP_INTERVAL_SEC`` seconds."""
    logger.info(
        "model_health sweeper started (interval=%ds)", SWEEP_INTERVAL_SEC
    )
    # Delay the first sweep a little so startup isn't blocked on N slow
    # provider calls, and so a batch restart of workers doesn't stampede the
    # providers at the same moment.
    await asyncio.sleep(60)
    while True:
        try:
            await _sweep_once()
        except Exception:
            logger.exception("model_health sweep failed")
        await asyncio.sleep(SWEEP_INTERVAL_SEC)

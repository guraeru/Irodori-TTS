"""Tailscale-only HTTP bridge for the registered Irodori-TTS voices.

This module only assembles the FastAPI app. Shared state lives in ``state.py``,
request schemas in ``schemas.py``, and endpoints in ``api_*.py``.
"""

from __future__ import annotations

import time

from fastapi import FastAPI, Request

from . import state
from .api_dialogue import router as dialogue_router
from .api_meta import router as meta_router
from .api_tts import router as tts_router

# Re-exported for run.py and existing tooling/tests.
from .state import (  # noqa: F401
    CACHE,
    CONFIG,
    DEFAULT_ENTRY,
    REGISTRY,
    RUNTIMES,
    RUNTIME_KEYS,
    logger,
    require_key,
)

app = FastAPI(title="Irodori-TTS Bridge", version="2.1.0")
app.include_router(meta_router)
app.include_router(tts_router)
app.include_router(dialogue_router)


@app.on_event("startup")
def _startup() -> None:
    state.RUNTIMES.request_load(
        state.RUNTIME_KEYS[state.DEFAULT_ENTRY.voice_id],
        state.DEFAULT_ENTRY.voice_id,
    )


@app.middleware("http")
async def _log_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    state.logger.info(
        "%s %s -> %d %.2fs client=%s",
        request.method,
        request.url.path,
        response.status_code,
        time.perf_counter() - started,
        request.client.host if request.client else "?",
    )
    return response


__all__ = [
    "CACHE",
    "CONFIG",
    "DEFAULT_ENTRY",
    "REGISTRY",
    "RUNTIMES",
    "RUNTIME_KEYS",
    "app",
    "logger",
    "require_key",
]
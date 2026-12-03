"""Shared bridge state: config, registry, runtimes, cache and auth."""

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException

from .auth import create_require_key
from .config import REPO_ROOT, load_config
from .registry import VoiceEntry, VoiceRegistry, load_registry, single_voice_registry
from .runtime_pool import RuntimePool, runtime_key_for
from .tts_cache import TTSCache

CONFIG = load_config()


def _build_logger() -> logging.Logger:
    CONFIG.log_dir.mkdir(parents=True, exist_ok=True)
    log_file = CONFIG.log_dir / f"bridge_{datetime.now():%Y-%m-%d}.log"
    logger = logging.getLogger("irodori_bridge")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    for handler in (logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


logger = _build_logger()


def _load_voices() -> VoiceRegistry:
    path = CONFIG.registry_path
    if path.is_file():
        return load_registry(path)
    logger.warning("voice registry not found at %s; falling back to %s", path, CONFIG.preset_path)
    return single_voice_registry(CONFIG.preset_path)


REGISTRY = _load_voices()
DEFAULT_ENTRY: VoiceEntry = REGISTRY.default_entry
for _entry in REGISTRY.adopted():
    if _entry.profile is not None and _entry.profile.chunk_chars <= 0:
        _entry.profile.chunk_chars = CONFIG.chunk_chars
if CONFIG.default_voice_id and CONFIG.default_voice_id != DEFAULT_ENTRY.voice_id:
    try:
        DEFAULT_ENTRY = REGISTRY.require_adopted(CONFIG.default_voice_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "ignoring IRODORI_BRIDGE_DEFAULT_VOICE=%s (%s); using %s",
            CONFIG.default_voice_id, exc, DEFAULT_ENTRY.voice_id,
        )

RUNTIMES = RuntimePool(logger)
RUNTIME_KEYS = {
    entry.voice_id: runtime_key_for(entry.profile) for entry in REGISTRY.adopted()
}
CACHE = TTSCache(
    CONFIG.tts_cache_dir,
    enabled=CONFIG.tts_cache_enabled,
    max_items=CONFIG.tts_cache_max_items,
    logger=logger,
)
STARTED_AT = time.time()
require_key = create_require_key(CONFIG, logger)


def preset_label(path: Path) -> str:
    """Repo-relative preset path; absolute fallback for out-of-tree test presets."""
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def resolve_voice(requested: str | None) -> VoiceEntry:
    voice_id = (requested or "").strip() or DEFAULT_ENTRY.voice_id
    entry = REGISTRY.get(voice_id)
    if entry is None:
        available = ", ".join(item.voice_id for item in REGISTRY.adopted())
        raise HTTPException(
            status_code=404,
            detail=f"unknown voice_id '{voice_id}'; available: {available}",
        )
    if not entry.is_adopted:
        raise HTTPException(
            status_code=404,
            detail=f"voice_id '{voice_id}' is not adopted yet",
        )
    return entry


def require_runtime(voice_id: str):
    key = RUNTIME_KEYS[voice_id]
    runtime = RUNTIMES.get(key)
    if runtime is not None:
        return runtime
    state, error = RUNTIMES.status(key)
    if state == "error":
        logger.error("voice unavailable voice_id=%s error=%s", voice_id, error)
        raise HTTPException(
            status_code=503,
            detail=f"voice '{voice_id}' is unavailable because its model failed to load",
        )
    RUNTIMES.request_load(key, voice_id)
    raise HTTPException(
        status_code=503, detail=f"voice '{voice_id}' is loading; retry shortly"
    )
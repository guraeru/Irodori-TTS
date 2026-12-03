"""Health and voice-list endpoints."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends

from . import state

router = APIRouter()


@router.get("/health", dependencies=[Depends(state.require_key)])
def health() -> dict:
    profile = state.DEFAULT_ENTRY.profile
    key = state.RUNTIME_KEYS[state.DEFAULT_ENTRY.voice_id]
    status_code, error = state.RUNTIMES.status(key)
    status = {"ready": "ready", "loading": "loading", "idle": "loading"}.get(
        status_code, "error"
    )
    return {
        "status": status,
        "ready": status_code == "ready",
        "loading": status_code in {"loading", "idle"},
        "error": error,
        "voice": {
            "registered": True,
            "voice_id": state.DEFAULT_ENTRY.voice_id,
            "name": profile.name,
            "display_name": state.DEFAULT_ENTRY.display_name,
            "preset": state.preset_label(profile.preset_path),
            "preset_version": state.DEFAULT_ENTRY.preset_version,
            "reference": state.preset_label(profile.reference_wav)
            if profile.reference_wav
            else None,
            "seed": profile.seed,
        },
        "default_voice_id": state.DEFAULT_ENTRY.voice_id,
        "voices": [entry.voice_id for entry in state.REGISTRY.adopted()],
        "model": profile.model,
        "response_format": state.CONFIG.response_format,
        "uptime_seconds": round(time.time() - state.STARTED_AT, 1),
    }


@router.get("/voices", dependencies=[Depends(state.require_key)])
def voices() -> dict:
    return {
        "default_voice_id": state.DEFAULT_ENTRY.voice_id,
        "voices": [
            entry.summary(state.DEFAULT_ENTRY.voice_id)
            for entry in state.REGISTRY.adopted()
        ],
    }
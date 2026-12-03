"""Single-utterance TTS endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from . import state
from .schemas import TTSRequest
from .voice import synthesize

router = APIRouter()


def _clean_text(text: str, style: str | None) -> tuple[str, str | None]:
    cleaned = (text or "").strip()
    cleaned_style = None if style is None else str(style).strip() or None
    if not cleaned:
        raise HTTPException(status_code=400, detail="text must not be empty")
    if len(cleaned) > state.CONFIG.max_text_chars:
        raise HTTPException(
            status_code=413,
            detail=f"text is too long (max {state.CONFIG.max_text_chars} characters)",
        )
    if cleaned_style and len(cleaned_style) > 300:
        raise HTTPException(status_code=400, detail="style must be 300 characters or fewer")
    return cleaned, cleaned_style


@router.post("/tts", dependencies=[Depends(state.require_key)])
async def tts(payload: TTSRequest):
    text, style = _clean_text(payload.text, payload.style)
    entry = state.resolve_voice(payload.voice_id)
    profile = entry.profile
    runtime = state.require_runtime(entry.voice_id)
    fmt = payload.format or state.CONFIG.response_format
    try:
        output = await run_in_threadpool(synthesize, runtime, profile, text, style, fmt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        state.logger.exception("synthesis failed voice_id=%s", entry.voice_id)
        raise HTTPException(status_code=500, detail="synthesis failed") from exc

    headers = {
        "X-Voice": entry.header_tag,
        "X-Voice-Id": entry.voice_id,
        "X-Voice-Preset": state.preset_label(profile.preset_path),
        "X-Voice-Preset-Version": entry.preset_version,
        "X-Seed": str(profile.seed),
        "X-Audio-Format": output.audio_format,
        "X-Duration-Seconds": f"{output.duration:.2f}",
        "X-Chunks": str(output.chunks),
        "Content-Disposition": f'attachment; filename="speech{output.extension}"',
        "Cache-Control": "no-store",
    }
    state.logger.info(
        "tts ok voice_id=%s chars=%d style_len=%d chunks=%d duration=%.2fs format=%s",
        entry.voice_id, len(text), len(style or ""), output.chunks,
        output.duration, output.audio_format,
    )
    return Response(content=output.data, media_type=output.content_type, headers=headers)
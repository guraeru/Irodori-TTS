"""Dialogue (multi-segment) TTS endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from . import state
from .audio import encode_audio
from .dialogue import DialogueSegment, synthesize_dialogue
from .schemas import DialogueRequest

router = APIRouter()


def _segment_or_error(raw, index: int) -> DialogueSegment:
    text = (raw.text or "").strip()
    style = None if raw.style is None else str(raw.style).strip() or None
    if not text:
        raise HTTPException(status_code=400, detail=f"segment {index}: text must not be empty")
    if len(text) > state.CONFIG.max_text_chars:
        raise HTTPException(
            status_code=413,
            detail=(
                f"segment {index}: text is too long "
                f"(max {state.CONFIG.max_text_chars} characters)"
            ),
        )
    if style and len(style) > 300:
        raise HTTPException(
            status_code=400, detail=f"segment {index}: style must be 300 characters or fewer"
        )
    gap = raw.gap_after_ms
    if gap is not None and not (0 <= int(gap) <= 5000):
        raise HTTPException(
            status_code=400, detail=f"segment {index}: gap_after_ms must be 0..5000"
        )
    entry = state.resolve_voice(raw.voice_id)
    return DialogueSegment(
        text=text,
        voice_id=entry.voice_id,
        style=style,
        gap_after_ms=None if gap is None else int(gap),
    )


@router.post("/tts/batch", dependencies=[Depends(state.require_key)])
async def tts_batch(payload: DialogueRequest):
    if not payload.segments:
        raise HTTPException(status_code=400, detail="segments must not be empty")
    if len(payload.segments) > state.CONFIG.dialogue_max_segments:
        raise HTTPException(
            status_code=413,
            detail=f"too many segments (max {state.CONFIG.dialogue_max_segments})",
        )

    segments = [
        _segment_or_error(raw, index)
        for index, raw in enumerate(payload.segments, start=1)
    ]
    voice_ids = sorted({segment.voice_id for segment in segments})
    for voice_id in voice_ids:
        state.require_runtime(voice_id)

    gap_ms = (
        state.CONFIG.dialogue_gap_ms if payload.gap_ms is None else int(payload.gap_ms)
    )
    if not (0 <= gap_ms <= 5000):
        raise HTTPException(status_code=400, detail="gap_ms must be 0..5000")
    fmt = payload.format or state.CONFIG.response_format

    def runtime_for(voice_id: str):
        return state.RUNTIMES.get(state.RUNTIME_KEYS[voice_id])

    try:
        result = await run_in_threadpool(
            synthesize_dialogue,
            runtime_for,
            state.REGISTRY,
            segments,
            gap_ms=gap_ms,
            cache=state.CACHE,
            batch_size=state.CONFIG.dialogue_batch_size,
            logger=state.logger,
        )
        data, content_type, extension, audio_format = encode_audio(
            result.audio, result.sample_rate, fmt
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        state.logger.exception("dialogue synthesis failed")
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        state.logger.exception("dialogue synthesis failed")
        raise HTTPException(status_code=500, detail="dialogue synthesis failed") from exc

    hits = sum(1 for hit in result.cache_hits if hit)
    total = len(result.audio) / result.sample_rate if result.sample_rate else 0.0
    headers = {
        "X-Segments": str(len(result.segment_durations)),
        "X-Segment-Durations": ",".join(
            f"{value:.3f}" for value in result.segment_durations
        ),
        "X-Total-Duration": f"{total:.2f}",
        "X-Cache": f"hits={hits},misses={len(result.cache_hits) - hits}",
        "X-Segment-Cache": "".join("H" if hit else "M" for hit in result.cache_hits),
        "X-Batches": str(result.batches),
        "X-Compute-Seconds": f"{result.compute_seconds:.2f}",
        "X-Voice-Ids": ",".join(voice_ids),
        "X-Audio-Format": audio_format,
        "Content-Disposition": f'attachment; filename="dialogue{extension}"',
        "Cache-Control": "no-store",
    }
    state.logger.info(
        "tts batch ok segments=%d voices=%s hits=%d batches=%d duration=%.2fs format=%s",
        len(result.segment_durations), ",".join(voice_ids), hits,
        result.batches, total, audio_format,
    )
    return Response(content=data, media_type=content_type, headers=headers)
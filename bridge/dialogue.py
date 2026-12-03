"""Dialogue (multi-speaker) synthesis planning.

Segments are independent, so we group them by voice (not by chronological
order), batch the chunks of each group, then reassemble the audio in the
original script order with gaps. This keeps GPU utilization high even when the
script alternates speakers on every line.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from .tts_cache import TTSCache, profile_fingerprint, segment_cache_key
from .text import chunk_text
from .voice import VoiceProfile, build_sampling_request, compose_caption, use_reference_for

CHUNK_PAUSE_SECONDS = 0.12


@dataclass
class DialogueSegment:
    text: str
    voice_id: str
    style: str | None = None
    gap_after_ms: int | None = None


@dataclass
class DialogueResult:
    audio: np.ndarray
    sample_rate: int
    segment_durations: list[float]
    cache_hits: list[bool]
    batches: int
    compute_seconds: float
    seeds: list[list[int]]


@dataclass
class _Resolved:
    segment: DialogueSegment
    profile: VoiceProfile
    caption: str
    chunks: list[str]
    key: str
    use_reference: bool = False
    duration_scale: float | None = None
    cache_hit: bool = False
    audio: np.ndarray | None = None
    seeds: list[int] = field(default_factory=list)


@dataclass
class _Job:
    resolved_index: int
    chunk_index: int
    request: object


def _mono(audio) -> np.ndarray:
    array = audio.detach().to(device="cpu").numpy()
    array = np.asarray(array, dtype=np.float32)
    if array.ndim == 2:
        array = array.squeeze(0)
    return array


def _join(parts: list[np.ndarray], sr: int, gap_seconds: float) -> np.ndarray:
    if not parts:
        return np.zeros(0, dtype=np.float32)
    if gap_seconds <= 0:
        return np.concatenate(parts)
    silence = np.zeros(int(sr * gap_seconds), dtype=np.float32)
    pieces: list[np.ndarray] = []
    for index, part in enumerate(parts):
        if index:
            pieces.append(silence)
        pieces.append(part)
    return np.concatenate(pieces)


def synthesize_dialogue(
    runtime_for: Callable[[str], object | None],
    registry,
    segments: list[DialogueSegment],
    *,
    gap_ms: int,
    cache: TTSCache,
    batch_size: int,
    logger,
) -> DialogueResult:
    started = time.perf_counter()
    fingerprints: dict[str, str] = {}
    resolved: list[_Resolved] = []
    sample_rates: set[int] = set()

    for index, segment in enumerate(segments):
        entry = registry.get(segment.voice_id)
        if entry is None or not entry.is_adopted or entry.profile is None:
            available = ", ".join(item.voice_id for item in registry.adopted())
            raise LookupError(
                f"segment {index + 1}: unknown voice_id '{segment.voice_id}'; available: {available}"
            )
        profile = entry.profile
        chunks = chunk_text(segment.text, int(profile.chunk_chars or 120))
        if not chunks:
            raise ValueError(f"segment {index + 1}: text is empty")
        caption = compose_caption(profile, segment.style)
        fingerprint = fingerprints.setdefault(segment.voice_id, profile_fingerprint(profile))
        key = segment_cache_key(fingerprint, segment.voice_id, segment.text, segment.style)
        use_reference = use_reference_for(profile, segment.text)
        duration_scale = (
            profile.short_text_duration_scale
            if not use_reference and profile.short_text_duration_scale is not None
            else None
        )
        item = _Resolved(
            segment=segment,
            profile=profile,
            caption=caption,
            chunks=chunks,
            key=key,
            use_reference=use_reference,
            duration_scale=duration_scale,
        )
        cached = cache.get(key)
        if cached is not None:
            item.cache_hit = True
            item.audio = cached.audio
            sample_rates.add(cached.sample_rate)
        resolved.append(item)

    jobs: list[_Job] = []
    for index, item in enumerate(resolved):
        if item.cache_hit:
            continue
        stride = int(item.profile.generation.get("seed_stride", 0))
        for chunk_index, chunk in enumerate(item.chunks):
            seed = item.profile.seed + chunk_index * stride
            jobs.append(
                _Job(
                    resolved_index=index,
                    chunk_index=chunk_index,
                    request=build_sampling_request(
                        item.profile,
                        chunk,
                        item.caption,
                        seed,
                        use_reference=item.use_reference,
                        duration_scale=item.duration_scale,
                    ),
                )
            )

    grouped: dict[tuple[str, str], list[_Job]] = {}
    for job in jobs:
        item = resolved[job.resolved_index]
        grouped.setdefault((item.segment.voice_id, item.segment.style or ""), []).append(job)

    chunk_audio: dict[tuple[int, int], np.ndarray] = {}
    chunk_seeds: dict[tuple[int, int], int] = {}
    batches = 0
    for (voice_id, _style), group in grouped.items():
        runtime = runtime_for(voice_id)
        if runtime is None:
            raise RuntimeError(f"voice '{voice_id}' runtime is not ready")
        size = max(1, int(batch_size))
        for offset in range(0, len(group), size):
            batch = group[offset : offset + size]
            results = runtime.synthesize_batch([job.request for job in batch])
            batches += 1
            for job, result in zip(batch, results, strict=True):
                chunk_audio[(job.resolved_index, job.chunk_index)] = _mono(result.audio)
                chunk_seeds[(job.resolved_index, job.chunk_index)] = int(result.used_seed)
                sample_rates.add(int(result.sample_rate))

    if len(sample_rates) > 1:
        raise RuntimeError(f"sample rate mismatch in dialogue synthesis: {sample_rates}")
    sample_rate = next(iter(sample_rates)) if sample_rates else 48000

    for index, item in enumerate(resolved):
        if item.cache_hit:
            continue
        parts = [chunk_audio[(index, chunk_index)] for chunk_index in range(len(item.chunks))]
        merged = _join(parts, sample_rate, CHUNK_PAUSE_SECONDS)
        item.audio = merged
        item.seeds = [chunk_seeds[(index, chunk_index)] for chunk_index in range(len(item.chunks))]
        cache.put(item.key, merged, sample_rate)

    pieces: list[np.ndarray] = []
    durations: list[float] = []
    for index, item in enumerate(resolved):
        if item.audio is None:
            raise RuntimeError("dialogue segment has no audio")
        pieces.append(item.audio)
        durations.append(round(len(item.audio) / sample_rate, 3))
        if index < len(resolved) - 1:
            gap = item.segment.gap_after_ms
            gap_value = gap_ms if gap is None else gap
            if gap_value > 0:
                pieces.append(np.zeros(int(sample_rate * gap_value / 1000), dtype=np.float32))

    audio = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    compute_seconds = time.perf_counter() - started
    logger.info(
        "dialogue segments=%d hits=%d batches=%d duration=%.2fs compute=%.1fs",
        len(resolved),
        sum(1 for item in resolved if item.cache_hit),
        batches,
        len(audio) / sample_rate if sample_rate else 0.0,
        compute_seconds,
    )
    return DialogueResult(
        audio=audio,
        sample_rate=sample_rate,
        segment_durations=durations,
        cache_hits=[item.cache_hit for item in resolved],
        batches=batches,
        compute_seconds=compute_seconds,
        seeds=[item.seeds for item in resolved],
    )
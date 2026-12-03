"""Voice profiles, request building and chunked synthesis."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from irodori_tts.inference_runtime import SamplingRequest

from .audio import AudioClip, concat_clips, encode_audio
from .text import chunk_text


@dataclass
class VoiceProfile:
    name: str
    caption: str
    seed: int
    generation: dict
    model: dict
    preset_path: Path
    voice_id: str = "default"
    display_name: str = ""
    description: str = ""
    status: str = "adopted"
    preset_version: str = "0"
    reference_wav: Path | None = None
    chunk_chars: int = 0
    reference_min_chars: int = 0
    short_text_duration_scale: float | None = None


@dataclass
class SynthesisOutput:
    data: bytes
    content_type: str
    extension: str
    audio_format: str
    duration: float
    sample_rate: int
    seeds: list[int]
    chunks: int


def load_profile(path: Path, metadata: dict | None = None) -> VoiceProfile:
    payload = json.loads(path.read_text(encoding="utf-8"))
    meta = metadata or {}
    name = str(payload.get("name", payload.get("status", "voice")))
    reference_path: Path | None = None
    reference = payload.get("speaker_reference")
    if reference:
        candidate = Path(str(reference)).expanduser()
        if not candidate.is_absolute():
            candidate = path.parent / candidate
        if not candidate.is_file():
            raise RuntimeError(f"reference audio not found for {path}: {candidate}")
        reference_path = candidate.resolve()
    generation = dict(payload["generation"])
    return VoiceProfile(
        name=name,
        caption=str(payload["caption"]),
        seed=int(payload["seed"]),
        generation=generation,
        model=dict(payload.get("model", {})),
        preset_path=path,
        voice_id=str(meta.get("voice_id", payload.get("voice_id", "default"))),
        display_name=str(meta.get("display_name") or payload.get("display_name") or name),
        description=str(meta.get("description", payload.get("description", ""))),
        status=str(meta.get("status", payload.get("status", "adopted"))),
        preset_version=str(
            meta.get("preset_version", payload.get("preset_version", payload.get("version", "0")))
        ),
        reference_wav=reference_path,
        chunk_chars=int(generation.get("chunk_chars", 0) or 0),
        reference_min_chars=int(generation.get("reference_min_chars", 0) or 0),
        short_text_duration_scale=(
            float(generation["short_text_duration_scale"])
            if generation.get("short_text_duration_scale") is not None
            else None
        ),
    )


def compose_caption(profile: VoiceProfile, style: str | None) -> str:
    style_text = "" if style is None else str(style).strip()
    if not style_text:
        return profile.caption
    return f"{profile.caption} {style_text}"


def use_reference_for(profile: VoiceProfile, text: str) -> bool:
    """Short SFX/onomatopoeia keep their transients; long text uses the speaker reference."""
    if profile.reference_wav is None:
        return False
    return len(text.strip()) >= profile.reference_min_chars


def build_sampling_request(
    profile: VoiceProfile,
    text: str,
    caption: str,
    seed: int,
    *,
    use_reference: bool = True,
    duration_scale: float | None = None,
) -> SamplingRequest:
    gen = profile.generation
    reference = (
        str(profile.reference_wav)
        if use_reference and profile.reference_wav is not None
        else None
    )
    return SamplingRequest(
        text=text,
        caption=caption,
        ref_wav=reference,
        no_ref=reference is None,
        cfg_scale_speaker=float(gen.get("cfg_scale_speaker", 5.0)),
        num_steps=int(gen["num_steps"]),
        cfg_scale_text=float(gen["cfg_scale_text"]),
        cfg_scale_caption=float(gen["cfg_scale_caption"]),
        cfg_guidance_mode=str(gen["cfg_guidance_mode"]),
        cfg_min_t=float(gen["cfg_min_t"]),
        cfg_max_t=float(gen["cfg_max_t"]),
        duration_scale=float(gen["duration_scale"] if duration_scale is None else duration_scale),
        t_schedule_mode=str(gen["t_schedule_mode"]),
        trim_tail=bool(gen["trim_tail"]),
        seed=seed,
    )


def synthesize_audio(
    runtime, profile: VoiceProfile, text: str, style: str | None
) -> AudioClip:
    gen = profile.generation
    caption = compose_caption(profile, style)
    chunks = chunk_text(text, int(profile.chunk_chars or 120))
    if not chunks:
        raise ValueError("text is empty after normalization")
    use_reference = use_reference_for(profile, text)
    duration_scale = (
        profile.short_text_duration_scale
        if not use_reference and profile.short_text_duration_scale is not None
        else None
    )
    audios: list[torch.Tensor] = []
    seeds: list[int] = []
    sample_rate = 48000
    stride = int(gen.get("seed_stride", 0))
    for index, chunk in enumerate(chunks):
        result = runtime.synthesize(
            build_sampling_request(
                profile,
                chunk,
                caption,
                profile.seed + index * stride,
                use_reference=use_reference,
                duration_scale=duration_scale,
            )
        )
        audio = result.audio.detach().to(device="cpu", dtype=torch.float32)
        if audio.ndim == 1:
            audio = audio.unsqueeze(0)
        audios.append(audio)
        seeds.append(int(result.used_seed))
        sample_rate = int(result.sample_rate)
    merged = concat_clips(audios, 0.12, sample_rate)
    return AudioClip(
        audio=merged.squeeze(0).numpy().astype(np.float32, copy=False),
        sample_rate=sample_rate,
        seeds=seeds,
        chunks=len(chunks),
    )


def synthesize(
    runtime, profile: VoiceProfile, text: str, style: str | None, fmt: str
) -> SynthesisOutput:
    clip = synthesize_audio(runtime, profile, text, style)
    data, content_type, extension, audio_format = encode_audio(
        clip.audio, clip.sample_rate, fmt
    )
    return SynthesisOutput(
        data=data,
        content_type=content_type,
        extension=extension,
        audio_format=audio_format,
        duration=float(len(clip.audio) / clip.sample_rate),
        sample_rate=clip.sample_rate,
        seeds=clip.seeds,
        chunks=clip.chunks,
    )


__all__ = [
    "AudioClip",
    "SynthesisOutput",
    "VoiceProfile",
    "build_sampling_request",
    "chunk_text",
    "compose_caption",
    "load_profile",
    "synthesize",
    "synthesize_audio",
    "use_reference_for",
]
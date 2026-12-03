"""PCM helpers and audio encoding (WAV / Ogg Opus / MP3)."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

FFMPEG_FALLBACK = r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"


def _no_window_kwargs() -> dict:
    """Prevent a console window when spawning ffmpeg from a GUI process."""
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        "startupinfo": startupinfo,
    }


@dataclass
class AudioClip:
    """Decoded PCM for one text segment (mono, float32)."""

    audio: np.ndarray
    sample_rate: int
    seeds: list[int]
    chunks: int


def concat_clips(audios: list[torch.Tensor], pause_seconds: float, sample_rate: int) -> torch.Tensor:
    silence = torch.zeros((1, int(sample_rate * pause_seconds)), dtype=torch.float32)
    parts: list[torch.Tensor] = []
    for index, audio in enumerate(audios):
        if index:
            parts.append(silence)
        parts.append(audio)
    return torch.cat(parts, dim=1)


def _wav_bytes(audio: np.ndarray, sr: int) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, audio, sr, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def _chocolatey_ffmpeg() -> str | None:
    root = Path(os.environ.get("ChocolateyInstall", r"C:\ProgramData\chocolatey")) / "lib" / "ffmpeg"
    for candidate in root.glob("tools/*/bin/ffmpeg.exe"):
        if candidate.is_file():
            return str(candidate)
    return None


def _ffmpeg_binary() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        candidate = Path(found)
        # Chocolatey's bin/ffmpeg.exe is a shim; prefer the real executable so
        # CREATE_NO_WINDOW is applied to the process that actually runs.
        if candidate.parent.parent.name.lower() == "chocolatey":
            real = _chocolatey_ffmpeg()
            if real is not None:
                return real
        return found
    real = _chocolatey_ffmpeg()
    if real is not None:
        return real
    return FFMPEG_FALLBACK if Path(FFMPEG_FALLBACK).is_file() else None


def _ffmpeg_encode(
    audio: np.ndarray,
    sr: int,
    *,
    suffix: str,
    codec_args: list[str],
) -> bytes | None:
    ffmpeg = _ffmpeg_binary()
    if ffmpeg is None:
        return None
    try:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "speech.wav"
            target = Path(directory) / f"speech{suffix}"
            sf.write(source, audio, sr, format="WAV", subtype="PCM_16")
            subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                 "-i", str(source), *codec_args, str(target)],
                check=True,
                capture_output=True,
                **_no_window_kwargs(),
            )
            return target.read_bytes()
    except Exception:  # noqa: BLE001
        return None


def _opus_bytes(audio: np.ndarray, sr: int, bitrate: str) -> bytes | None:
    return _ffmpeg_encode(
        audio, sr,
        suffix=".ogg",
        codec_args=["-c:a", "libopus", "-b:a", bitrate, "-f", "ogg"],
    )


def _mp3_bytes(audio: np.ndarray, sr: int, bitrate: str) -> bytes | None:
    return _ffmpeg_encode(
        audio, sr,
        suffix=".mp3",
        codec_args=["-c:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3"],
    )


def _encode(audio: np.ndarray, sr: int, fmt: str) -> tuple[bytes, str, str, str]:
    if fmt in {"opus", "ogg"}:
        data = _opus_bytes(audio, sr, "64k")
        if data is not None:
            return data, "audio/ogg", ".ogg", "ogg/opus"
        try:
            buffer = io.BytesIO()
            sf.write(buffer, audio, sr, format="OGG", subtype="OPUS")
            return buffer.getvalue(), "audio/ogg", ".ogg", "ogg/opus"
        except Exception:  # noqa: BLE001
            pass
    if fmt == "mp3":
        data = _mp3_bytes(audio, sr, "96k")
        if data is not None:
            return data, "audio/mpeg", ".mp3", "mp3"
    return _wav_bytes(audio, sr), "audio/wav", ".wav", "wav/pcm16"


def encode_audio(audio: np.ndarray, sr: int, fmt: str) -> tuple[bytes, str, str, str]:
    """Return ``(bytes, content_type, extension, audio_format)`` for ``fmt``."""
    return _encode(audio, sr, fmt)
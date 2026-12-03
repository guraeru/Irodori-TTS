"""Segment-level cache for dialogue synthesis.

Keys are content-addressed (preset fingerprint + voice + style + text), so a
re-request or a restart can reuse the exact same PCM without running the model.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class CachedSegment:
    audio: np.ndarray
    sample_rate: int


def profile_fingerprint(profile) -> str:
    payload = {
        "preset": str(profile.preset_path),
        "preset_version": profile.preset_version,
        "caption": profile.caption,
        "seed": profile.seed,
        "generation": profile.generation,
        "chunk_chars": profile.chunk_chars,
        "model": profile.model,
        "reference": None,
    }
    if profile.reference_wav is not None:
        stat = profile.reference_wav.stat()
        payload["reference"] = {
            "name": profile.reference_wav.name,
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
        }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def segment_cache_key(fingerprint: str, voice_id: str, text: str, style: str | None) -> str:
    material = f"{fingerprint}\n{voice_id}\n{style or ''}\n{text}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class TTSCache:
    def __init__(
        self,
        directory: Path,
        *,
        enabled: bool = True,
        max_items: int = 512,
        logger=None,
    ) -> None:
        self._directory = directory
        self._enabled = bool(enabled)
        self._max_items = max(1, int(max_items))
        self._logger = logger
        self._memory: OrderedDict[str, CachedSegment] = OrderedDict()
        self._lock = threading.Lock()
        if self._enabled:
            self._directory.mkdir(parents=True, exist_ok=True)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def get(self, key: str) -> CachedSegment | None:
        with self._lock:
            clip = self._memory.get(key)
            if clip is not None:
                self._memory.move_to_end(key)
                return clip
        if not self._enabled:
            return None
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            with np.load(path) as data:
                audio = data["audio"].astype(np.float32) / 32768.0
                sample_rate = int(data["sample_rate"])
        except Exception:  # noqa: BLE001
            return None
        clip = CachedSegment(audio=audio, sample_rate=sample_rate)
        self._remember(key, clip)
        return clip

    def put(self, key: str, audio: np.ndarray, sample_rate: int) -> None:
        if not self._enabled:
            return
        clip = CachedSegment(audio=np.asarray(audio, dtype=np.float32).copy(), sample_rate=int(sample_rate))
        self._remember(key, clip)
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            pcm = np.clip(clip.audio, -1.0, 1.0) * 32767.0
            with tempfile.NamedTemporaryFile(
                dir=str(path.parent), suffix=".npz", delete=False
            ) as handle:
                np.savez_compressed(
                    handle,
                    audio=pcm.astype(np.int16),
                    sample_rate=np.int32(clip.sample_rate),
                )
                temporary = Path(handle.name)
            os.replace(temporary, path)
        except Exception as exc:  # noqa: BLE001
            if self._logger is not None:
                self._logger.warning("tts cache write failed: %s", exc)

    def _remember(self, key: str, clip: CachedSegment) -> None:
        with self._lock:
            self._memory[key] = clip
            self._memory.move_to_end(key)
            while len(self._memory) > self._max_items:
                self._memory.popitem(last=False)

    def _path(self, key: str) -> Path:
        return self._directory / key[:2] / f"{key}.npz"
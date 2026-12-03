"""Data-driven voice registry for the bridge.

``voices/registry.json`` is the single source of truth for which characters the
bridge may serve. Each entry points at a preset JSON that stores the model,
caption, seed and generation parameters, so adding a character never requires a
code change: add a preset file and a registry entry with ``status: adopted``.

Candidate entries (``status`` other than ``adopted``) are ignored by the API.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .voice import VoiceProfile, load_profile

VOICE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
ADOPTED = "adopted"


class RegistryError(RuntimeError):
    """Raised when the voice registry itself is invalid."""


@dataclass(frozen=True)
class VoiceEntry:
    voice_id: str
    display_name: str
    description: str
    status: str
    preset_version: str
    preset_path: Path | None
    adopted_at: str | None = None
    profile: VoiceProfile | None = None
    tag: str | None = None

    @property
    def is_adopted(self) -> bool:
        return self.status == ADOPTED and self.profile is not None

    @property
    def header_tag(self) -> str:
        """Legacy ``X-Voice`` value; keeps the historical tag when configured."""
        return self.tag or self.voice_id

    def summary(self, default_voice_id: str) -> dict:
        return {
            "voice_id": self.voice_id,
            "display_name": self.display_name,
            "description": self.description,
            "status": self.status,
            "preset_version": self.preset_version,
            "is_default": self.voice_id == default_voice_id,
        }


class VoiceRegistry:
    def __init__(self, entries: list[VoiceEntry], default_voice_id: str, source: Path | None):
        self._entries = {entry.voice_id: entry for entry in entries}
        self.default_voice_id = default_voice_id
        self.source = source

    @property
    def entries(self) -> list[VoiceEntry]:
        return list(self._entries.values())

    def adopted(self) -> list[VoiceEntry]:
        return [entry for entry in self._entries.values() if entry.is_adopted]

    def get(self, voice_id: str) -> VoiceEntry | None:
        return self._entries.get(voice_id)

    def require_adopted(self, voice_id: str) -> VoiceEntry:
        entry = self._entries.get(voice_id)
        if entry is None:
            raise KeyError(voice_id)
        if not entry.is_adopted:
            raise RegistryError(f"voice_id '{voice_id}' is not adopted")
        return entry

    @property
    def default_entry(self) -> VoiceEntry:
        entry = self._entries.get(self.default_voice_id)
        if entry is None or not entry.is_adopted:
            raise RegistryError(
                f"default_voice_id '{self.default_voice_id}' is missing or not adopted"
            )
        return entry


def _resolve(path_text: str, base: Path) -> Path:
    path = Path(path_text).expanduser()
    return path if path.is_absolute() else base / path


def _load_entry(raw: dict, base: Path) -> VoiceEntry:
    voice_id = str(raw.get("voice_id", "")).strip()
    if not VOICE_ID_RE.match(voice_id):
        raise RegistryError(f"invalid voice_id: {voice_id!r}")
    status = str(raw.get("status", "candidate")).strip().lower()
    preset_text = raw.get("preset")
    preset_path = _resolve(str(preset_text), base) if preset_text else None
    profile = None
    if status == ADOPTED:
        if preset_path is None or not preset_path.is_file():
            raise RegistryError(f"adopted voice '{voice_id}' has no readable preset: {preset_path}")
        profile = load_profile(
            preset_path,
            metadata={
                "voice_id": voice_id,
                "display_name": str(raw.get("display_name") or voice_id),
                "description": str(raw.get("description", "")),
                "status": status,
                "preset_version": str(raw.get("preset_version", "0")),
            },
        )
    return VoiceEntry(
        voice_id=voice_id,
        display_name=str(raw.get("display_name") or voice_id),
        description=str(raw.get("description", "")),
        status=status,
        preset_version=str(raw.get("preset_version", "0")),
        preset_path=preset_path,
        adopted_at=raw.get("adopted_at"),
        profile=profile,
        tag=raw.get("tag"),
    )


def load_registry(path: Path) -> VoiceRegistry:
    payload = json.loads(path.read_text(encoding="utf-8"))
    raw_voices = payload.get("voices")
    if not isinstance(raw_voices, list) or not raw_voices:
        raise RegistryError(f"{path} has no voices")
    base = path.resolve().parent.parent
    entries = [_load_entry(raw, base) for raw in raw_voices]
    seen: set[str] = set()
    for entry in entries:
        if entry.voice_id in seen:
            raise RegistryError(f"duplicate voice_id: {entry.voice_id}")
        seen.add(entry.voice_id)
    default_voice_id = str(payload.get("default_voice_id", "")).strip()
    registry = VoiceRegistry(entries, default_voice_id, path)
    registry.default_entry  # validate default is adopted
    return registry


def single_voice_registry(
    preset_path: Path,
    voice_id: str = "koishi",
    display_name: str = "古明地こいし",
) -> VoiceRegistry:
    """Fallback used when ``voices/registry.json`` does not exist (legacy setups)."""
    profile = load_profile(
        preset_path,
        metadata={
            "voice_id": voice_id,
            "display_name": display_name,
            "description": "Legacy single-voice preset (registry.json is missing).",
            "status": ADOPTED,
            "preset_version": "legacy",
        },
    )
    entry = VoiceEntry(
        voice_id=voice_id,
        display_name=display_name,
        description="Legacy single-voice preset (registry.json is missing).",
        status=ADOPTED,
        preset_version="legacy",
        preset_path=preset_path,
        profile=profile,
    )
    return VoiceRegistry([entry], voice_id, None)
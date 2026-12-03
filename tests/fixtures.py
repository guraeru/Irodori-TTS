"""Shared fixtures for bridge API tests (kept out of ``test_*.py`` discovery)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from bridge.registry import VoiceEntry, VoiceRegistry
from bridge.voice import load_profile


def write_preset(path: Path, caption: str, seed: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "name": f"voice {seed}",
                "caption": caption,
                "seed": seed,
                "generation": {
                    "model_precision": "fp32",
                    "codec_precision": "fp32",
                    "num_steps": 40,
                    "t_schedule_mode": "linear",
                    "cfg_guidance_mode": "independent",
                    "cfg_scale_text": 3.0,
                    "cfg_scale_caption": 3.0,
                    "cfg_min_t": 0.5,
                    "cfg_max_t": 1.0,
                    "duration_scale": 1.0,
                    "trim_tail": True,
                },
                "model": {"hf_checkpoint": "repo/x", "codec_repo": "repo/c"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


def make_entry(voice_id: str, preset: Path, tag: str | None = None) -> VoiceEntry:
    profile = load_profile(
        preset,
        metadata={
            "voice_id": voice_id,
            "display_name": voice_id.upper(),
            "description": f"{voice_id} description",
            "status": "adopted",
            "preset_version": "1.0.0",
        },
    )
    return VoiceEntry(
        voice_id=voice_id,
        display_name=voice_id.upper(),
        description=f"{voice_id} description",
        status="adopted",
        preset_version="1.0.0",
        preset_path=preset,
        profile=profile,
        tag=tag,
    )


def make_registry() -> tuple[VoiceRegistry, VoiceEntry]:
    """Two adopted voices (a=default, b) plus one candidate (c)."""
    directory = Path(tempfile.mkdtemp())
    entry_a = make_entry("a", write_preset(directory / "a" / "preset.json", "caption a", 101), "a-tag")
    entry_b = make_entry("b", write_preset(directory / "b" / "preset.json", "caption b", 202))
    entry_c = VoiceEntry(
        voice_id="c",
        display_name="C",
        description="candidate",
        status="candidate",
        preset_version="0.1.0",
        preset_path=None,
    )
    registry = VoiceRegistry([entry_a, entry_b, entry_c], "a", None)
    return registry, entry_a


class FakePool:
    def __init__(self, runtime: object | None, state: str = "ready") -> None:
        self.runtime = runtime
        self.state = state
        self.load_requests: list[str] = []

    def get(self, key):
        return self.runtime if self.state == "ready" else None

    def status(self, key):
        return self.state, None

    def request_load(self, key, label: str = "") -> None:
        self.load_requests.append(label)
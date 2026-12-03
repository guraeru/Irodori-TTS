"""Tests for the data-driven voice registry."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from bridge.config import REPO_ROOT
from bridge.registry import RegistryError, load_registry, single_voice_registry
from bridge.voice import load_profile

REGISTRY_PATH = REPO_ROOT / "voices" / "registry.json"
KOISHI_PRESET = REPO_ROOT / "voices" / "koishi" / "preset.json"
N4_PRESET = REPO_ROOT / "voices" / "koishi_candidate_n4" / "preset.json"


def _write(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _preset(caption: str = "test caption", seed: int = 111) -> dict:
    return {
        "name": "test voice",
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
        "model": {"hf_checkpoint": "repo/checkpoint", "codec_repo": "repo/codec"},
    }


class ProductionRegistryTest(unittest.TestCase):
    def test_default_is_koishi_and_marisa_is_adopted(self) -> None:
        registry = load_registry(REGISTRY_PATH)
        self.assertEqual(registry.default_voice_id, "koishi")
        self.assertEqual(
            [entry.voice_id for entry in registry.adopted()], ["koishi", "marisa"]
        )
        marisa = registry.require_adopted("marisa")
        self.assertEqual(marisa.display_name, "霧雨魔理沙")
        self.assertEqual(marisa.header_tag, "marisa")
        self.assertIsNotNone(marisa.profile)

    def test_marisa_profile_matches_preset_and_has_reference(self) -> None:
        registry = load_registry(REGISTRY_PATH)
        entry = registry.require_adopted("marisa")
        assert entry.profile is not None
        payload = json.loads(entry.preset_path.read_text(encoding="utf-8"))
        self.assertEqual(entry.profile.caption, payload["caption"])
        self.assertEqual(entry.profile.seed, payload["seed"])
        self.assertEqual(entry.profile.generation.get("seed_stride"), 0)
        self.assertEqual(entry.profile.chunk_chars, 90)
        self.assertEqual(entry.profile.reference_min_chars, 30)
        self.assertEqual(entry.profile.short_text_duration_scale, 1.0)
        self.assertEqual(entry.preset_version, "1.0.2")
        self.assertIsNotNone(entry.profile.reference_wav)
        assert entry.profile.reference_wav is not None
        self.assertTrue(entry.profile.reference_wav.is_file())
        self.assertEqual(entry.profile.reference_wav.name, "marisa_line1_ref.wav")

    def test_koishi_profile_matches_preset_file(self) -> None:
        registry = load_registry(REGISTRY_PATH)
        entry = registry.default_entry
        payload = json.loads(entry.preset_path.read_text(encoding="utf-8"))
        assert entry.profile is not None
        self.assertEqual(entry.preset_version, "1.2.1")
        self.assertEqual(entry.profile.caption, payload["caption"])
        self.assertEqual(entry.profile.seed, payload["seed"])
        self.assertEqual(entry.profile.generation, payload["generation"])
        self.assertEqual(entry.profile.model, payload["model"])
        self.assertEqual(entry.profile.preset_path, KOISHI_PRESET)
        self.assertEqual(entry.header_tag, "koishi-n4")
        self.assertTrue(entry.is_adopted)
        self.assertIsNotNone(entry.profile.reference_wav)
        assert entry.profile.reference_wav is not None
        self.assertTrue(entry.profile.reference_wav.is_file())
        self.assertEqual(entry.profile.reference_wav.name, "koishi_ideal_mid8.wav")
        self.assertEqual(entry.profile.generation.get("seed_stride", 0), 0)
        self.assertEqual(entry.profile.generation.get("duration_scale"), 0.9)
        self.assertEqual(entry.profile.chunk_chars, 90)
        self.assertEqual(entry.profile.reference_min_chars, 30)
        self.assertEqual(entry.profile.short_text_duration_scale, 1.0)

    def test_legacy_n4_reference_metadata_is_not_conditioning(self) -> None:
        # The N4 preset has ``reference_wav`` for documentation only. It must not
        # silently enable speaker conditioning; only ``speaker_reference`` does.
        legacy = load_profile(N4_PRESET)
        self.assertIsNone(legacy.reference_wav)

    def test_default_voice_id_resolves_to_koishi_preset(self) -> None:
        registry = load_registry(REGISTRY_PATH)
        entry = registry.default_entry
        self.assertEqual(entry.voice_id, "koishi")
        assert entry.profile is not None
        self.assertEqual(entry.profile.preset_path.name, "preset.json")


class RegistryValidationTest(unittest.TestCase):
    def _registry(self, voices: list[dict], default: str = "a") -> Path:
        directory = Path(tempfile.mkdtemp())
        _write(directory / "voices" / "a" / "preset.json", _preset("caption a", 101))
        _write(directory / "voices" / "b" / "preset.json", _preset("caption b", 202))
        return _write(
            directory / "voices" / "registry.json",
            {"default_voice_id": default, "voices": voices},
        )

    def test_duplicate_voice_id_is_rejected(self) -> None:
        path = self._registry(
            [
                {"voice_id": "a", "status": "adopted", "preset": "voices/a/preset.json"},
                {"voice_id": "a", "status": "candidate"},
            ]
        )
        with self.assertRaises(RegistryError):
            load_registry(path)

    def test_invalid_voice_id_is_rejected(self) -> None:
        path = self._registry([{"voice_id": "Bad ID!", "status": "candidate"}])
        with self.assertRaises(RegistryError):
            load_registry(path)

    def test_adopted_voice_without_preset_is_rejected(self) -> None:
        path = self._registry([{"voice_id": "a", "status": "adopted"}])
        with self.assertRaises(RegistryError):
            load_registry(path)

    def test_default_must_be_adopted(self) -> None:
        path = self._registry(
            [
                {"voice_id": "a", "status": "candidate"},
                {"voice_id": "b", "status": "adopted", "preset": "voices/b/preset.json"},
            ],
            default="a",
        )
        with self.assertRaises(RegistryError):
            load_registry(path)

    def test_candidate_entries_do_not_need_a_preset(self) -> None:
        path = self._registry(
            [
                {"voice_id": "a", "status": "adopted", "preset": "voices/a/preset.json"},
                {"voice_id": "b", "status": "candidate", "campaign": "voices/b/presets.json"},
            ]
        )
        registry = load_registry(path)
        self.assertEqual([entry.voice_id for entry in registry.adopted()], ["a"])
        self.assertEqual(registry.default_voice_id, "a")

    def test_single_voice_fallback(self) -> None:
        registry = single_voice_registry(KOISHI_PRESET)
        self.assertEqual(registry.default_voice_id, "koishi")
        entry = registry.default_entry
        assert entry.profile is not None
        self.assertEqual(entry.profile.preset_version, "legacy")
        self.assertEqual([item.voice_id for item in registry.adopted()], ["koishi"])


if __name__ == "__main__":
    unittest.main()
"""Synthesis tests: the koishi seed behaviour must stay unchanged."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf
import torch

from bridge.voice import VoiceProfile, load_profile, synthesize


class FakeRuntime:
    def __init__(self) -> None:
        self.requests: list = []

    def synthesize(self, request):
        self.requests.append(request)
        return SimpleNamespace(
            audio=torch.zeros(1, 4800), sample_rate=48000, used_seed=request.seed
        )


def _profile(**overrides) -> VoiceProfile:
    generation = {
        "model_precision": "fp32",
        "codec_precision": "fp32",
        "num_steps": 40,
        "t_schedule_mode": "linear",
        "cfg_guidance_mode": "independent",
        "cfg_scale_text": 3.0,
        "cfg_scale_caption": 3.5,
        "cfg_min_t": 0.5,
        "cfg_max_t": 1.0,
        "duration_scale": 1.0,
        "trim_tail": True,
    }
    generation.update(overrides)
    return VoiceProfile(
        name="koishi",
        caption="base caption",
        seed=20261130,
        generation=generation,
        model={},
        preset_path=Path("preset.json"),
    )


def _long_text() -> str:
    return "あ" * 70 + "。" + "い" * 70 + "。" + "う" * 70 + "。"


class SynthesisSeedTest(unittest.TestCase):
    def test_missing_seed_stride_keeps_a_single_seed(self) -> None:
        runtime = FakeRuntime()
        profile = _profile()
        output = synthesize(runtime, profile, _long_text(), None, "wav")
        self.assertGreaterEqual(len(runtime.requests), 3)
        self.assertTrue(all(request.seed == profile.seed for request in runtime.requests))
        self.assertEqual(output.seeds, [profile.seed] * len(runtime.requests))
        self.assertEqual(output.content_type, "audio/wav")
        self.assertEqual(output.extension, ".wav")

    def test_seed_stride_offsets_each_chunk(self) -> None:
        runtime = FakeRuntime()
        profile = _profile(seed_stride=1)
        synthesize(runtime, profile, _long_text(), None, "wav")
        seeds = [request.seed for request in runtime.requests]
        self.assertEqual(seeds, list(range(profile.seed, profile.seed + len(seeds))))

    def test_style_is_appended_to_caption(self) -> None:
        runtime = FakeRuntime()
        synthesize(runtime, _profile(), _long_text(), "明るく元気に", "wav")
        self.assertEqual(runtime.requests[0].caption, "base caption 明るく元気に")

    def test_empty_text_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            synthesize(FakeRuntime(), _profile(), "   ", None, "wav")


class ReferenceConditioningTest(unittest.TestCase):
    def test_profile_with_reference_enables_speaker_conditioning(self) -> None:
        directory = Path(tempfile.mkdtemp())
        reference = directory / "ref.wav"
        sf.write(reference, np.zeros(4800, dtype=np.float32), 48000)
        preset = directory / "preset.json"
        preset.write_text(
            json.dumps(
                {
                    "name": "reference voice",
                    "caption": "caption",
                    "seed": 123,
                    "generation": _profile().generation,
                    "model": {},
                    "speaker_reference": "ref.wav",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        profile = load_profile(preset)
        self.assertEqual(profile.reference_wav, reference.resolve())

        runtime = FakeRuntime()
        synthesize(runtime, profile, "短い文。", None, "wav")
        request = runtime.requests[0]
        self.assertEqual(request.ref_wav, str(reference.resolve()))
        self.assertFalse(request.no_ref)
        self.assertEqual(request.cfg_scale_speaker, 5.0)

    def test_profile_without_reference_keeps_no_ref(self) -> None:
        runtime = FakeRuntime()
        synthesize(runtime, _profile(), "短い文。", None, "wav")
        self.assertIsNone(runtime.requests[0].ref_wav)
        self.assertTrue(runtime.requests[0].no_ref)

    def test_short_text_skips_reference_and_uses_short_duration(self) -> None:
        profile = _profile()
        profile.reference_wav = Path("ref.wav")
        profile.reference_min_chars = 10
        profile.short_text_duration_scale = 1.0
        profile.generation["duration_scale"] = 0.9

        runtime = FakeRuntime()
        synthesize(runtime, profile, "ちゅっ", None, "wav")
        short = runtime.requests[0]
        self.assertIsNone(short.ref_wav)
        self.assertTrue(short.no_ref)
        self.assertEqual(short.duration_scale, 1.0)

        runtime = FakeRuntime()
        synthesize(runtime, profile, "これは十分に長い文章です。", None, "wav")
        long = runtime.requests[0]
        self.assertEqual(long.ref_wav, "ref.wav")
        self.assertFalse(long.no_ref)
        self.assertEqual(long.duration_scale, 0.9)

    def test_ogg_format_returns_opus_container(self) -> None:
        output = synthesize(FakeRuntime(), _profile(), "短い文。", None, "ogg")
        self.assertEqual(output.content_type, "audio/ogg")
        self.assertEqual(output.extension, ".ogg")
        self.assertTrue(output.data)

    def test_profile_chunk_chars_splits_long_text(self) -> None:
        profile = _profile()
        profile.chunk_chars = 60
        runtime = FakeRuntime()
        synthesize(runtime, profile, _long_text(), None, "wav")
        self.assertGreaterEqual(len(runtime.requests), 6)
        self.assertTrue(all(len(request.text) <= 60 for request in runtime.requests))


if __name__ == "__main__":
    unittest.main()
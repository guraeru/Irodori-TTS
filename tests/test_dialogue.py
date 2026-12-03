"""Dialogue batching, ordering and cache tests."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

from bridge.dialogue import DialogueSegment, synthesize_dialogue
from bridge.registry import VoiceRegistry
from bridge.tts_cache import CachedSegment, profile_fingerprint, segment_cache_key
from tests.fixtures import make_entry, write_preset


class FakeRuntime:
    def __init__(self, samples: int = 480, sample_rate: int = 100) -> None:
        self.calls: list[list[str]] = []
        self.seeds: list[int] = []
        self.captions: list[str] = []
        self.samples = samples
        self.sample_rate = sample_rate

    def synthesize_batch(self, requests):
        self.calls.append([request.text for request in requests])
        for request in requests:
            self.seeds.append(request.seed)
            self.captions.append(request.caption or "")
        return [
            SimpleNamespace(
                audio=torch.full((1, self.samples), 0.1, dtype=torch.float32),
                sample_rate=self.sample_rate,
                used_seed=request.seed,
            )
            for request in requests
        ]


class FakeCache:
    def __init__(self) -> None:
        self.data: dict[str, CachedSegment] = {}
        self.puts: list[str] = []

    def get(self, key: str) -> CachedSegment | None:
        return self.data.get(key)

    def put(self, key: str, audio: np.ndarray, sample_rate: int) -> None:
        self.puts.append(key)
        self.data[key] = CachedSegment(np.asarray(audio, dtype=np.float32).copy(), sample_rate)


class _Logger:
    def info(self, *args, **kwargs) -> None:
        pass

    def warning(self, *args, **kwargs) -> None:
        pass

    def exception(self, *args, **kwargs) -> None:
        pass


class DialogueSynthesisTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = Path(tempfile.mkdtemp())
        self.entry_a = make_entry(
            "a", write_preset(directory / "a" / "preset.json", "caption a", 101)
        )
        self.entry_b = make_entry(
            "b", write_preset(directory / "b" / "preset.json", "caption b", 202)
        )
        self.registry = VoiceRegistry([self.entry_a, self.entry_b], "a", None)
        self.runtime = FakeRuntime()
        self.cache = FakeCache()

    def _run(self, segments, gap_ms: int = 250, batch_size: int = 4):
        return synthesize_dialogue(
            lambda voice_id: self.runtime,
            self.registry,
            segments,
            gap_ms=gap_ms,
            cache=self.cache,
            batch_size=batch_size,
            logger=_Logger(),
        )

    def test_groups_by_voice_and_restores_order(self) -> None:
        result = self._run(
            [
                DialogueSegment(text="one", voice_id="a"),
                DialogueSegment(text="two", voice_id="b", gap_after_ms=500),
                DialogueSegment(text="three", voice_id="a"),
            ]
        )
        self.assertEqual(result.segment_durations, [4.8, 4.8, 4.8])
        self.assertEqual(len(result.audio), 480 * 3 + 25 + 50)
        self.assertEqual(result.batches, 2)
        self.assertEqual(result.cache_hits, [False, False, False])
        self.assertEqual(self.runtime.calls, [["one", "three"], ["two"]])

    def test_cache_hit_skips_synthesis(self) -> None:
        key = segment_cache_key(profile_fingerprint(self.entry_a.profile), "a", "three", None)
        self.cache.data[key] = CachedSegment(np.full(480, 0.5, dtype=np.float32), 100)

        result = self._run(
            [
                DialogueSegment(text="one", voice_id="a"),
                DialogueSegment(text="two", voice_id="b"),
                DialogueSegment(text="three", voice_id="a"),
            ]
        )
        self.assertEqual(result.cache_hits, [False, False, True])
        self.assertEqual(self.runtime.calls, [["one"], ["two"]])
        self.assertEqual(len(result.audio), 480 * 3 + 25 + 25)

    def test_style_creates_separate_batches(self) -> None:
        result = self._run(
            [
                DialogueSegment(text="one", voice_id="a"),
                DialogueSegment(text="two", voice_id="a", style="明るく"),
            ],
            gap_ms=0,
        )
        self.assertEqual(result.batches, 2)
        self.assertEqual(self.runtime.calls, [["one"], ["two"]])
        self.assertEqual(len(set(self.runtime.captions)), 2)

    def test_seed_stride_applies_per_chunk(self) -> None:
        generation = dict(self.entry_a.profile.generation)
        generation["seed_stride"] = 1
        profile = replace(self.entry_a.profile, generation=generation)
        registry = VoiceRegistry([replace(self.entry_a, profile=profile), self.entry_b], "a", None)

        result = synthesize_dialogue(
            lambda voice_id: self.runtime,
            registry,
            [DialogueSegment(text="あ" * 130, voice_id="a")],
            gap_ms=0,
            cache=self.cache,
            batch_size=4,
            logger=_Logger(),
        )
        self.assertEqual(self.runtime.seeds, [101, 102])
        self.assertEqual(len(result.segment_durations), 1)

    def test_unknown_voice_and_empty_text_are_rejected(self) -> None:
        with self.assertRaises(LookupError):
            self._run([DialogueSegment(text="x", voice_id="missing")])
        with self.assertRaises(ValueError):
            self._run([DialogueSegment(text="   ", voice_id="a")])


if __name__ == "__main__":
    unittest.main()
"""API tests for POST /tts/batch (dialogue)."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np
import torch
from fastapi.testclient import TestClient

from bridge import server, state
from bridge.tts_cache import CachedSegment
from tests.fixtures import FakePool, make_registry


class FakeDialogueCache:
    def __init__(self) -> None:
        self.data: dict[str, CachedSegment] = {}

    def get(self, key: str) -> CachedSegment | None:
        return self.data.get(key)

    def put(self, key: str, audio: np.ndarray, sample_rate: int) -> None:
        self.data[key] = CachedSegment(np.asarray(audio, dtype=np.float32).copy(), sample_rate)


class FakeBatchRuntime:
    def synthesize_batch(self, requests):
        return [
            SimpleNamespace(
                audio=torch.zeros((1, 480), dtype=torch.float32),
                sample_rate=48000,
                used_seed=request.seed,
            )
            for request in requests
        ]


class DialogueApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, cls.entry_a = make_registry()

    def setUp(self) -> None:
        self.pool = FakePool(FakeBatchRuntime())
        self.patches = [
            mock.patch.object(state, "REGISTRY", self.registry),
            mock.patch.object(state, "DEFAULT_ENTRY", self.entry_a),
            mock.patch.object(state, "RUNTIME_KEYS", {"a": "key-a", "b": "key-b"}),
            mock.patch.object(state, "RUNTIMES", self.pool),
            mock.patch.object(state, "CACHE", FakeDialogueCache()),
        ]
        for patch in self.patches:
            patch.start()
        self.client = TestClient(server.app)
        self.auth = {"Authorization": f"Bearer {state.CONFIG.api_key}"}

    def tearDown(self) -> None:
        for patch in reversed(self.patches):
            patch.stop()
        self.client.close()

    def test_batch_groups_by_voice_and_hits_cache(self) -> None:
        payload = {
            "segments": [
                {"text": "one", "voice_id": "a"},
                {"text": "two", "voice_id": "b"},
            ],
            "gap_ms": 0,
            "format": "wav",
        }
        first = self.client.post("/tts/batch", headers=self.auth, json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers["Content-Type"], "audio/wav")
        self.assertEqual(first.headers["X-Segments"], "2")
        self.assertEqual(first.headers["X-Voice-Ids"], "a,b")
        self.assertEqual(first.headers["X-Batches"], "2")
        self.assertEqual(first.headers["X-Cache"], "hits=0,misses=2")
        self.assertEqual(first.headers["X-Segment-Cache"], "MM")
        self.assertEqual(first.headers["X-Segment-Durations"], "0.010,0.010")

        second = self.client.post("/tts/batch", headers=self.auth, json=payload)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.headers["X-Cache"], "hits=2,misses=0")
        self.assertEqual(second.headers["X-Segment-Cache"], "HH")
        self.assertEqual(second.headers["X-Batches"], "0")

    def test_batch_rejects_unknown_voice(self) -> None:
        response = self.client.post(
            "/tts/batch",
            headers=self.auth,
            json={"segments": [{"text": "x", "voice_id": "nope"}]},
        )
        self.assertEqual(response.status_code, 404)
        self.assertIn("unknown voice_id", response.json()["detail"])

    def test_batch_rejects_empty_segments(self) -> None:
        response = self.client.post("/tts/batch", headers=self.auth, json={"segments": []})
        self.assertEqual(response.status_code, 400)

    def test_batch_rejects_too_many_segments(self) -> None:
        payload = {"segments": [{"text": "one"}, {"text": "two"}]}
        with mock.patch.object(state.CONFIG, "dialogue_max_segments", 1):
            response = self.client.post("/tts/batch", headers=self.auth, json=payload)
        self.assertEqual(response.status_code, 413)

    def test_batch_loading_runtime_returns_503(self) -> None:
        pool = FakePool(None, state="loading")
        with mock.patch.object(state, "RUNTIMES", pool):
            response = self.client.post(
                "/tts/batch",
                headers=self.auth,
                json={"segments": [{"text": "x", "voice_id": "a"}]},
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("loading", response.json()["detail"])
        self.assertEqual(pool.load_requests, ["a"])


if __name__ == "__main__":
    unittest.main()
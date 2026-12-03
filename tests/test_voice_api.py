"""API tests for voice selection (default, switching, rejection, concurrency)."""

from __future__ import annotations

import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from fastapi.testclient import TestClient

from bridge import api_tts, server, state
from bridge.voice import SynthesisOutput
from tests.fixtures import FakePool, make_registry


class VoiceApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, cls.entry_a = make_registry()

    def setUp(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

        def fake_synthesize(runtime, profile, text, style, fmt):
            self.calls.append((profile.voice_id, text, fmt))
            time.sleep(0.02)
            return SynthesisOutput(
                data=f"voice={profile.voice_id}".encode(),
                content_type="audio/ogg",
                extension=".ogg",
                audio_format="ogg/opus",
                duration=1.25,
                sample_rate=48000,
                seeds=[profile.seed],
                chunks=1,
            )

        self.pool = FakePool(object())
        self.patches = [
            mock.patch.object(state, "REGISTRY", self.registry),
            mock.patch.object(state, "DEFAULT_ENTRY", self.entry_a),
            mock.patch.object(state, "RUNTIME_KEYS", {"a": "key-a", "b": "key-b"}),
            mock.patch.object(state, "RUNTIMES", self.pool),
            mock.patch.object(api_tts, "synthesize", fake_synthesize),
        ]
        for patch in self.patches:
            patch.start()
        self.client = TestClient(server.app)
        self.auth = {"Authorization": f"Bearer {state.CONFIG.api_key}"}

    def tearDown(self) -> None:
        for patch in reversed(self.patches):
            patch.stop()
        self.client.close()

    def test_requires_bearer_token_for_other_clients(self) -> None:
        self.assertEqual(self.client.get("/voices").status_code, 401)
        self.assertEqual(self.client.get("/health").status_code, 401)

    def test_voices_lists_only_adopted_voices(self) -> None:
        response = self.client.get("/voices", headers=self.auth)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["default_voice_id"], "a")
        self.assertEqual([item["voice_id"] for item in body["voices"]], ["a", "b"])
        self.assertTrue(body["voices"][0]["is_default"])
        self.assertFalse(body["voices"][1]["is_default"])
        self.assertTrue(all(item["status"] == "adopted" for item in body["voices"]))

    def test_health_keeps_legacy_fields_and_adds_voices(self) -> None:
        response = self.client.get("/health", headers=self.auth)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ready")
        self.assertTrue(body["ready"])
        self.assertFalse(body["loading"])
        self.assertEqual(body["voice"]["voice_id"], "a")
        self.assertEqual(body["voice"]["preset_version"], "1.0.0")
        self.assertEqual(body["default_voice_id"], "a")
        self.assertEqual(body["voices"], ["a", "b"])
        self.assertEqual(body["response_format"], state.CONFIG.response_format)
        for legacy_key in ("status", "ready", "loading", "error", "voice", "model"):
            self.assertIn(legacy_key, body)

    def test_tts_without_voice_id_uses_default(self) -> None:
        response = self.client.post("/tts", headers=self.auth, json={"text": "こんにちは"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"voice=a")
        self.assertEqual(response.headers["X-Voice-Id"], "a")
        self.assertEqual(response.headers["X-Voice"], "a-tag")
        self.assertEqual(response.headers["X-Voice-Preset-Version"], "1.0.0")
        self.assertEqual(response.headers["X-Seed"], "101")
        self.assertEqual(self.calls, [("a", "こんにちは", state.CONFIG.response_format)])

    def test_tts_with_voice_id_switches_preset(self) -> None:
        response = self.client.post(
            "/tts",
            headers=self.auth,
            json={"text": "切り替え", "voice_id": "b", "format": "wav"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"voice=b")
        self.assertEqual(response.headers["X-Voice-Id"], "b")
        self.assertEqual(response.headers["X-Seed"], "202")
        self.assertEqual(self.calls[0][0], "b")
        self.assertEqual(self.calls[0][2], "wav")

    def test_unknown_voice_id_is_rejected_explicitly(self) -> None:
        response = self.client.post(
            "/tts", headers=self.auth, json={"text": "x", "voice_id": "unknown"}
        )
        self.assertEqual(response.status_code, 404)
        self.assertIn("unknown voice_id", response.json()["detail"])
        self.assertEqual(self.calls, [])

    def test_candidate_voice_is_not_served(self) -> None:
        response = self.client.post(
            "/tts", headers=self.auth, json={"text": "x", "voice_id": "c"}
        )
        self.assertEqual(response.status_code, 404)
        self.assertIn("not adopted", response.json()["detail"])
        self.assertEqual(self.calls, [])

    def test_empty_text_is_rejected_before_voice_lookup(self) -> None:
        response = self.client.post(
            "/tts", headers=self.auth, json={"text": "   ", "voice_id": "unknown"}
        )
        self.assertEqual(response.status_code, 400)

    def test_loading_voice_returns_503_and_requests_load(self) -> None:
        state.RUNTIMES.state = "loading"
        response = self.client.post("/tts", headers=self.auth, json={"text": "x"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("loading", response.json()["detail"])
        self.assertEqual(self.pool.load_requests, ["a"])

    def test_concurrent_requests_keep_voice_independent(self) -> None:
        jobs = ["a" if index % 2 == 0 else "b" for index in range(12)]

        def call(voice_id: str) -> tuple[str, bytes]:
            client = TestClient(server.app)
            try:
                response = client.post(
                    "/tts",
                    headers=self.auth,
                    json={"text": f"text-{voice_id}", "voice_id": voice_id},
                )
            finally:
                client.close()
            return voice_id, response.content

        with ThreadPoolExecutor(max_workers=6) as executor:
            results = list(executor.map(call, jobs))

        for voice_id, content in results:
            self.assertEqual(content, f"voice={voice_id}".encode())
        self.assertEqual(len(self.calls), len(jobs))
        self.assertEqual(sorted({call[0] for call in self.calls}), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
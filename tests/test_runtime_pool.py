"""Runtime key tests: voices that share a model must reuse one runtime."""

from __future__ import annotations

import unittest
from dataclasses import replace

from bridge.config import DEFAULT_PRESET
from bridge.runtime_pool import runtime_key_for
from bridge.voice import load_profile


class RuntimeKeyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.profile = load_profile(DEFAULT_PRESET)

    def test_same_model_and_precision_share_one_key(self) -> None:
        other = replace(self.profile, caption="別のcaption", seed=12345, voice_id="other")
        self.assertEqual(runtime_key_for(self.profile), runtime_key_for(other))

    def test_precision_change_creates_a_different_key(self) -> None:
        generation = dict(self.profile.generation)
        generation["model_precision"] = "bf16"
        other = replace(self.profile, generation=generation)
        self.assertNotEqual(runtime_key_for(self.profile), runtime_key_for(other))


if __name__ == "__main__":
    unittest.main()
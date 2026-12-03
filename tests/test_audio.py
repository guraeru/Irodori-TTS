"""Audio encoding process tests."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from bridge import audio as audio_module


class NoWindowTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows-only console behavior")
    def test_ffmpeg_encode_uses_create_no_window(self) -> None:
        calls: dict = {}

        def fake_run(command, **kwargs):
            calls.update(kwargs)
            Path(command[-1]).write_bytes(b"encoded")

        with (
            mock.patch.object(audio_module, "_ffmpeg_binary", return_value="ffmpeg"),
            mock.patch.object(audio_module.subprocess, "run", side_effect=fake_run),
        ):
            data = audio_module._ffmpeg_encode(
                np.zeros(4800, dtype=np.float32),
                48000,
                suffix=".ogg",
                codec_args=[],
            )

        self.assertEqual(data, b"encoded")
        self.assertIn("creationflags", calls)
        self.assertIn("startupinfo", calls)
        self.assertEqual(
            calls["creationflags"],
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )


if __name__ == "__main__":
    unittest.main()
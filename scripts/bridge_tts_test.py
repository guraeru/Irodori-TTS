#!/usr/bin/env python3
"""Smoke test for POST /tts (Bearer key is read from bridge/.env and never printed)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from bridge.config import load_config  # noqa: E402

config = load_config()
base = f"http://{config.resolve_host()}:{config.port}"
payload = json.dumps(
    {"text": "おはよう！今日もいい天気だね。いっしょに遊ぼうよ！", "style": "明るく元気に、いたずらっぽく"},
    ensure_ascii=False,
).encode("utf-8")
request = urllib.request.Request(
    f"{base}/tts",
    data=payload,
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {config.api_key}"},
    method="POST",
)
out_dir = REPO_ROOT / "outputs" / "bridge_test"
out_dir.mkdir(parents=True, exist_ok=True)
try:
    with urllib.request.urlopen(request, timeout=180) as response:
        data = response.read()
        headers = response.headers
        status = response.status
except urllib.error.HTTPError as exc:
    print("error_status", exc.code)
    print("error_body", exc.read().decode("utf-8", errors="replace")[:500])
    raise

suffix = ".ogg" if "ogg" in (headers.get("X-Audio-Format") or "") else ".wav"
path = out_dir / f"tts_test{suffix}"
path.write_bytes(data)
print("status", status)
print("content_type", headers.get("Content-Type"))
print("audio_format", headers.get("X-Audio-Format"))
print("duration", headers.get("X-Duration-Seconds"))
print("chunks", headers.get("X-Chunks"))
print("voice", headers.get("X-Voice"))
print("voice_id", headers.get("X-Voice-Id"))
print("preset_version", headers.get("X-Voice-Preset-Version"))
print("bytes", len(data))
print("saved", path)

try:
    urllib.request.urlopen(f"{base}/health", timeout=5)
except urllib.error.HTTPError as exc:
    print("unauthorized_status", exc.code)
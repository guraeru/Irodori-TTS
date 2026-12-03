#!/usr/bin/env python3
"""Wait until the bridge reports ready, then print a short status (key not shown)."""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from bridge.config import load_config  # noqa: E402

TIMEOUT_SECONDS = 90


def main() -> int:
    config = load_config()
    host = config.resolve_host()
    url = f"http://{host}:{config.port}/health"
    deadline = time.time() + TIMEOUT_SECONDS
    last = "starting"
    while time.time() < deadline:
        try:
            request = urllib.request.Request(
                url, headers={"Authorization": f"Bearer {config.api_key}"}
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                body = json.loads(response.read().decode("utf-8"))
            if body.get("ready"):
                voice = body.get("voice", {})
                print("READY")
                print(f"  voice: {voice.get('name')} (seed {voice.get('seed')})")
                print(f"  model: {body.get('model', {}).get('hf_checkpoint')}")
                print(f"  format: {body.get('response_format')}")
                return 0
            last = str(body.get("status", "loading"))
            print(f"  ... {last}")
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                print("AUTH_ERROR: bridge/.env の API キーが一致しません")
                return 2
            last = f"http {exc.code}"
            print(f"  ... {last}")
        except Exception as exc:  # noqa: BLE001
            last = type(exc).__name__
            print(f"  ... waiting ({last})")
        time.sleep(2)
    print(f"TIMEOUT: {last}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
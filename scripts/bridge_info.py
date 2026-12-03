#!/usr/bin/env python3
"""Print the bridge connection info and current /health result (key not shown)."""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from bridge.config import load_config, tailscale_exe  # noqa: E402


def magicdns_name() -> str | None:
    exe = tailscale_exe()
    if exe is None:
        return None
    try:
        out = subprocess.run(
            [exe, "status", "--json"], capture_output=True, text=True, timeout=15, check=True
        ).stdout
        payload = json.loads(out)
    except Exception:  # noqa: BLE001
        return None
    name = str(payload.get("Self", {}).get("DNSName", "")).rstrip(".")
    return name or None


def default_preset_label(config) -> tuple[str, str | None]:
    """Read the registry default so the label matches what the bridge actually serves."""
    registry_path = config.registry_path
    if registry_path.is_file():
        try:
            payload = json.loads(registry_path.read_text(encoding="utf-8"))
            default_id = payload.get("default_voice_id")
            for entry in payload.get("voices", []):
                if entry.get("voice_id") == default_id and entry.get("preset"):
                    return str(entry["preset"]), default_id
        except Exception:  # noqa: BLE001
            pass
    try:
        return config.preset_path.relative_to(REPO_ROOT).as_posix(), None
    except ValueError:
        return str(config.preset_path), None


def main() -> int:
    config = load_config()
    try:
        host = config.resolve_host()
    except Exception as exc:  # noqa: BLE001
        print(f"host error: {exc}")
        return 2

    dns = magicdns_name()
    health: object
    voices: object
    try:
        request = urllib.request.Request(
            f"http://{host}:{config.port}/health",
            headers={"Authorization": f"Bearer {config.api_key}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            health = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        health = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        request = urllib.request.Request(
            f"http://{host}:{config.port}/voices",
            headers={"Authorization": f"Bearer {config.api_key}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            voices = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        voices = {"error": f"{type(exc).__name__}: {exc}"}

    default_preset, default_voice_id = default_preset_label(config)
    info = {
        "magicdns": dns,
        "tailscale_ip": host,
        "port": config.port,
        "health_url": f"http://{host}:{config.port}/health",
        "tts_url": f"http://{host}:{config.port}/tts",
        "auth": "Authorization: Bearer <IRODORI_BRIDGE_API_KEY> (trusted IPs may omit it)",
        "trusted_ips": list(config.trusted_ips),
        "voices": voices,
        "response_format": config.response_format,
        "default_preset": default_preset,
        "default_voice_id": default_voice_id,
        "health": health,
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
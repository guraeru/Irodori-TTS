"""Configuration for the Tailscale-only Irodori-TTS bridge."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BRIDGE_DIR = REPO_ROOT / "bridge"
DEFAULT_ENV = BRIDGE_DIR / ".env"
DEFAULT_PRESET = REPO_ROOT / "voices" / "koishi_candidate_n4" / "preset.json"
DEFAULT_REGISTRY = REPO_ROOT / "voices" / "registry.json"

# Tailnet peers that may call the bridge without a Bearer token.
# Only the source IP is checked, so keep this list limited to devices you control.
DEFAULT_TRUSTED_IPS: tuple[str, ...] = ("100.109.7.117",)


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def tailscale_exe() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Tailscale" / "tailscale.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def discover_tailscale_ip() -> str:
    exe = tailscale_exe()
    if exe is None:
        raise RuntimeError(
            "Tailscale CLI not found. Install Tailscale and run 'tailscale up' first."
        )
    try:
        out = subprocess.run(
            [exe, "ip", "-4"], capture_output=True, text=True, timeout=15, check=True,
            **({"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
               if sys.platform == "win32" else {}),
        ).stdout
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Could not query Tailscale IP: {exc}") from exc
    for line in out.splitlines():
        ip = line.strip()
        if ip.startswith("100."):
            return ip
    raise RuntimeError(
        "Tailscale IPv4 address was not found. Log in with 'tailscale up' and retry."
    )


@dataclass
class Config:
    host: str
    port: int
    api_key: str = field(repr=False)
    preset_path: Path
    max_text_chars: int = 2000
    chunk_chars: int = 90
    response_format: str = "opus"
    log_dir: Path = REPO_ROOT / "logs"
    pid_file: Path = BRIDGE_DIR / "bridge.pid"
    env_path: Path = DEFAULT_ENV
    trusted_ips: tuple[str, ...] = DEFAULT_TRUSTED_IPS
    registry_path: Path = DEFAULT_REGISTRY
    default_voice_id: str = ""
    dialogue_max_segments: int = 500
    dialogue_batch_size: int = 4
    dialogue_gap_ms: int = 250
    tts_cache_dir: Path = REPO_ROOT / "outputs" / "tts_cache"
    tts_cache_enabled: bool = True
    tts_cache_max_items: int = 512

    def resolve_host(self) -> str:
        if self.host and self.host.lower() != "auto":
            return self.host
        return discover_tailscale_ip()

    def is_trusted_ip(self, client_host: str | None) -> bool:
        """Return True when the peer may skip Bearer auth (IP allowlist only)."""
        if not client_host:
            return False
        return client_host.strip() in self.trusted_ips


def parse_trusted_ips(raw: str | None) -> tuple[str, ...]:
    """Parse a comma-separated IP list. An empty value disables the bypass."""
    if raw is None:
        return DEFAULT_TRUSTED_IPS
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def load_config() -> Config:
    env_file = DEFAULT_ENV
    values = read_env_file(env_file)
    overrides = {k: v for k, v in os.environ.items() if k.startswith("IRODORI_BRIDGE_")}
    merged = {**values, **overrides}

    api_key = merged.get("IRODORI_BRIDGE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            f"IRODORI_BRIDGE_API_KEY is missing. Create {env_file} from bridge/.env.example."
        )

    preset = Path(merged.get("IRODORI_BRIDGE_PRESET", str(DEFAULT_PRESET))).expanduser()
    if not preset.is_absolute():
        preset = REPO_ROOT / preset
    if not preset.is_file():
        raise RuntimeError(f"Default voice preset not found: {preset}")

    fmt = merged.get("IRODORI_BRIDGE_FORMAT", "opus").strip().lower()
    if fmt not in {"opus", "wav"}:
        fmt = "opus"

    registry = Path(
        merged.get("IRODORI_BRIDGE_VOICES_REGISTRY", str(DEFAULT_REGISTRY))
    ).expanduser()
    if not registry.is_absolute():
        registry = REPO_ROOT / registry

    cache_dir = Path(
        merged.get("IRODORI_BRIDGE_TTS_CACHE_DIR", str(REPO_ROOT / "outputs" / "tts_cache"))
    ).expanduser()
    if not cache_dir.is_absolute():
        cache_dir = REPO_ROOT / cache_dir
    cache_enabled = merged.get("IRODORI_BRIDGE_TTS_CACHE", "on").strip().lower()
    cache_enabled = cache_enabled not in {"off", "0", "false", "no"}

    return Config(
        host=merged.get("IRODORI_BRIDGE_HOST", "auto").strip() or "auto",
        port=int(merged.get("IRODORI_BRIDGE_PORT", "8765")),
        api_key=api_key,
        preset_path=preset,
        max_text_chars=int(merged.get("IRODORI_BRIDGE_MAX_TEXT_CHARS", "2000")),
        chunk_chars=int(merged.get("IRODORI_BRIDGE_CHUNK_CHARS", "90")),
        response_format=fmt,
        env_path=env_file,
        trusted_ips=parse_trusted_ips(merged.get("IRODORI_BRIDGE_TRUSTED_IPS")),
        registry_path=registry,
        default_voice_id=merged.get("IRODORI_BRIDGE_DEFAULT_VOICE", "").strip(),
        dialogue_max_segments=max(
            1, int(merged.get("IRODORI_BRIDGE_DIALOGUE_MAX_SEGMENTS", "500"))
        ),
        dialogue_batch_size=max(
            1, int(merged.get("IRODORI_BRIDGE_DIALOGUE_BATCH_SIZE", "4"))
        ),
        dialogue_gap_ms=min(
            5000, max(0, int(merged.get("IRODORI_BRIDGE_DIALOGUE_GAP_MS", "250")))
        ),
        tts_cache_dir=cache_dir,
        tts_cache_enabled=cache_enabled,
        tts_cache_max_items=max(
            1, int(merged.get("IRODORI_BRIDGE_TTS_CACHE_MAX_ITEMS", "512"))
        ),
    )
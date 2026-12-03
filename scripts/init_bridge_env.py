import secrets
from pathlib import Path

env_path = Path("bridge/.env")
if env_path.exists():
    print(f"exists (not overwritten): {env_path}")
else:
    key = secrets.token_urlsafe(32)
    env_path.write_text(
        "\n".join(
            [
                "# Tailscale-only Irodori-TTS bridge. Keep this file private.",
                f"IRODORI_BRIDGE_API_KEY={key}",
                "IRODORI_BRIDGE_HOST=auto",
                "IRODORI_BRIDGE_PORT=8765",
                "IRODORI_BRIDGE_PRESET=voices/koishi_candidate_n4/preset.json",
                "IRODORI_BRIDGE_FORMAT=opus",
                "IRODORI_BRIDGE_MAX_TEXT_CHARS=2000",
                "IRODORI_BRIDGE_CHUNK_CHARS=120",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"created: {env_path}")
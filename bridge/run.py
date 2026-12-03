"""Entry point for the Tailscale-only Irodori-TTS bridge."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.stdout = open(os.devnull, "w", encoding="utf-8")
sys.stderr = open(os.devnull, "w", encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import uvicorn  # noqa: E402

from bridge.config import load_config  # noqa: E402
from bridge.server import app, logger  # noqa: E402


def main() -> int:
    config = load_config()
    try:
        host = config.resolve_host()
    except Exception as exc:  # noqa: BLE001
        logging.basicConfig(level=logging.ERROR)
        logging.error("bridge cannot start: %s", exc)
        return 2

    config.pid_file.parent.mkdir(parents=True, exist_ok=True)
    config.pid_file.write_text(str(os.getpid()), encoding="utf-8")
    logger.info("bridge listening on http://%s:%d (tailscale only)", host, config.port)
    try:
        uvicorn.run(
            app,
            host=host,
            port=config.port,
            log_config=None,
            access_log=False,
        )
    finally:
        try:
            if config.pid_file.is_file() and config.pid_file.read_text(encoding="utf-8").strip() == str(os.getpid()):
                config.pid_file.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
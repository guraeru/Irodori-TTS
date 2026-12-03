#!/usr/bin/env python3
"""Freeze an audition pattern as the default voice for this character.

Reads outputs/voice_preview/<run>/settings.json, takes the chosen pattern's
caption plus the generation parameters, and writes voices/koishi/adopted.json.
The seed stored here is the single seed to use for new text (the audition used
seed_base + line index; that offset scheme is recorded as seed_stride).

Usage:
    .venv\\Scripts\\python.exe scripts\\adopt_voice.py --run outputs\\voice_preview\\2026-11-30_2010 --pattern C
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ADOPTED_PATH = REPO_ROOT / "voices" / "koishi" / "adopted.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="Audition output directory (settings.json)")
    parser.add_argument("--pattern", required=True, help="Pattern id to adopt, e.g. C")
    parser.add_argument("--seed", type=int, default=None, help="Override the default seed")
    parser.add_argument("--caption", default=None, help="Override the caption (feedback revision)")
    parser.add_argument("--out", default=str(ADOPTED_PATH))
    args = parser.parse_args()

    run_dir = Path(args.run)
    if not run_dir.is_absolute():
        run_dir = REPO_ROOT / run_dir
    settings_path = run_dir / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))

    pattern_id = str(args.pattern).upper()
    match = next(
        (p for p in settings["patterns"] if str(p["id"]).upper() == pattern_id), None
    )
    if match is None:
        available = [p["id"] for p in settings["patterns"]]
        raise SystemExit(f"Pattern {pattern_id} is not in {settings_path} (have {available})")

    gen = settings["generation"]
    caption = str(args.caption) if args.caption else str(match["caption"])
    seed = int(args.seed) if args.seed is not None else int(gen["seed_base"])
    adopted = {
        "character": settings["character"],
        "model": settings["model"],
        "voice": {
            "pattern_id": pattern_id,
            "pattern_name": match["name"],
            "caption": caption,
            "seed": seed,
            "seed_stride": int(gen.get("seed_stride", 1)),
        },
        "generation": {
            "num_steps": int(gen["num_steps"]),
            "t_schedule_mode": str(gen["t_schedule_mode"]),
            "cfg_guidance_mode": str(gen["cfg_guidance_mode"]),
            "cfg_scale_text": float(gen["cfg_scale_text"]),
            "cfg_scale_caption": float(gen["cfg_scale_caption"]),
            "cfg_min_t": float(gen["cfg_min_t"]),
            "cfg_max_t": float(gen["cfg_max_t"]),
            "duration_scale": float(gen["duration_scale"]),
            "trim_tail": bool(gen["trim_tail"]),
            "model_precision": str(gen["model_precision"]),
            "codec_precision": str(gen["codec_precision"]),
        },
        "source_run": str(run_dir),
        "source_wav": str(run_dir / f"{pattern_id}.wav"),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(adopted, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[adopt] {pattern_id} ({match['name']}) -> {out_path}")
    print(f"[adopt] seed={seed} caption={caption}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
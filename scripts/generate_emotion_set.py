#!/usr/bin/env python3
"""Generate the N4 emotion verification set with unchanged settings.

Each emotion line is synthesized separately with the candidate's caption,
model and sampling parameters. Only the text (and the per-line seed offset)
changes, matching the candidate's seed rule.

Usage:
    .venv\\Scripts\\python.exe scripts\\generate_emotion_set.py
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import torch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from irodori_tts.inference_runtime import (  # noqa: E402
    InferenceRuntime,
    RuntimeKey,
    SamplingRequest,
    download_hf_checkpoint,
    save_wav,
)
from emotion_page import build_page  # noqa: E402

CAND_DIR = REPO_ROOT / "voices" / "koishi_candidate_n4"
DEFAULT_PRESET = CAND_DIR / "preset.json"
DEFAULT_SCRIPT = CAND_DIR / "script_emotions.json"


def build_logger() -> logging.Logger:
    log_dir = REPO_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("emotion_set")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    for handler in (
        logging.FileHandler(log_dir / f"app_{datetime.now():%Y-%m-%d}.log", encoding="utf-8"),
        logging.StreamHandler(),
    ):
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    return logger


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", default=str(DEFAULT_PRESET))
    parser.add_argument("--script", default=str(DEFAULT_SCRIPT))
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--seed-base", type=int, default=None)
    parser.add_argument("--num-steps", type=int, default=None)
    args = parser.parse_args()

    logger = build_logger()
    preset = json.loads(Path(args.preset).read_text(encoding="utf-8"))
    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    gen = dict(preset["generation"])
    if args.num_steps is not None:
        gen["num_steps"] = int(args.num_steps)
    seed_base = int(args.seed_base if args.seed_base is not None else preset["seed"])

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    out_dir = Path(args.out_dir) if args.out_dir else (
        REPO_ROOT / "outputs" / "candidate_n4_verification" / stamp
    )
    (out_dir / "emotions").mkdir(parents=True, exist_ok=True)
    (out_dir / "reference").mkdir(parents=True, exist_ok=True)

    ref_src = Path(args.preset).resolve().parent / preset["reference_wav"]
    ref_dst = out_dir / "reference" / ref_src.name
    shutil.copy2(ref_src, ref_dst)
    logger.info("reference copied: %s", ref_dst)

    checkpoint = download_hf_checkpoint(preset["model"]["hf_checkpoint"])
    started = time.perf_counter()
    runtime = InferenceRuntime.from_key(
        RuntimeKey(
            checkpoint=checkpoint,
            model_device="cuda",
            codec_repo=preset["model"]["codec_repo"],
            model_precision=gen["model_precision"],
            codec_device="cuda",
            codec_precision=gen["codec_precision"],
        )
    )
    logger.info("runtime ready in %.1fs", time.perf_counter() - started)

    entries = []
    sample_rate = 48000
    for index, item in enumerate(script):
        seed = seed_base + index
        t0 = time.perf_counter()
        result = runtime.synthesize(
            SamplingRequest(
                text=item["text"],
                caption=preset["caption"],
                no_ref=True,
                num_steps=int(gen["num_steps"]),
                cfg_scale_text=float(gen["cfg_scale_text"]),
                cfg_scale_caption=float(gen["cfg_scale_caption"]),
                cfg_guidance_mode=str(gen["cfg_guidance_mode"]),
                cfg_min_t=float(gen["cfg_min_t"]),
                cfg_max_t=float(gen["cfg_max_t"]),
                duration_scale=float(gen["duration_scale"]),
                t_schedule_mode=str(gen["t_schedule_mode"]),
                trim_tail=bool(gen["trim_tail"]),
                seed=seed,
            )
        )
        audio = result.audio.detach().to(device="cpu", dtype=torch.float32)
        if audio.ndim == 1:
            audio = audio.unsqueeze(0)
        rel = f"emotions/{item['id']}.wav"
        save_wav(out_dir / rel, audio, result.sample_rate)
        sample_rate = int(result.sample_rate)
        entries.append(
            {
                "id": item["id"],
                "label": item["label"],
                "text": item["text"],
                "seed": int(result.used_seed),
                "file": rel,
                "duration": round(audio.shape[1] / sample_rate, 3),
            }
        )
        logger.info(
            "emotion=%s seed=%d audio=%.2fs compute=%.1fs",
            item["id"], result.used_seed, entries[-1]["duration"],
            time.perf_counter() - t0,
        )

    settings = {
        "preset": preset,
        "script": script,
        "clips": entries,
        "reference": {
            "file": f"reference/{ref_dst.name}",
            "caption": preset["caption"],
            "seed": preset["seed"],
            "duration": preset["reference_duration_seconds"],
            "sha256": preset["reference_sha256"],
        },
        "used_parameters": gen,
        "seed_base": seed_base,
        "output_dir": str(out_dir),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "sample_rate": sample_rate,
        "status": "adoption_candidate",
        "note": "設定はN4のまま。テキストと行番号分のseedオフセットのみ変更。",
    }
    (out_dir / "settings.json").write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    page = build_page(out_dir, preset, script, settings)
    logger.info("audition page: %s", page)
    print(f"\n[emotion-set] output: {out_dir}")
    print(f"[emotion-set] audition: {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
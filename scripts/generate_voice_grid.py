#!/usr/bin/env python3
"""Generate the cute-voice exploration grid for the Koishi motif.

5 candidates x 2 captions x 3 seeds (3-line clips), plus one full 7-line clip
and one emoji-annotated clip per candidate. All clips share the same model,
sampling parameters and text; only caption and seed differ per grid cell.

Usage:
    .venv\\Scripts\\python.exe scripts\\generate_voice_grid.py
    .venv\\Scripts\\python.exe scripts\\generate_voice_grid.py --only short
"""

from __future__ import annotations

import argparse
import json
import logging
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
from voicedesign_grid_page import build_page  # noqa: E402

DEFAULT_PRESETS = REPO_ROOT / "voices" / "koishi_cute" / "presets.json"
KINDS = ("short", "full", "emoji")


def build_logger() -> logging.Logger:
    log_dir = REPO_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("voice_grid")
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


def to_2d(audio: torch.Tensor) -> torch.Tensor:
    audio = audio.detach().to(device="cpu", dtype=torch.float32)
    return audio.unsqueeze(0) if audio.ndim == 1 else audio


def concat_with_pause(clips: list[torch.Tensor], pause_seconds: float, sr: int) -> torch.Tensor:
    silence = torch.zeros((1, int(sr * max(pause_seconds, 0.0))), dtype=torch.float32)
    parts: list[torch.Tensor] = []
    for index, clip in enumerate(clips):
        if index:
            parts.append(silence)
        parts.append(clip)
    return torch.cat(parts, dim=1)


def synth_lines(runtime, lines, caption, seed_base, gen, logger, ref_wav=None):
    clips: list[torch.Tensor] = []
    durations: list[float] = []
    seeds: list[int] = []
    for index, line in enumerate(lines):
        seed = int(seed_base) + index
        t0 = time.perf_counter()
        result = runtime.synthesize(
            SamplingRequest(
                text=line,
                caption=caption,
                ref_wav=ref_wav,
                no_ref=ref_wav is None,
                num_steps=int(gen["num_steps"]),
                cfg_scale_text=float(gen["cfg_scale_text"]),
                cfg_scale_caption=float(gen["cfg_scale_caption"]),
                cfg_scale_speaker=float(gen.get("cfg_scale_speaker", 5.0)),
                cfg_guidance_mode=str(gen["cfg_guidance_mode"]),
                cfg_min_t=float(gen["cfg_min_t"]),
                cfg_max_t=float(gen["cfg_max_t"]),
                duration_scale=float(gen["duration_scale"]),
                t_schedule_mode=str(gen["t_schedule_mode"]),
                trim_tail=bool(gen["trim_tail"]),
                seed=seed,
            )
        )
        audio = to_2d(result.audio)
        clips.append(audio)
        durations.append(audio.shape[1] / result.sample_rate)
        seeds.append(int(result.used_seed))
        logger.info(
            "line=%d seed=%d audio=%.2fs compute=%.1fs",
            index + 1, result.used_seed, durations[-1], time.perf_counter() - t0,
        )
    merged = concat_with_pause(clips, float(gen["pause_seconds"]), result.sample_rate)
    return merged, durations, seeds, int(result.sample_rate)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--presets", default=str(DEFAULT_PRESETS))
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--candidates", nargs="+", default=None, help="Candidate ids, e.g. A C")
    parser.add_argument("--seeds", nargs="+", type=int, default=None)
    parser.add_argument("--only", nargs="+", choices=KINDS, default=None)
    parser.add_argument("--num-steps", type=int, default=None)
    parser.add_argument("--cfg-scale-caption", type=float, default=None)
    parser.add_argument(
        "--full-per-seed",
        action="store_true",
        help="Render the full script for every seed (default: only the first seed).",
    )
    args = parser.parse_args()

    logger = build_logger()
    presets = json.loads(Path(args.presets).read_text(encoding="utf-8"))
    gen = dict(presets["generation"])
    if args.num_steps is not None:
        gen["num_steps"] = int(args.num_steps)
    if args.cfg_scale_caption is not None:
        gen["cfg_scale_caption"] = float(args.cfg_scale_caption)
    seeds = [int(s) for s in (args.seeds or presets["seeds"])]
    kinds = list(args.only) if args.only else list(KINDS)
    candidates = presets["candidates"]
    if args.candidates:
        wanted = {c.upper() for c in args.candidates}
        candidates = [c for c in candidates if c["id"].upper() in wanted]
        if not candidates:
            raise SystemExit(f"No matching candidates: {sorted(wanted)}")

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    out_dir = Path(args.out_dir) if args.out_dir else (
        REPO_ROOT / "outputs" / "voice_preview_cute" / stamp
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    for kind in kinds:
        (out_dir / kind).mkdir(exist_ok=True)

    checkpoint = download_hf_checkpoint(presets["model"]["hf_checkpoint"])
    started = time.perf_counter()
    runtime = InferenceRuntime.from_key(
        RuntimeKey(
            checkpoint=checkpoint,
            model_device="cuda",
            codec_repo=presets["model"]["codec_repo"],
            model_precision=gen["model_precision"],
            codec_device="cuda",
            codec_precision=gen["codec_precision"],
        )
    )
    logger.info("runtime ready in %.1fs", time.perf_counter() - started)

    scripts = {k: [s.strip() for s in v if s.strip()] for k, v in presets["scripts"].items()}
    entries: list[dict] = []
    sample_rate = 48000
    ref_wav = presets.get("reference", {}).get("ref_wav")

    def run(kind: str, candidate: dict, variant: str, seed: int, lines: list[str], name: str):
        nonlocal sample_rate
        caption = candidate["captions"][variant]
        cfg = {**gen, **candidate.get("overrides", {})}
        logger.info(
            "render kind=%s candidate=%s caption=%s seed=%d overrides=%s",
            kind, candidate["id"], variant, seed, candidate.get("overrides", {}),
        )
        audio, durations, used_seeds, sample_rate = synth_lines(
            runtime, lines, caption, seed, cfg, logger, ref_wav=ref_wav
        )
        rel = f"{kind}/{name}.wav"
        save_wav(out_dir / rel, audio, sample_rate)
        entries.append(
            {
                "kind": kind,
                "candidate_id": candidate["id"],
                "candidate_name": candidate["name"],
                "variant": variant,
                "seed": seed,
                "used_seeds": used_seeds,
                "caption": caption,
                "overrides": candidate.get("overrides", {}),
                "ref_wav": ref_wav,
                "file": rel,
                "duration": round(audio.shape[1] / sample_rate, 3),
                "lines": [round(d, 3) for d in durations],
            }
        )

    for candidate in candidates:
        primary = sorted(candidate["captions"])[0]
        for variant in sorted(candidate["captions"]):
            if "short" in kinds:
                for seed in seeds:
                    run("short", candidate, variant, seed, scripts["short"],
                        f"{candidate['id']}_{variant}_{seed}")
        if "full" in kinds:
            for seed in seeds if args.full_per_seed else seeds[:1]:
                run("full", candidate, primary, seed, scripts["full"],
                    f"{candidate['id']}_full_{seed}")
        if "emoji" in kinds:
            run("emoji", candidate, primary, seeds[0], scripts["emoji"],
                f"{candidate['id']}_emoji_{seeds[0]}")

    settings = {
        "draft": True,
        "default_voice_unchanged": "voices/koishi/presets.json",
        "character": presets["character"],
        "model": presets["model"],
        "used_parameters": {
            **gen,
            "seeds": seeds,
            "seed_rule": "各文の seed = seed_base + 行番号",
            "conditioning": "VoiceDesign (text + caption, no reference audio)",
        },
        "scripts": scripts,
        "candidates": candidates,
        "reference": presets.get("reference"),
        "clips": entries,
        "output_dir": str(out_dir),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "sample_rate": sample_rate,
    }
    (out_dir / "settings.json").write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    page = build_page(out_dir, presets, entries, settings)
    logger.info("audition page: %s", page)
    print(f"\n[voice-grid] output: {out_dir}")
    print(f"[voice-grid] audition: {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
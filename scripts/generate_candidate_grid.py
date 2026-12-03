#!/usr/bin/env python3
"""Generate a data-driven character voice candidate grid and audition page.

The campaign JSON decides the character, captions, seeds, scripts and the
comparison clips. Nothing here is character-specific, so new characters only
need a new campaign file (see ``voices/<name>_candidate/presets.json``).

Usage:
    .venv\\Scripts\\python.exe scripts\\generate_candidate_grid.py ^
        --campaign voices\\marisa_candidate\\presets.json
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

import librosa
import numpy as np
import soundfile as sf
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
from character_candidate_page import build_page  # noqa: E402

KINDS = ("short", "full", "emoji")


def build_logger() -> logging.Logger:
    log_dir = REPO_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("candidate_grid")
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


def measure(path: Path) -> dict:
    """Cheap objective hint: median F0 and spectral centroid (16 kHz, first 15 s)."""
    y, sr = sf.read(path, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    y16 = librosa.resample(y[: sr * 15], orig_sr=sr, target_sr=16000)
    f0 = librosa.yin(y16, fmin=100, fmax=500, sr=16000, frame_length=1024)
    voiced = f0[(f0 > 100) & (f0 < 500)]
    spec = np.abs(np.fft.rfft(y16 * np.hanning(len(y16)))) ** 2
    freqs = np.fft.rfftfreq(len(y16), 1 / 16000)
    total = float(spec.sum()) or 1.0
    return {
        "f0": float(np.median(voiced)) if voiced.size else 0.0,
        "centroid": float((freqs * spec).sum() / total),
    }


def _normalize_script(value):
    """Keep string lines trimmed; keep structured (dict) script items as-is."""
    if not isinstance(value, list):
        return value
    items: list = []
    for item in value:
        if isinstance(item, str):
            text = item.strip()
            if text:
                items.append(text)
        elif isinstance(item, dict):
            items.append(item)
    return items


def synth_lines(runtime, lines, caption, seed_base, gen, logger, stride, ref_wav=None):
    clips: list[torch.Tensor] = []
    durations: list[float] = []
    seeds: list[int] = []
    sample_rate = 48000
    for index, line in enumerate(lines):
        seed = int(seed_base) + index * stride
        started = time.perf_counter()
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
        sample_rate = int(result.sample_rate)
        clips.append(audio)
        durations.append(audio.shape[1] / sample_rate)
        seeds.append(int(result.used_seed))
        logger.info(
            "line=%d seed=%d audio=%.2fs compute=%.1fs",
            index + 1, result.used_seed, durations[-1], time.perf_counter() - started,
        )
    merged = concat_with_pause(clips, float(gen.get("pause_seconds", 0.35)), sample_rate)
    return merged, durations, seeds, sample_rate, clips


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", required=True, help="Campaign JSON (data-driven)")
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--candidates", nargs="+", default=None, help="Candidate ids, e.g. A C")
    parser.add_argument("--variants", nargs="+", default=None, help="Caption keys, e.g. v1 v2")
    parser.add_argument("--seeds", nargs="+", type=int, default=None)
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=None)
    parser.add_argument("--num-steps", type=int, default=None)
    parser.add_argument("--cfg-scale-caption", type=float, default=None)
    parser.add_argument(
        "--save-lines",
        action="store_true",
        help="Also save per-line WAVs (for within-clip consistency checks).",
    )
    args = parser.parse_args()

    logger = build_logger()
    campaign_path = Path(args.campaign)
    if not campaign_path.is_absolute():
        campaign_path = REPO_ROOT / campaign_path
    campaign = json.loads(campaign_path.read_text(encoding="utf-8"))
    gen = dict(campaign["generation"])
    if args.num_steps is not None:
        gen["num_steps"] = int(args.num_steps)
    if args.cfg_scale_caption is not None:
        gen["cfg_scale_caption"] = float(args.cfg_scale_caption)
    seeds = [int(s) for s in (args.seeds or campaign["seeds"])]
    kinds = list(args.kinds) if args.kinds else list(campaign.get("kinds") or ["short"])
    stride = int(gen.get("seed_stride", 1))

    candidates = campaign["candidates"]
    if args.candidates:
        wanted = {c.upper() for c in args.candidates}
        candidates = [c for c in candidates if c["id"].upper() in wanted]
    if args.variants:
        wanted_variants = {v.lower() for v in args.variants}
        candidates = [
            {
                **c,
                "captions": {
                    k: v for k, v in c["captions"].items() if k.lower() in wanted_variants
                },
            }
            for c in candidates
        ]
        candidates = [c for c in candidates if c["captions"]]
    if not candidates:
        raise SystemExit("No matching candidates.")

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    out_dir = (
        Path(args.out_dir)
        if args.out_dir
        else REPO_ROOT
        / "outputs"
        / "candidate_auditions"
        / f"{campaign.get('campaign_id') or campaign_path.parent.name}_{stamp}"
    )
    if not out_dir.is_absolute():
        out_dir = REPO_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    for kind in kinds:
        (out_dir / kind).mkdir(exist_ok=True)

    checkpoint = download_hf_checkpoint(str(campaign["model"]["hf_checkpoint"]))
    started = time.perf_counter()
    runtime = InferenceRuntime.from_key(
        RuntimeKey(
            checkpoint=checkpoint,
            model_device="cuda",
            codec_repo=str(campaign["model"]["codec_repo"]),
            model_precision=str(gen["model_precision"]),
            codec_device="cuda",
            codec_precision=str(gen["codec_precision"]),
        )
    )
    logger.info("runtime ready in %.1fs", time.perf_counter() - started)

    comparison: list[dict] = []
    cmp_dir = out_dir / "comparison"
    cmp_dir.mkdir(exist_ok=True)
    for index, item in enumerate(campaign.get("comparison", []), start=1):
        source = REPO_ROOT / str(item["path"])
        if not source.is_file():
            logger.warning("comparison clip missing: %s", source)
            continue
        destination = cmp_dir / f"{item.get('group', 'ref')}_{index:02d}_{source.name}"
        shutil.copy2(source, destination)
        comparison.append(
            {
                "label": item["label"],
                "note": item.get("note", ""),
                "group": item.get("group", "ref"),
                "file": f"comparison/{destination.name}",
            }
        )

    scripts = {key: _normalize_script(value) for key, value in campaign["scripts"].items()}
    entries: list[dict] = []
    line_entries: list[dict] = []
    measurements: dict[str, dict] = {}
    sample_rate = 48000
    save_lines = bool(args.save_lines or campaign.get("save_lines"))
    if save_lines:
        (out_dir / "lines").mkdir(exist_ok=True)

    for candidate in candidates:
        candidate_gen = {**gen, **candidate.get("generation", {})}
        candidate_stride = int(candidate_gen.get("seed_stride", stride))
        ref_rel = candidate.get("ref_wav")
        ref_wav = None
        if ref_rel:
            ref_path = REPO_ROOT / str(ref_rel)
            if not ref_path.is_file():
                raise SystemExit(f"reference wav not found: {ref_path}")
            ref_wav = str(ref_path)
        condition = {
            "seed_stride": candidate_stride,
            "ref_wav": str(ref_rel) if ref_rel else None,
            "cfg_scale_text": float(candidate_gen["cfg_scale_text"]),
            "cfg_scale_speaker": float(candidate_gen.get("cfg_scale_speaker", 5.0)),
        }
        for variant in sorted(candidate["captions"]):
            caption = candidate["captions"][variant]
            for seed in seeds:
                for kind in kinds:
                    lines = scripts.get(kind) or []
                    if not lines:
                        continue
                    logger.info(
                        "render kind=%s candidate=%s caption=%s seed=%d ref=%s stride=%d",
                        kind, candidate["id"], variant, seed, bool(ref_wav), candidate_stride,
                    )
                    audio, durations, used_seeds, sample_rate, line_clips = synth_lines(
                        runtime,
                        lines,
                        caption,
                        seed,
                        candidate_gen,
                        logger,
                        candidate_stride,
                        ref_wav,
                    )
                    name = f"{candidate['id']}_{variant}_{seed}"
                    rel = f"{kind}/{name}.wav"
                    save_wav(out_dir / rel, audio, sample_rate)
                    metrics = measure(out_dir / rel)
                    key = f"{candidate['id']} / {variant} / seed {seed}"
                    measurements[key] = {
                        **metrics,
                        "duration": round(audio.shape[1] / sample_rate, 2),
                    }
                    entries.append(
                        {
                            "kind": kind,
                            "candidate_id": candidate["id"],
                            "candidate_name": candidate["name"],
                            "variant": variant,
                            "seed": seed,
                            "used_seeds": used_seeds,
                            "caption": caption,
                            "file": rel,
                            "duration": round(audio.shape[1] / sample_rate, 3),
                            "lines": [round(d, 3) for d in durations],
                            "metrics": {k: round(v, 1) for k, v in metrics.items()},
                            "condition": condition,
                        }
                    )
                    if not save_lines:
                        continue
                    for index, (text, clip, used_seed, seconds) in enumerate(
                        zip(lines, line_clips, used_seeds, durations)
                    ):
                        line_rel = f"lines/{name}_L{index + 1:02d}.wav"
                        save_wav(out_dir / line_rel, clip, sample_rate)
                        line_metrics = measure(out_dir / line_rel)
                        line_entries.append(
                            {
                                "kind": kind,
                                "candidate_id": candidate["id"],
                                "candidate_name": candidate["name"],
                                "variant": variant,
                                "seed": seed,
                                "line_index": index,
                                "text": text,
                                "file": line_rel,
                                "used_seed": used_seed,
                                "duration": round(seconds, 3),
                                "metrics": {k: round(v, 1) for k, v in line_metrics.items()},
                            }
                        )

    settings = {
        "status": "draft",
        "campaign": campaign_path.relative_to(REPO_ROOT).as_posix(),
        "character": campaign["character"],
        "model": campaign["model"],
        "seeds": seeds,
        "kinds": kinds,
        "save_lines": save_lines,
        "used_parameters": {
            **gen,
            "seeds": seeds,
            "seed_rule": f"候補ごとに generation.seed_stride を使用（既定 {stride}）",
            "conditioning": gen.get("conditioning", "VoiceDesign"),
        },
        "scripts": {kind: scripts[kind] for kind in kinds if isinstance(scripts.get(kind), list)},
        "candidates": candidates,
        "comparison": comparison,
        "measurements": measurements,
        "clips": entries,
        "line_clips": line_entries,
        "output_dir": str(out_dir),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "sample_rate": sample_rate,
        "note": "採用前の探索用。既定声と採用設定は変更していない。",
    }
    (out_dir / "settings.json").write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    page = build_page(out_dir, campaign, entries, settings, comparison)
    logger.info("audition page: %s", page)
    print(f"\n[candidate-grid] output: {out_dir}")
    print(f"[candidate-grid] audition: {page}")
    print(f"[candidate-grid] clips: {len(entries)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
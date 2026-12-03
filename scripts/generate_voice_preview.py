#!/usr/bin/env python3
"""Generate audition samples for the Koishi-motif original voice.

Uses Irodori-TTS v4.1 Anime (VoiceDesign: text + caption, no reference audio).
Each pattern reads the same sample script; the per-line seed is shared across
patterns so that differences come from the caption, not from the noise.

Usage:
    .venv\\Scripts\\python.exe scripts\\generate_voice_preview.py
    .venv\\Scripts\\python.exe scripts\\generate_voice_preview.py --patterns A B --num-steps 32
"""

from __future__ import annotations

import argparse
import html
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import torch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from irodori_tts.inference_runtime import (  # noqa: E402
    InferenceRuntime,
    RuntimeKey,
    SamplingRequest,
    download_hf_checkpoint,
    save_wav,
)

DEFAULT_PRESETS = REPO_ROOT / "voices" / "koishi" / "presets.json"


def build_logger() -> logging.Logger:
    log_dir = REPO_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("voice_preview")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    handler = logging.FileHandler(
        log_dir / f"app_{datetime.now():%Y-%m-%d}.log", encoding="utf-8"
    )
    handler.setFormatter(fmt)
    logger.addHandler(handler)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    logger.addHandler(console)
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


def render_audition_page(
    out_dir: Path,
    presets: dict,
    results: list[dict],
    settings: dict,
) -> Path:
    rows = []
    for item in results:
        rows.append(
            "<section class='card'>"
            f"<h2>{html.escape(item['id'])}：{html.escape(item['name'])}</h2>"
            f"<audio controls preload='none' src='{html.escape(item['file'])}'></audio>"
            f"<p class='cap'>{html.escape(item['caption'])}</p>"
            f"<p class='meta'>seed_base={item['seed_base']}（各行は seed_base + 行番号）/ "
            f"{item['duration']:.2f} 秒</p>"
            "</section>"
        )
    char = presets["character"]
    page = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<title>{html.escape(char['name'])} 音声試聴</title>
<style>
body{{font-family:"Yu Gothic","Meiryo",sans-serif;background:#12131a;color:#eceff4;margin:0;padding:24px;}}
h1{{font-size:20px;margin:0 0 4px;}}
.lead{{color:#aab2c5;font-size:13px;margin:0 0 20px;white-space:pre-wrap;}}
.grid{{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));max-width:1400px;}}
.card{{background:#1c1f2b;border:1px solid #2b3042;border-radius:10px;padding:14px 16px;}}
.card h2{{font-size:15px;margin:0 0 10px;color:#9ad6ff;}}
audio{{width:100%;}}
.cap{{font-size:12px;line-height:1.6;color:#c6ccdb;margin:10px 0 6px;}}
.meta{{font-size:11px;color:#8b93a7;margin:0;}}
pre{{background:#0d0f15;border:1px solid #2b3042;padding:12px;border-radius:8px;
font-size:11px;line-height:1.5;overflow:auto;max-height:320px;}}
</style></head><body>
<h1>{html.escape(char['name'])} — 試聴サンプル</h1>
<p class="lead">{html.escape(char['concept'])}</p>
<div class="grid">{''.join(rows)}</div>
<h2 style="font-size:15px;margin:24px 0 8px;color:#9ad6ff;">生成設定</h2>
<pre>{html.escape(json.dumps(settings, ensure_ascii=False, indent=2))}</pre>
</body></html>"""
    path = out_dir / "audition.html"
    path.write_text(page, encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--presets", default=str(DEFAULT_PRESETS))
    parser.add_argument("--out-dir", default=None, help="Default: outputs/voice_preview/<date>")
    parser.add_argument("--patterns", nargs="+", default=None, help="Pattern ids, e.g. A B D")
    parser.add_argument("--precision", choices=["fp32", "bf16"], default=None)
    parser.add_argument("--num-steps", type=int, default=None)
    parser.add_argument("--cfg-scale-caption", type=float, default=None)
    parser.add_argument("--seed-base", type=int, default=None)
    parser.add_argument("--pause-seconds", type=float, default=None)
    parser.add_argument("--save-lines", action="store_true", help="Also write per-line WAVs")
    args = parser.parse_args()

    logger = build_logger()
    presets = json.loads(Path(args.presets).read_text(encoding="utf-8"))
    gen = dict(presets["generation"])
    if args.precision:
        gen["model_precision"] = args.precision
        gen["codec_precision"] = args.precision
    if args.num_steps is not None:
        gen["num_steps"] = int(args.num_steps)
    if args.cfg_scale_caption is not None:
        gen["cfg_scale_caption"] = float(args.cfg_scale_caption)
    if args.seed_base is not None:
        gen["seed_base"] = int(args.seed_base)
    if args.pause_seconds is not None:
        gen["pause_seconds"] = float(args.pause_seconds)

    selected = presets["patterns"]
    if args.patterns:
        wanted = {str(item).upper() for item in args.patterns}
        selected = [p for p in selected if p["id"].upper() in wanted]
        if not selected:
            raise SystemExit(f"No matching patterns: {sorted(wanted)}")

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    out_dir = (
        Path(args.out_dir)
        if args.out_dir
        else REPO_ROOT / "outputs" / "voice_preview" / stamp
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    model_repo = presets["model"]["hf_checkpoint"]
    logger.info("resolving checkpoint: %s", model_repo)
    checkpoint = download_hf_checkpoint(model_repo)
    logger.info("checkpoint: %s", checkpoint)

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

    lines = [str(line).strip() for line in presets["sample_text"] if str(line).strip()]
    seed_base = int(gen["seed_base"])
    stride = int(gen.get("seed_stride", 1))
    results: list[dict] = []

    for pattern in selected:
        clips: list[torch.Tensor] = []
        line_meta: list[dict] = []
        for index, line in enumerate(lines):
            seed = seed_base + index * stride
            request = SamplingRequest(
                text=line,
                caption=pattern["caption"],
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
            t0 = time.perf_counter()
            result = runtime.synthesize(request)
            audio = to_2d(result.audio)
            clips.append(audio)
            seconds = audio.shape[1] / result.sample_rate
            logger.info(
                "pattern=%s line=%d seed=%d audio=%.2fs compute=%.1fs",
                pattern["id"], index + 1, result.used_seed, seconds,
                time.perf_counter() - t0,
            )
            if args.save_lines:
                save_wav(out_dir / "lines" / f"{pattern['id']}_{index + 1:02d}.wav", audio,
                         result.sample_rate)
            line_meta.append(
                {"line": line, "seed": result.used_seed, "seconds": round(seconds, 3)}
            )

        merged = concat_with_pause(clips, float(gen["pause_seconds"]), result.sample_rate)
        out_path = save_wav(out_dir / f"{pattern['id']}.wav", merged, result.sample_rate)
        logger.info("saved %s (%.2fs)", out_path, merged.shape[1] / result.sample_rate)
        results.append(
            {
                "id": pattern["id"],
                "name": pattern["name"],
                "caption": pattern["caption"],
                "file": out_path.name,
                "seed_base": seed_base,
                "duration": merged.shape[1] / result.sample_rate,
                "lines": line_meta,
            }
        )

    settings = {
        "character": presets["character"],
        "model": presets["model"],
        "generation": gen,
        "sample_text": lines,
        "patterns": selected,
        "output_dir": str(out_dir),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "sample_rate": int(result.sample_rate),
    }
    (out_dir / "settings.json").write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    page = render_audition_page(out_dir, presets, results, settings)
    logger.info("audition page: %s", page)
    print(f"\n[voice-preview] output: {out_dir}")
    print(f"[voice-preview] audition: {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
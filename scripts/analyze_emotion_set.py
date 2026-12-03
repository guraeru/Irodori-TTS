#!/usr/bin/env python3
"""Compute reference-relative metrics for the N4 emotion set and rebuild the page."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from emotion_page import build_page  # noqa: E402


def mfcc_vector(path: Path) -> np.ndarray:
    y, sr = sf.read(path, dtype="float32")
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000)
    mfcc = librosa.feature.mfcc(y=y16, sr=16000, n_mfcc=20)
    return mfcc.mean(axis=1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="Emotion set output directory")
    args = parser.parse_args()

    out_dir = Path(args.run)
    if not out_dir.is_absolute():
        out_dir = REPO_ROOT / out_dir
    settings = json.loads((out_dir / "settings.json").read_text(encoding="utf-8"))
    ref_path = out_dir / settings["reference"]["file"]
    ref_vec = mfcc_vector(ref_path)

    items = []
    for clip in settings["clips"]:
        path = out_dir / clip["file"]
        y, sr = sf.read(path, dtype="float32")
        y16 = librosa.resample(y[: sr * 15], orig_sr=sr, target_sr=16000)
        f0 = librosa.yin(y16, fmin=120, fmax=450, sr=16000, frame_length=1024)
        v = f0[(f0 > 120) & (f0 < 450)]
        spec = np.abs(np.fft.rfft(y16 * np.hanning(len(y16)))) ** 2
        freqs = np.fft.rfftfreq(len(y16), 1 / 16000)
        total = spec.sum()
        vec = mfcc_vector(path)
        sim = float(np.dot(ref_vec, vec) / (np.linalg.norm(ref_vec) * np.linalg.norm(vec) + 1e-9))
        items.append(
            {
                "id": clip["id"],
                "label": clip["label"],
                "f0": float(np.median(v)),
                "centroid": float((freqs * spec).sum() / total),
                "mfcc_sim": sim,
            }
        )

    metrics = {"reference": settings["reference"]["file"], "items": items}
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    page = build_page(out_dir, settings["preset"], settings["script"], settings, metrics)
    print(page)
    for item in items:
        print(
            f"{item['id']:>16s} f0={item['f0']:6.1f}Hz "
            f"centroid={item['centroid']:6.0f}Hz mfcc_sim={item['mfcc_sim']:.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
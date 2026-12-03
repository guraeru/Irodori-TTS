#!/usr/bin/env python3
"""Adopt one audition cell as an official voice (preset + registry entry).

Run this only after the user has listened to the audition page and chosen a
candidate. It never changes ``default_voice_id`` and never touches the existing
koishi preset.

Usage:
    .venv\\Scripts\\python.exe scripts\\adopt_candidate_voice.py --dry-run ^
        --run outputs\\candidate_auditions\\marisa_candidate_2026-12-03_2043 ^
        --candidate B --variant v2 --seed 20261201 ^
        --voice-id marisa --display-name "霧雨魔理沙"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parents[1]
VOICE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
DEFAULT_REGISTRY = REPO_ROOT / "voices" / "registry.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def find_clip(settings: dict, candidate: str, variant: str, seed: int) -> dict:
    wanted_candidate = str(candidate).strip().lower()
    wanted_variant = str(variant).strip().lower()
    for clip in settings.get("clips", []):
        if (
            str(clip.get("candidate_id", "")).lower() == wanted_candidate
            and str(clip.get("variant", "")).lower() == wanted_variant
            and int(clip.get("seed", -1)) == seed
        ):
            return clip
    available = sorted(
        {f"{c['candidate_id']}/{c['variant']}/{c['seed']}" for c in settings.get("clips", [])}
    )
    raise SystemExit(f"clip {candidate}/{variant}/{seed} not found in settings.json: {available}")


def build_generation(settings: dict, seed_stride: int) -> dict:
    used = dict(settings.get("used_parameters", {}))
    for key in ("seeds", "seed_rule"):
        used.pop(key, None)
    used["seed_stride"] = int(seed_stride)
    return used


def build_preset(
    settings: dict,
    clip: dict,
    *,
    voice_id: str,
    display_name: str,
    description: str,
    preset_version: str,
    seed_stride: int,
    reference_rel: str,
    reference_sha256: str,
    reference_duration: float,
) -> dict:
    seed = int(clip["seed"])
    return {
        "status": "adopted",
        "final_adoption": True,
        "voice_id": voice_id,
        "display_name": display_name,
        "description": description,
        "name": f"{display_name}（採用）",
        "preset_version": preset_version,
        "created_at": date.today().isoformat(),
        "selected_from": {
            "run": settings.get("output_dir"),
            "campaign": settings.get("campaign"),
            "candidate_id": clip["candidate_id"],
            "candidate_name": clip.get("candidate_name"),
            "variant": clip["variant"],
            "seed": seed,
            "used_seeds": clip.get("used_seeds"),
            "file": clip["file"],
            "duration_seconds": clip.get("duration"),
            "metrics": clip.get("metrics"),
        },
        "caption": clip["caption"],
        "seed": seed,
        "seed_rule": f"各文の seed = seed_base + 行番号 x {int(seed_stride)}",
        "generation": build_generation(settings, seed_stride),
        "model": dict(settings.get("model", {})),
        "speaker_reference": reference_rel,
        "reference_duration_seconds": reference_duration,
        "reference_sha256": reference_sha256,
        "notes": [
            "試聴ページで選ばれた候補を確定したもの。",
            "既定声（default_voice_id）は変更していない。",
            "参照WAVは話者条件付け用の音声のコピー（元ファイルは不変）。",
        ],
    }


def build_registry_entry(
    preset_payload: dict, *, voice_id: str, display_name: str, description: str, tag: str | None
) -> dict:
    entry = {
        "voice_id": voice_id,
        "display_name": display_name,
        "description": description,
        "status": "adopted",
        "preset_version": preset_payload["preset_version"],
        "preset": None,  # filled by the caller with the repo-relative path
        "adopted_at": preset_payload["created_at"],
    }
    if tag:
        entry["tag"] = tag
    return entry


def upsert_registry(payload: dict, entry: dict) -> str:
    voices = payload.setdefault("voices", [])
    for item in voices:
        if item.get("voice_id") == entry["voice_id"]:
            item.update(entry)
            return "updated"
    voices.append(entry)
    return "added"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="Audition output directory (settings.json)")
    parser.add_argument("--candidate", required=True, help="Candidate id, e.g. B")
    parser.add_argument("--variant", required=True, help="Caption key, e.g. v2")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--voice-id", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--description", default=None, help="Default: campaign character concept")
    parser.add_argument("--tag", default=None, help="Legacy X-Voice tag (optional)")
    parser.add_argument("--preset-version", default="1.0.0")
    parser.add_argument("--seed-stride", type=int, default=1)
    parser.add_argument(
        "--ref-wav",
        default=None,
        help="Conditioning reference WAV to store with the preset (default: the chosen clip).",
    )
    parser.add_argument("--preset-out", default=None, help="Default: voices/<voice_id>/preset.json")
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    parser.add_argument("--dry-run", action="store_true", help="Print the result without writing")
    args = parser.parse_args()

    voice_id = args.voice_id.strip()
    if not VOICE_ID_RE.match(voice_id):
        raise SystemExit(f"invalid voice_id: {voice_id!r} (use lowercase a-z0-9_-)")

    run_dir = Path(args.run)
    if not run_dir.is_absolute():
        run_dir = REPO_ROOT / run_dir
    settings_path = run_dir / "settings.json"
    if not settings_path.is_file():
        raise SystemExit(f"settings.json not found: {settings_path}")
    settings = json.loads(settings_path.read_text(encoding="utf-8"))

    clip = find_clip(settings, args.candidate, args.variant, args.seed)
    source = run_dir / clip["file"]
    if not source.is_file():
        raise SystemExit(f"clip file missing: {source}")

    preset_out = (
        Path(args.preset_out)
        if args.preset_out
        else REPO_ROOT / "voices" / voice_id / "preset.json"
    )
    if not preset_out.is_absolute():
        preset_out = REPO_ROOT / preset_out
    if args.ref_wav:
        reference_source = Path(args.ref_wav)
        if not reference_source.is_absolute():
            reference_source = REPO_ROOT / reference_source
        if not reference_source.is_file():
            raise SystemExit(f"reference wav not found: {reference_source}")
    else:
        reference_source = source
    reference_path = preset_out.parent / "reference" / reference_source.name
    reference_rel = (
        reference_path.relative_to(preset_out.parent).as_posix()
        if reference_path.is_relative_to(preset_out.parent)
        else reference_path.name
    )
    reference_duration = round(float(sf.info(str(reference_source)).duration), 3)
    description = args.description or str(settings.get("character", {}).get("concept", ""))

    preset = build_preset(
        settings,
        clip,
        voice_id=voice_id,
        display_name=args.display_name,
        description=description,
        preset_version=args.preset_version,
        seed_stride=args.seed_stride,
        reference_rel=reference_rel,
        reference_sha256=sha256(reference_source),
        reference_duration=reference_duration,
    )

    registry_path = Path(args.registry)
    if not registry_path.is_absolute():
        registry_path = REPO_ROOT / registry_path
    if not registry_path.is_file():
        raise SystemExit(f"voice registry not found: {registry_path}")
    registry_payload = json.loads(registry_path.read_text(encoding="utf-8"))

    entry = build_registry_entry(
        preset,
        voice_id=voice_id,
        display_name=args.display_name,
        description=description,
        tag=args.tag,
    )
    entry["campaign"] = settings.get("campaign")
    try:
        entry["preset"] = preset_out.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        entry["preset"] = preset_out.as_posix()
    action = upsert_registry(registry_payload, entry)

    print(f"[adopt] clip: {source}")
    print(f"[adopt] reference: {reference_source} ({reference_duration}s)")
    print(f"[adopt] caption: {clip['caption']}")
    print(f"[adopt] seed={preset['seed']} seed_stride={args.seed_stride}")
    print(f"[adopt] preset: {preset_out}")
    print(f"[adopt] registry: {registry_path} ({action} {voice_id})")
    if args.dry_run:
        print(json.dumps({"preset": preset, "registry_entry": entry}, ensure_ascii=False, indent=2))
        print("[adopt] dry-run: nothing was written")
        return 0

    reference_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(reference_source, reference_path)
    preset_out.parent.mkdir(parents=True, exist_ok=True)
    preset_out.write_text(
        json.dumps(preset, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    registry_path.write_text(
        json.dumps(registry_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("[adopt] done. Restart the bridge, then GET /voices to confirm.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
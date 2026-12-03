"""Generic HTML audition page builder for character voice candidate campaigns.

The page is data-driven: it only uses the campaign JSON and the render entries
written by ``scripts/generate_candidate_grid.py``. No character-specific branch
lives here, so future characters reuse the same builder.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

CSS = """
body{font-family:"Yu Gothic","Meiryo",sans-serif;background:#0f1117;color:#eceff4;margin:0;padding:24px;}
h1{font-size:20px;margin:0 0 6px;}
h2{font-size:16px;color:#9ad6ff;margin:28px 0 10px;padding-bottom:6px;border-bottom:1px solid #2b3042;}
h3{font-size:13px;color:#c6ccdb;margin:16px 0 8px;}
.lead{color:#aab2c5;font-size:13px;line-height:1.7;margin:0 0 12px;white-space:pre-wrap;}
.note{color:#ffcf6b;font-size:12px;margin:0 0 8px;}
.pick{color:#8be9a8;font-size:13px;line-height:1.7;margin:0 0 18px;}
.avoid{color:#8b93a7;font-size:12px;line-height:1.7;}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));}
.clip{background:#1a1d27;border:1px solid #2b3042;border-radius:10px;padding:10px 12px;}
.clip .tag{font-size:11px;color:#9ad6ff;font-weight:bold;}
.clip .sub{font-size:11px;color:#8b93a7;margin:0 0 8px;}
audio{width:100%;height:34px;}
details{margin-top:8px;font-size:11px;color:#c6ccdb;line-height:1.6;}
summary{cursor:pointer;color:#8b93a7;}
pre{background:#0a0c11;border:1px solid #2b3042;padding:12px;border-radius:8px;
font-size:11px;line-height:1.5;overflow:auto;max-height:340px;}
table{border-collapse:collapse;font-size:12px;margin:8px 0 20px;}
th,td{border:1px solid #2b3042;padding:6px 10px;text-align:left;vertical-align:top;}
th{background:#1a1d27;color:#9ad6ff;}
.meta{color:#8b93a7;font-size:12px;line-height:1.7;}
"""


def _metrics_text(entry: dict) -> str:
    metrics = entry.get("metrics") or {}
    if not metrics:
        return ""
    return f"F0 {metrics['f0']:.0f} Hz / 重心 {metrics['centroid']:.0f} Hz"


def _clip_block(entry: dict, label: str) -> str:
    sub_bits = [f"seed {entry['seed']}", f"{entry['duration']:.2f} 秒"]
    metrics = _metrics_text(entry)
    if metrics:
        sub_bits.append(metrics)
    return (
        "<div class='clip'>"
        f"<div class='tag'>{html.escape(label)}</div>"
        f"<div class='sub'>{html.escape(' / '.join(sub_bits))}</div>"
        f"<audio controls preload='none' src='{html.escape(entry['file'])}'></audio>"
        f"<details><summary>caption を表示</summary>{html.escape(entry['caption'])}</details>"
        "</div>"
    )


def _comparison_block(clip: dict) -> str:
    return (
        "<div class='clip'>"
        f"<div class='tag'>{html.escape(clip['label'])}</div>"
        f"<div class='sub'>{html.escape(clip.get('note', ''))}</div>"
        f"<audio controls preload='none' src='{html.escape(clip['file'])}'></audio>"
        "</div>"
    )
def _condition_text(entry: dict) -> str:
    condition = entry.get("condition") or {}
    if not condition:
        return ""
    ref = condition.get("ref_wav")
    return (
        f"seed_stride {condition.get('seed_stride')} / "
        f"ref {'あり' if ref else 'なし'} / "
        f"textCFG {condition.get('cfg_scale_text')} / "
        f"speakerCFG {condition.get('cfg_scale_speaker')}"
    )


def build_page(
    out_dir: Path,
    campaign: dict,
    entries: list[dict],
    settings: dict,
    comparison: list[dict],
) -> Path:
    character = campaign["character"]
    candidates = campaign["candidates"]
    by_candidate: dict[str, list[dict]] = {}
    for entry in entries:
        by_candidate.setdefault(entry["candidate_id"], []).append(entry)
    kind_order = {
        kind: index for index, kind in enumerate(settings.get("kinds") or ["short"])
    }

    sections: list[str] = []
    for candidate in candidates:
        cid = candidate["id"]
        items = by_candidate.get(cid, [])
        items.sort(
            key=lambda e: (
                kind_order.get(e.get("kind", "short"), 99),
                e["variant"],
                int(e["seed"]),
            )
        )
        blocks = [
            _clip_block(
                entry,
                f"{cid} / {entry['variant']} / {entry.get('kind', 'short')} / seed {entry['seed']}",
            )
            for entry in items
        ]
        if not blocks:
            continue
        first_entry = items[0]
        sections.append(
            f"<h2>{html.escape(cid)}：{html.escape(candidate['name'])}</h2>"
            f"<p class='meta'>{html.escape(candidate.get('intent', ''))}</p>"
            f"<p class='meta'>{html.escape(_condition_text(first_entry))}</p>"
            f"<div class='grid'>{''.join(blocks)}</div>"
        )

    comparison_html = ""
    if comparison:
        comparison_html = (
            "<h2>比較用クリップ（現在の採用音声・既存候補）</h2>"
            "<p class='meta'>同じモデル・同じ生成パラメータ。声質の差だけを聴き比べてください。</p>"
            f"<div class='grid'>{''.join(_comparison_block(c) for c in comparison)}</div>"
        )

    line_clips = settings.get("line_clips") or []
    line_html = ""
    if line_clips:
        by_line: dict[tuple[str, int], list[dict]] = {}
        for item in line_clips:
            key = (str(item.get("kind", "short")), int(item["line_index"]))
            by_line.setdefault(key, []).append(item)
        line_blocks: list[str] = []
        for kind, index in sorted(by_line):
            items = by_line[(kind, index)]
            players = []
            for item in items:
                metrics = item.get("metrics") or {}
                players.append(
                    "<div class='clip'>"
                    f"<div class='tag'>{html.escape(item['candidate_id'])}</div>"
                    f"<div class='sub'>seed {item['used_seed']} / "
                    f"F0 {metrics.get('f0', 0):.0f} Hz / "
                    f"重心 {metrics.get('centroid', 0):.0f} Hz / "
                    f"{item['duration']:.2f} 秒</div>"
                    f"<audio controls preload='none' src='{html.escape(item['file'])}'></audio>"
                    "</div>"
                )
            line_blocks.append(
                f"<h3>{html.escape(kind)} L{index + 1}：{html.escape(items[0]['text'])}</h3>"
                f"<div class='grid'>{''.join(players)}</div>"
            )
        line_html = (
            "<h2>行ごとの比較（同じセリフ位置）</h2>"
            "<p class='meta'>行ごとに声質・トーンが揺れていないか確認する用。"
            "候補ごとに同じ行を並べています。</p>" + "".join(line_blocks)
        )

    measurements = settings.get("measurements") or {}
    measure_html = ""
    if measurements:
        rows = "".join(
            f"<tr><td>{html.escape(key)}</td><td>{value['f0']:.0f} Hz</td>"
            f"<td>{value['centroid']:.0f} Hz</td><td>{value['duration']:.2f} s</td></tr>"
            for key, value in measurements.items()
        )
        measure_html = (
            "<h2>客観指標（参考）</h2><table>"
            "<tr><th>候補 / caption / seed</th><th>推定F0中央値</th>"
            "<th>スペクトル重心</th><th>長さ</th></tr>"
            f"{rows}</table>"
            "<p class='meta'>※ 聴感の代替ではありません。重心が低いほど高域が少なく、"
            "耳に刺さりにくい/こもり気味の傾向です。F0が低いほど低めの声です。</p>"
        )

    lines = "".join(
        f"<li>{html.escape(line)}</li>" for line in settings["scripts"].get("short", [])
    )
    used = settings["used_parameters"]
    rows = "".join(
        f"<tr><td>{html.escape(c['id'])}</td><td>{html.escape(c['name'])}</td>"
        f"<td>{html.escape(c.get('intent', ''))}</td></tr>"
        for c in candidates
    )
    page = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<title>{html.escape(character['name'])} 音声候補 試聴</title>
<style>{CSS}</style></head><body>
<h1>{html.escape(character['name'])} — 音声候補 試聴</h1>
<p class="lead">{html.escape(character['concept'])}</p>
<p class="note">このページは採用前の探索用です。現在の既定声（voice_id: koishi）と採用設定は変更していません。</p>
<p class="pick">採用したい候補が見つかったら、<b>候補IDとcaption（v1 / v2）</b>を伝えてください（例: B / v2）。
選ばれた候補だけ、感情セットと長文で安定性を追加検証してから正式採用します。</p>
{comparison_html}
{line_html}
{measure_html}
<h2>候補一覧</h2>
<table><tr><th>ID</th><th>方向性</th><th>狙い</th></tr>{rows}</table>
{''.join(sections)}
<h2>試聴用セリフ（全候補共通・5文）</h2>
<ul class="meta">{lines}</ul>
<h2>生成設定（全クリップ共通）</h2>
<pre>{html.escape(json.dumps(used, ensure_ascii=False, indent=2))}</pre>
<h2>避ける声質</h2>
<p class="avoid">{html.escape(' / '.join(character.get('avoid', [])))}</p>
</body></html>"""
    path = out_dir / "audition.html"
    path.write_text(page, encoding="utf-8")
    return path
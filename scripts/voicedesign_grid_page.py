"""HTML audition page builder for the cute-voice grid run."""

from __future__ import annotations

import html
import json
from pathlib import Path

CSS = """
body{font-family:"Yu Gothic","Meiryo",sans-serif;background:#0f1117;color:#eceff4;margin:0;padding:24px;}
h1{font-size:20px;margin:0 0 6px;}
h2{font-size:16px;color:#9ad6ff;margin:28px 0 10px;padding-bottom:6px;border-bottom:1px solid #2b3042;}
.lead{color:#aab2c5;font-size:13px;line-height:1.7;margin:0 0 14px;white-space:pre-wrap;}
.note{color:#ffcf6b;font-size:12px;margin:0 0 18px;}
.avoid{color:#8b93a7;font-size:12px;line-height:1.7;}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));}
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
"""


def _clip_block(entry: dict) -> str:
    label = entry.get("label", "")
    sub = f"caption {entry['variant']} / seed {entry['seed']}"
    if entry.get("overrides"):
        sub += " / " + json.dumps(entry["overrides"], ensure_ascii=False)
    return (
        "<div class='clip'>"
        f"<div class='tag'>{html.escape(label)}</div>"
        f"<div class='sub'>{html.escape(sub)} / {entry['duration']:.2f} 秒</div>"
        f"<audio controls preload='none' src='{html.escape(entry['file'])}'></audio>"
        f"<details><summary>caption を表示</summary>{html.escape(entry['caption'])}</details>"
        "</div>"
    )


def build_page(out_dir: Path, presets: dict, entries: list[dict], settings: dict) -> Path:
    by_candidate: dict[str, list[dict]] = {}
    for entry in entries:
        by_candidate.setdefault(entry["candidate_id"], []).append(entry)

    sections = []
    for candidate in presets["candidates"]:
        cid = candidate["id"]
        items = by_candidate.get(cid, [])
        if not items:
            continue
        short = [e for e in items if e["kind"] == "short"]
        emoji = [e for e in items if e["kind"] == "emoji"]
        shorts_html = "".join(
            _clip_block({**e, "label": f"{e['variant'].upper()} / seed {e['seed']}"}) for e in short
        )
        extras = "".join(
            _clip_block({**e, "label": f"絵文字アノテーション版 3文（caption {e['variant']}）"})
            for e in emoji
        )
        extras_html = f"<div class='grid'>{extras}</div>" if extras else ""
        if not shorts_html and not extras_html:
            continue
        sections.append(
            f"<h2>{html.escape(cid)}：{html.escape(candidate['name'])}</h2>"
            f"<div class='grid'>{shorts_html}</div>{extras_html}"
        )

    fulls = [e for e in entries if e["kind"] == "full"]
    quick_html = "".join(
        _clip_block({**e, "label": f"{e['candidate_id']}：{e['candidate_name']}"}) for e in fulls
    )
    quick = (
        "<h2>まずはフル7文で比較</h2><div class='grid'>" + quick_html + "</div>"
        if quick_html
        else ""
    )

    measurements = settings.get("measurements") or {}
    measure_html = ""
    if measurements:
        mrows = "".join(
            f"<tr><td>{html.escape(cid)}</td><td>{m['f0']:.0f} Hz</td>"
            f"<td>{m['drop_pct']:+.1f}%</td><td>{m['centroid']:.0f} Hz</td></tr>"
            for cid, m in measurements.items()
        )
        measure_html = (
            "<h2>客観指標（参考）</h2><table>"
            "<tr><th>ID</th><th>推定F0中央値</th><th>基準比</th><th>スペクトル重心</th></tr>"
            f"{mrows}</table>"
            "<p class='meta'>※ ピッチは聴感の代替ではありません。重心が低いほど高域が少なく、"
            "やわらかい/こもり気味の傾向です。</p>"
        )

    rows = "".join(
        f"<tr><td>{html.escape(c['id'])}</td><td>{html.escape(c['name'])}</td>"
        f"<td>{html.escape(c['captions'][sorted(c['captions'])[0]])}</td></tr>"
        for c in presets["candidates"]
    )
    char = presets["character"]
    used = settings["used_parameters"]
    page = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<title>{html.escape(char['name'])} 試聴（少女ボイス探索）</title>
<style>{CSS}</style></head><body>
<h1>{html.escape(char['name'])} — 試聴ページ</h1>
<p class="lead">{html.escape(char['concept'])}</p>
<p class="note">このページは探索用です。既定声（voices/koishi/presets.json）と採用設定（adopted.json）は変更していません。</p>
{quick}
{measure_html}
<table><tr><th>ID</th><th>候補</th><th>caption（一例）</th></tr>{rows}</table>
{''.join(sections)}
<h2>生成設定（全クリップ共通）</h2>
<pre>{html.escape(json.dumps(used, ensure_ascii=False, indent=2))}</pre>
<h2>避ける声質</h2>
<p class="avoid">{html.escape(' / '.join(char['avoid']))}</p>
</body></html>"""
    path = out_dir / "audition.html"
    path.write_text(page, encoding="utf-8")
    return path
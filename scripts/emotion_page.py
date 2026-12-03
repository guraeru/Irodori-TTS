"""HTML page for the N4 emotion verification set."""

from __future__ import annotations

import html
import json
from pathlib import Path

CSS = """
body{font-family:"Yu Gothic","Meiryo",sans-serif;background:#0f1117;color:#eceff4;margin:0;padding:24px;}
h1{font-size:20px;margin:0 0 6px;}
h2{font-size:16px;color:#9ad6ff;margin:26px 0 10px;padding-bottom:6px;border-bottom:1px solid #2b3042;}
.lead{color:#aab2c5;font-size:13px;line-height:1.7;margin:0 0 10px;white-space:pre-wrap;}
.note{color:#ffcf6b;font-size:12px;margin:0 0 18px;}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));}
.card{background:#1a1d27;border:1px solid #2b3042;border-radius:10px;padding:12px 14px;}
.card .tag{font-size:12px;color:#9ad6ff;font-weight:bold;}
.card .text{font-size:13px;line-height:1.6;margin:8px 0;color:#e6e9f2;}
.card .sub{font-size:11px;color:#8b93a7;margin:0 0 8px;}
audio{width:100%;height:34px;}
pre{background:#0a0c11;border:1px solid #2b3042;padding:12px;border-radius:8px;
font-size:11px;line-height:1.5;overflow:auto;max-height:340px;}
table{border-collapse:collapse;font-size:12px;margin:8px 0 16px;}
th,td{border:1px solid #2b3042;padding:6px 10px;text-align:left;}
th{background:#1a1d27;color:#9ad6ff;}
.meta{font-size:11px;color:#8b93a7;}
"""


def _card(entry: dict) -> str:
    return (
        "<div class='card'>"
        f"<div class='tag'>{html.escape(entry['label'])}</div>"
        f"<div class='text'>{html.escape(entry['text'])}</div>"
        f"<div class='sub'>seed {entry['seed']} / {entry['duration']:.2f} 秒</div>"
        f"<audio controls preload='none' src='{html.escape(entry['file'])}'></audio>"
        "</div>"
    )


def build_page(
    out_dir: Path,
    preset: dict,
    script: list[dict],
    settings: dict,
    metrics: dict | None = None,
) -> Path:
    ref = settings["reference"]
    cards = "".join(_card(entry) for entry in settings["clips"])

    metrics_html = ""
    if metrics:
        rows = "".join(
            f"<tr><td>{html.escape(m['label'])}</td><td>{m['f0']:.0f} Hz</td>"
            f"<td>{m['centroid']:.0f} Hz</td><td>{m['mfcc_sim']:.3f}</td></tr>"
            for m in metrics["items"]
        )
        metrics_html = (
            "<h2>客観指標（参考）</h2><table>"
            "<tr><th>感情</th><th>推定F0中央値</th><th>スペクトル重心</th><th>MFCC類似度</th></tr>"
            f"{rows}</table>"
            "<p class='meta'>基準音声とのMFCC平均のコサイン類似度です。話者埋め込みではないため、"
            "同一人物性の判定は聴感でお願いします。</p>"
        )

    model = preset["model"]
    env = preset["environment"]
    summary = {
        "status": preset["status"],
        "final_adoption": preset["final_adoption"],
        "caption": preset["caption"],
        "seed": preset["seed"],
        "seed_rule": preset["seed_rule"],
        "generation": preset["generation"],
        "model": model,
        "environment": env,
    }
    page = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<title>{html.escape(preset['name'])} 感情検証</title>
<style>{CSS}</style></head><body>
<h1>{html.escape(preset['name'])} — 感情・場面の再現性検証</h1>
<p class="lead">{html.escape(preset['caption'])}</p>
<p class="note">採用候補の保存と検証用です。設定はN4のまま変更していません。最終採用の確定はしていません。</p>
<h2>基準音声（N4 / seed {ref['seed']} / {ref['duration']:.2f}秒）</h2>
<div class="card">
  <audio controls preload='none' src='{html.escape(ref['file'])}'></audio>
  <p class="meta">SHA256: {html.escape(ref['sha256'])}</p>
</div>
<h2>感情・場面ごとの生成（caption・モデル・サンプリング設定は共通）</h2>
<div class="grid">{cards}</div>
{metrics_html}
<h2>保存された設定</h2>
<pre>{html.escape(json.dumps(summary, ensure_ascii=False, indent=2))}</pre>
</body></html>"""
    path = out_dir / "audition.html"
    path.write_text(page, encoding="utf-8")
    return path
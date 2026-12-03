# こいし

| ファイル | 内容 |
| --- | --- |
| `preset.json` | **採用プリセット（v1.2.1）**。理想形セリフの中央8秒を話者参照に固定 |
| `presets.json` | 旧来の探索用5パターン（`scripts/generate_voice_preview.py` 用） |
| `reference/koishi_ideal_mid8.wav` | 話者条件付け用の参照音声（理想形の4〜12秒） |
| `reference/koishi_ideal_full.wav` | 理想形セリフ全体（記録用） |

- `preset.json` はブリッジが読み込む正式設定。`presets.json` は試聴生成用の履歴で、ブリッジは使わない。
- 設定: `speaker_reference` / `cfg_scale_speaker=5.0` / `duration_scale=0.90` / `chunk_chars=90` / `reference_min_chars=30` / `short_text_duration_scale=1.0` / seed 20261130。
- 30文字未満の効果音（キス音・息・笑い）は話者参照をスキップし、K0相当の高域を保つ。
- 経緯は `../koishi_candidate_n4/README.md` と `../../outputs/timbre_final/2026-12-04_0045/report.md` を参照。
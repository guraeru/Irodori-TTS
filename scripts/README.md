# scripts

## ブリッジ運用

| スクリプト | 内容 |
| --- | --- |
| `start_bridge.bat` / `stop_bridge.bat` | 起動・停止（PID/ポート管理） |
| `bridge_status.bat` | 状態表示（`bridge_info.py`） |
| `bridge_tts_test.bat` / `.py` | 単発 `/tts` のスモークテスト |
| `wait_bridge_ready.py` | `/health` が ready になるまで待機 |
| `init_bridge_env.py` | `bridge/.env` の初期化 |
| `apply_firewall.*` / `install_*` | Tailscale用ファイアウォール・自動起動 |

## 音声候補の生成・採用（現行）

| スクリプト | 内容 |
| --- | --- |
| `generate_candidate_grid.py` | キャンペーンJSONから候補を生成（short/spark/reading、行別WAV、比較素材） |
| `character_candidate_page.py` | 候補の試聴HTMLビルダー |
| `adopt_candidate_voice.py` | 選んだ候補をプリセット＋registryへ反映（参照WAV対応） |

## こいし探索の履歴（旧フロー）

`generate_voice_preview.py` / `generate_voice_grid.py` / `voicedesign_grid_page.py` /
`generate_emotion_set.py` / `emotion_page.py` / `analyze_emotion_set.py` / `adopt_voice.py`
は、N4以前の探索・感情検証・採用に使った履歴用ツール。
`generate_voice_preview.py` の既定入力は `voices/koishi/presets.json`（復元済み）。
# 音声プリセットとレジストリ

ブリッジが公開する音声は `registry.json` だけで決まる（データ駆動）。
コード側にキャラクター固有の分岐は無い。

## ファイル構成

| パス | 内容 |
| --- | --- |
| `registry.json` | 公開するvoiceの唯一の定義（voice_id / 表示名 / status / preset） |
| `koishi/preset.json` | こいし（採用 v1.2.1・理想声参照あり。ブリッジの既定voice） |
| `koishi/reference/koishi_ideal_mid8.wav` | 理想形セリフの4〜12秒（話者条件付け用） |
| `koishi_candidate_n4/preset.json` | こいしN4の履歴（v1.0.0・参照なし。記録用） |
| `koishi/presets.json` | こいしの探索用プリセット（5パターン） |
| `marisa/preset.json` | 霧雨魔理沙（採用 T1c v1.0.2。話者参照あり） |
| `marisa_candidate/` | 魔理沙の試聴キャンペーン（採用済み・履歴） |
| `<voice_id>/preset.json` | 採用する確定プリセット |

## status

| status | 意味 | `/voices` | `/tts` |
| --- | --- | --- | --- |
| `adopted` | 正式採用。APIで利用可能 | 出る | 使える |
| `candidate` / `draft` | 試聴中。まだ公開しない | 出ない | 404 |

現在の採用は `koishi`（既定）と `marisa`。既定は `koishi` のまま。

## レジストリの形

```json
{
  "default_voice_id": "koishi",
  "voices": [
    {
      "voice_id": "koishi",
      "display_name": "古明地こいし",
      "description": "…",
      "status": "adopted",
      "preset_version": "1.2.1",
      "preset": "voices/koishi/preset.json",
      "tag": "koishi-n4"
    },
    {
      "voice_id": "marisa",
      "display_name": "霧雨魔理沙",
      "description": "…",
      "status": "adopted",
      "preset_version": "1.0.2",
      "preset": "voices/marisa/preset.json",
      "tag": "marisa"
    }
  ]
}
```

- `preset` はモデル・caption・seed・生成パラメータを含むJSON。
- `generation.chunk_chars` で1回の生成チャンク長を指定（既定90）。長文を1チャンクで生成すると約30秒の学習上限に近づき、12–16kHzの金属的なノイズが増える。こいし/魔理沙は90。
- `generation.reference_min_chars` を超える長さのテキストだけ話者参照を使う（こいし/魔理沙は30文字）。短い効果音は参照をスキップして高域の破裂音を保つ。
- `generation.short_text_duration_scale` は参照をスキップした短いテキストの尺補正（1.0）。
- `speaker_reference` をプリセットに入れると、そのWAVが話者条件付けに使われる（相対パスはプリセット基準）。
  - こいし v1.2.1 は理想形セリフの4〜12秒を参照。marisa v1.0.2（T1c）も参照あり。
  - こいしは `duration_scale: 0.90` で参照条件の尺伸びを補正。
  - 旧N4の `reference_wav` は記録用。条件付けには使わない。
- `tag` は互換用の `X-Voice` ヘッダー値（省略時は voice_id）。
- `preset_version` は採用設定の版。変更時は上げる。
- `IRODORI_BRIDGE_VOICES_REGISTRY` で別ファイルに差し替え可能。

## 新しいキャラクターの追加手順

1. キャンペーンJSONを作る（`voices/<name>_candidate/presets.json`）
   - `character` / `model` / `generation` / `seeds` / `scripts` / `candidates` / `comparison`
2. 候補を生成して試聴する
   ```bat
   .venv\Scripts\python.exe scripts\generate_candidate_grid.py --campaign voices\<name>_candidate\presets.json
   ```
   出力先の `audition.html` をブラウザで開く（既存採用音声との比較も同じページに入る）。
3. 選んだ候補を確定プリセット `voices/<voice_id>/preset.json` にする
   - `scripts/adopt_candidate_voice.py --run <試聴run> --candidate <ID> --variant v1 --seed <seed> ...`
   - 話者参照を使った候補なら `--ref-wav <条件付けに使ったWAV>` を付ける（`speaker_reference` として保存）
   - 感情・長文の追加検証を行い、問題なければ採用
4. `registry.json` にエントリを追加（`status: "adopted"`、`preset` を指定）
5. ブリッジを再起動 → `GET /voices` に自動で現れる

`default_voice_id` は明示的に変更しない限り `koishi` のまま。
新しいキャラクターを既定にしないこと。

## seed の扱い

- プリセットの `seed` はブリッジが1リクエスト内の全文で共通使用する（従来のこいしと同じ）。
- `generation.seed_stride` を設定した場合のみ、文（チャンク）ごとに `seed + 行番号 × stride` を使う。
- 試聴キャンペーンは `seed_stride = 1` 相当（各文 `seed_base + 行番号`）で生成している。
  採用時にこの挙動を再現したい場合だけ、確定プリセットへ `"seed_stride": 1` を入れる。

## voice_id の規則

- 小文字英数字と `_` `-`、1〜32文字（例: `koishi`, `marisa`）。
- 重複はレジストリ読み込み時にエラーになる。
- `adopted` なのに `preset` が無い/読めない場合も起動時エラー。
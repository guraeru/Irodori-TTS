# Muse 共有事項（Irodori-TTS Bridge）

最終更新: 2026-12-03

## 結論（Museでやること）

1. 起動時/設定表示時に `GET /voices` を取得し、選択肢を動的生成する
2. ユーザーが選んだ `voice_id` を **Muse側の設定として保存**する
3. 掛け合いは `POST /tts/batch` に**シーン全体を1回**で送る（単発の連打は非効率）
4. 単発の返信などは従来どおり `POST /tts` を使う
5. `voice_id` 省略時はサーバー既定（`koishi`）になる
6. 音声キャッシュのキーに `voice_id` を含める（本文が同じでも声が違う）

サーバーに「グローバルな音声設定」は無い。同時リクエストでも各リクエストの `voice_id` だけで声が決まる。

## 接続

- Tailnet内のみ。インターネット公開なし
- Base URL: `http://100.88.79.48:8765`
  - MagicDNS: `http://desktop-h970aq1.tail2646d4.ts.net:8765`
- 認証: `Authorization: Bearer <IRODORI_BRIDGE_API_KEY>`
  - 信頼IP `100.109.7.117`（管理者デバイス）からはBearer不要
  - APIキーは `bridge/.env` のみ。Museのリポジトリやログに書かない

## 現在の音声

| voice_id | 表示名 | 状態 | preset_version | 備考 |
| --- | --- | --- | --- | --- |
| `koishi` | 古明地こいし | adopted（既定） | 1.2.1 | 理想声参照あり・seed固定 |
| `marisa` | 霧雨魔理沙 | adopted | 1.0.2 | T1c。話者参照あり・seed 20261201 |

`default_voice_id` は `koishi`。`voice_id` を省略するとこいし。

> 2026-12-04: こいし v1.2.1。理想形セリフの声を話者参照に固定し、`duration_scale=0.90` で尺を維持。
> 30文字未満の効果音（キス音・息・笑い）は参照をスキップして高域を保つ。長文は `chunk_chars=90`。
> `X-Chunks` が2以上になる場合がある。Muse側の音声キャッシュは `preset_version` をキーに含めて旧版を破棄してください。

## API

### GET /voices

```json
{
  "default_voice_id": "koishi",
  "voices": [
    {
      "voice_id": "koishi",
      "display_name": "古明地こいし",
      "description": "明るく愛嬌のある少女の声。…",
      "status": "adopted",
      "preset_version": "1.2.1",
      "is_default": true
    },
    {
      "voice_id": "marisa",
      "display_name": "霧雨魔理沙",
      "description": "17歳くらいの明るく自然な少女の声。…",
      "status": "adopted",
      "preset_version": "1.0.2",
      "is_default": false
    }
  ]
}
```

- 返るのは `status: adopted` のみ
- 新キャラクターが採用されると、Muse側のコード変更なしでこの一覧に増える
- 表示は `display_name`、保存は `voice_id`

### POST /tts

```http
POST /tts
Authorization: Bearer <key>
Content-Type: application/json

{"text": "おはよう！今日もいい天気だぜ。", "voice_id": "marisa", "format": "ogg"}
```

| 項目 | 必須 | 説明 |
| --- | --- | --- |
| `text` | はい | 1〜2000文字 |
| `voice_id` | いいえ | 不明・未採用は404 |
| `style` | いいえ | 300文字以内。captionへの追記指示 |
| `format` | いいえ | `ogg`（既定）/ `wav` / `mp3` |

レスポンス: `audio/ogg`（Opus 48kHz モノラル）または `audio/wav`（PCM16）。
`X-Voice-Id` / `X-Voice-Preset-Version` / `X-Duration-Seconds` / `X-Chunks` で実際の設定が分かる。

### POST /tts/batch（掛け合い・推奨）

セグメント配列を1リクエストで送ると、サーバーが**声ごとにまとめて合成し、元の順序で1本に連結**して返す。
行ごとに `POST /tts` を繰り返すより大幅に速い（実測: 交互6行 11.84秒 → 5.92秒、約2.0倍）。

```http
POST /tts/batch
Authorization: Bearer <key>
Content-Type: application/json

{
  "segments": [
    {"text": "こいし！ 今日こそお兄ちゃんをよこすんだぜ！", "voice_id": "marisa"},
    {"text": "やだよぉ。お兄ちゃんは私の恋人だもん、渡さない", "voice_id": "koishi"},
    {"text": "むぅ……じゃあ勝負だ！", "voice_id": "marisa", "gap_after_ms": 500}
  ],
  "gap_ms": 250,
  "format": "ogg"
}
```

- レスポンス: 1本の音声（`audio/ogg` / `audio/mpeg` / `audio/wav`）
- 各セグメントの長さ・総尺・キャッシュ状況がヘッダーで分かる
  - `X-Segments`, `X-Segment-Durations`（カンマ区切り秒）, `X-Total-Duration`
  - `X-Cache: hits=N,misses=M`, `X-Segment-Cache: H/M...`
  - `X-Batches`（推論バッチ数）, `X-Compute-Seconds`, `X-Voice-Ids`
- 同一セグメント（text＋voice＋style＋プリセット）はキャッシュされ、再送・再起動後は推論なしで返る
- `gap_ms` 既定250ms。`gap_after_ms` で行ごとに上書き可（0〜5000）
- 同期処理なので、長編ではクライアントのタイムアウトを長め（例: 300秒）にする
  - 非同期ジョブ（`/jobs`）は第二段階。まずはバッチで十分効果あり
- 上限: 500セグメント（`IRODORI_BRIDGE_DIALOGUE_MAX_SEGMENTS`）

### GET /health

`ready` が `true` なら合成可能。`loading` 中は `503` を返すので、数秒待って1〜2回だけ再試行する。
`voice` は既定voiceの情報、`voices` は利用可能ID一覧。

## エラー時の扱い

| ステータス | 意味 | Muse側 |
| --- | --- | --- |
| 401 | Bearer不一致 | 再試行しない。設定確認 |
| 404 | voice_idが不明/未採用 | `/voices` を再取得し、既定voiceへフォールバック |
| 413 | 本文が長すぎる | 分割して再送 |
| 503 | モデルロード中 | 数秒待って1〜2回再試行 |

## 運用

- ブリッジ再起動後はモデルロードで約10〜30秒かかる（`/health` の `ready` を確認）
- 音声の追加・変更は `voices/registry.json` + プリセットJSON + 再起動で反映
- 同時実行はサーバー側で直列化される（音声ごとの設定混入はない）
- 明示的なレート制限は無い。短時間に大量送信しない

## 参考

- API詳細: `docs/muse_voice_api.md`
- ブリッジ仕様: `bridge/README.md`
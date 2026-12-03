# Muse ⇄ Irodori-TTS Bridge 連携仕様

Museから複数キャラクターの音声を切り替えて使うためのAPI契約。
**選択状態はMuse側が持ち、リクエストごとに `voice_id` を送る**。サーバーにグローバルな音声設定は無い。

## 基本フロー

1. 起動時（および再取得時）に `GET /voices` を呼び、選択肢を作る
2. ユーザーが選んだ `voice_id` をMuse側の設定として保存する
3. 読み上げ時に `POST /tts` へ `voice_id` を含めて送る
4. `voice_id` を省略した場合は `default_voice_id`（現在は `koishi`）が使われる

Muse側にキャラクター名やIDをハードコードしないこと。`/voices` の結果だけを表示に使えば、
サーバー側で新キャラクターを採用した瞬間から（Museの再ビルドなしで）選択肢に現れる。

## 認証

- Tailnet内からのアクセスのみ（ブリッジはTailscale IPにバインド）。
- 原則 `Authorization: Bearer <APIキー>`。
- `IRODORI_BRIDGE_TRUSTED_IPS` に登録された送信元IP（既定: `100.109.7.117`）はBearer不要。

## GET /voices

```http
GET http://100.88.79.48:8765/voices
Authorization: Bearer <key>
```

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

- 返るのは `status: adopted` の音声のみ（現在は koishi と marisa）。
- 2026-12-04: こいし v1.2.1（理想声参照＋`duration_scale=0.90`、`chunk_chars=90`、30文字未満は参照スキップ）。`X-Chunks` が2以上になる場合がある。旧版音声のキャッシュは破棄する。
- `display_name` をUIのラベルに、`voice_id` を保存値に使う。
- キャッシュする場合は、設定画面を開いたとき・アプリ起動時に再取得する程度でよい。

## POST /tts

```http
POST http://100.88.79.48:8765/tts
Authorization: Bearer <key>
Content-Type: application/json

{
  "text": "おはよう！今日もいい天気だぜ。",
  "style": "明るく元気に",
  "format": "ogg",
  "voice_id": "koishi"
}
```

| 項目 | 必須 | 説明 |
| --- | --- | --- |
| `text` | はい | 1〜2000文字 |
| `style` | いいえ | そのvoiceのcaptionに追記する演技指示（300文字以内） |
| `format` | いいえ | `ogg`（既定）/ `wav` / `mp3` |
| `voice_id` | いいえ | 省略時は既定voice。不明・未採用IDは404 |

レスポンスは音声バイナリ（`audio/ogg` または `audio/wav`）。
`X-Voice-Id` / `X-Voice-Preset-Version` / `X-Seed` / `X-Duration-Seconds` / `X-Chunks` ヘッダーで実際に使われた設定が分かる。

### POST /tts/batch（掛け合い）

シーン全体を1リクエストで送る。サーバーが声ごとにグループ化してバッチ合成し、元の順序で1本に連結する。

```json
{
  "segments": [
    {"text": "おはよう！", "voice_id": "koishi"},
    {"text": "おう、おはよう！", "voice_id": "marisa", "gap_after_ms": 400}
  ],
  "gap_ms": 250,
  "format": "ogg"
}
```

- レスポンスは単一音声。`X-Segment-Durations` / `X-Total-Duration` / `X-Cache` / `X-Batches` で内訳が分かる
- 同一セグメントはキャッシュされ、再送・再起動後は推論なし
- 実測: 交互6行 11.84秒 → 5.92秒（約2.0倍）
- 詳細・運用値は `docs/muse_handoff.md` を参照

### エラー

| ステータス | 意味 | Muse側の扱い |
| --- | --- | --- |
| 401 | Bearer不一致 | 設定を確認。再試行しない |
| 404 | `voice_id` が不明/未採用 | `/voices` を再取得し、既定voiceへフォールバック |
| 413 | 本文が長すぎる | 分割して再送 |
| 503 | モデルロード中 | 数秒待って1〜2回だけ再試行 |

## 実装例（Python / urllib）

```python
import json
import urllib.request

BASE = "http://100.88.79.48:8765"
HEADERS = {"Authorization": "Bearer <key>"}


def list_voices() -> dict:
    request = urllib.request.Request(f"{BASE}/voices", headers=HEADERS)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def synthesize(text: str, voice_id: str, style: str | None = None) -> bytes:
    payload = {"text": text, "voice_id": voice_id, "format": "ogg"}
    if style:
        payload["style"] = style
    request = urllib.request.Request(
        f"{BASE}/tts",
        data=json.dumps(payload).encode("utf-8"),
        headers={**HEADERS, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()
```

## 実装例（JavaScript）

```js
const BASE = "http://100.88.79.48:8765";
const headers = { Authorization: "Bearer <key>" };

async function listVoices() {
  const response = await fetch(`${BASE}/voices`, { headers });
  return response.json(); // { default_voice_id, voices: [...] }
}

async function speak(text, voiceId, style) {
  const response = await fetch(`${BASE}/tts`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice_id: voiceId, style, format: "ogg" }),
  });
  if (!response.ok) throw new Error(`tts failed: ${response.status}`);
  return new Blob([await response.arrayBuffer()], { type: "audio/ogg" });
}
```

## Muse側で守ること

- `voice_id` はリクエスト単位で送る（サーバー設定を書き換えない）。
- 音声キャッシュのキーに `voice_id` を含める（本文が同じでも声が違う）。
- 選択中の `voice_id` が `/voices` から消えた場合は既定voiceへフォールバックする。
- 同時リクエスト時も、各リクエストが自分の `voice_id` のプリセットだけを使う（サーバー側で保証済み）。
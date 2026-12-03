# Irodori-TTS Tailscale Bridge

Tailnet内からだけ呼べる小さなTTSブリッジ。既定声は採用候補 **N4**（`voices/koishi_candidate_n4/preset.json`）。
インターネット公開（Funnel/Serve）は使わない。

## かんたん起動（おすすめ）

1. デスクトップの **「Irodori-TTS Bridge」** をダブルクリック
2. 黒い画面に **「起動しました。」** とURLが出るまで待つ（初回はモデル読み込みで約20秒）
3. 画面は閉じてよい（バックグラウンドで稼働）

リポジトリ直下からでも同じです:

```bat
run_bridge.bat
```

- 停止: `stop_bridge.bat`
- 状態確認: `bridge_status.bat`（MagicDNS・IP・`/health` を表示）
- Windowsログオン時は自動起動（スタートアップ登録済み）
- APIキーは画面に表示されない（`bridge\.env` のみ）

## 構成

| ファイル | 役割 |
| --- | --- |
| `config.py` | `.env` 読み込み、Tailscale IP自動検出、パス解決 |
| `registry.py` | `voices/registry.json` 読み込み。voice_id→プリセットの対応（データ駆動） |
| `runtime_pool.py` | モデル構成ごとの `InferenceRuntime` を遅延ロードして再利用 |
| `state.py` | 共有状態（設定・レジストリ・runtime・キャッシュ・認証） |
| `schemas.py` | `/tts` と `/tts/batch` のPydanticモデル |
| `api_meta.py` | `/health`・`/voices` |
| `api_tts.py` | 単発 `/tts` |
| `api_dialogue.py` | 掛け合い `/tts/batch` |
| `dialogue.py` | 掛け合いの声ごとグループ化・バッチ合成・元の順序へ復元 |
| `tts_cache.py` | セグメントPCMキャッシュ（メモリLRU＋ディスク永続） |
| `text.py` | 文境界でのチャンク分割 |
| `audio.py` | WAV / Ogg Opus / MP3 エンコード、PCM連結 |
| `voice.py` | プリセット読み込み、caption合成、チャンク合成 |
| `auth.py` | Bearer認証と信頼IP例外 |
| `server.py` | FastAPIアプリの組み立て（router登録・起動・ログmiddleware） |
| `run.py` | Tailscale IPにバインドしてuvicorn起動、PIDファイル管理 |
| `.env` | APIキー等（**Git管理外**） |

## セキュリティ設計

- 待受: Tailscale IPv4（`100.88.79.48`）のみ。`0.0.0.0` では待たない。
- ファイアウォール: TCP 8765、リモート `100.64.0.0/10` のみ許可（`scripts/apply_firewall.bat`）。
- 認証: `Authorization: Bearer <APIキー>`。`/health`・`/voices`・`/tts` のすべてで必須。
- 例外: 信頼IPリスト（既定 `100.109.7.117` = 管理者のTailscaleデバイス）からのリクエストはBearerチェックをスキップ。
  - 設定は `IRODORI_BRIDGE_TRUSTED_IPS`（カンマ区切り）。空文字にすると例外は無効化され、全リクエストでBearer必須。
  - スキップ時は `auth bypassed for trusted ip client=... path=...` をログに残す。
- APIキーは `bridge/.env` のみ。ログ・PID・レポートには出さない。
- アクセスログはメソッド・パス・状態・時間・クライアントIPのみ。本文とキーは記録しない。
- Funnel/Serveは未設定（`tailscale funnel status` → No serve config）。

## 起動・停止

```bat
scripts\start_bridge.bat
scripts\stop_bridge.bat
```

- 起動時はTailscale IPを確認し、PIDを `bridge\bridge.pid` に保存。
- ログオン時自動起動: `scripts\install_bridge_startup.bat`（スタートアップにショートカット作成）
- 自動起動の解除: `scripts\uninstall_bridge_startup.bat`
- ログ: `logs\bridge_YYYY-MM-DD.log`

## エンドポイント

### GET /health

ヘッダー: `Authorization: Bearer <key>`（信頼IPリスト内のクライアントは省略可）

```json
{
  "status": "ready",
  "ready": true,
  "loading": false,
  "error": null,
  "voice": {
    "registered": true,
    "voice_id": "koishi",
    "name": "こいし（理想声参照・安定化 v1.2.1）",
    "display_name": "古明地こいし",
    "preset": "voices/koishi/preset.json",
    "preset_version": "1.2.1",
    "reference": "voices/koishi/reference/koishi_ideal_mid8.wav",
    "seed": 20261130
  },
  "default_voice_id": "koishi",
  "voices": ["koishi", "marisa"],
  "model": {
    "hf_checkpoint": "phasefield-audio/Irodori-TTS-v4.1-Anime",
    "revision": "6b259f5baa5e236b3d14cbd1f8555ca87d92b530",
    "base_checkpoint": "Aratako/Irodori-TTS-v4.1-Small",
    "codec_repo": "Aratako/Semantic-DACVAE-Japanese-32dim",
    "codec_revision": "47376ee24834d7a05a48ebabfe3cde29b3c5e214",
    "irodori_code_commit": "f01c08cd40c0afa62a862439a5de12f6dcf62054"
  },
  "response_format": "opus",
  "uptime_seconds": 35.0
}
```

モデルロード中は `status: "loading"` / `ready: false`（HTTP 200）。失敗時は `status: "error"`。

### GET /voices

利用可能な**採用済み**voiceの一覧。Museはこの結果から選択肢を作る（キャラクター追加時にMuse側の変更は不要）。

ヘッダー: `Authorization: Bearer <key>`（信頼IPリスト内のクライアントは省略可）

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

`status` が `adopted` 以外（試聴中の候補など）は一覧に含まれない。`/tts` で指定しても404になる。

### POST /tts

ヘッダー:
- `Authorization: Bearer <key>`（信頼IPリスト内のクライアントは省略可）
- `Content-Type: application/json`

リクエスト:

```json
{
  "text": "読み上げる本文",
  "style": "明るく元気に、いたずらっぽく",
  "format": "ogg",
  "voice_id": "koishi"
}
```

| 項目 | 型 | 必須 | 説明 |
| --- | --- | --- | --- |
| `text` | string | はい | 1〜2000文字 |
| `style` | string | いいえ | 300文字以内。そのvoiceのcaptionに追記する演技・感情の指示 |
| `format` | `"ogg"` / `"opus"` / `"mp3"` / `"wav"` | いいえ | `ogg`/`opus` は Opus、`mp3` はMP3 96kbps。既定は `.env` の `opus` |
| `voice_id` | string | いいえ | 省略時は `default_voice_id`（現在は `koishi`）。未採用・不明なIDは404 |

レスポンス:
- `audio/ogg`（Opus 48kHz モノラル、既定）または `audio/wav`（PCM16）
- ヘッダー: `X-Voice`（互換タグ。こいしは従来どおり `koishi-n4`）, `X-Voice-Id`, `X-Voice-Preset`, `X-Voice-Preset-Version`, `X-Seed`, `X-Audio-Format`, `X-Duration-Seconds`, `X-Chunks`
- 長文は `generation.chunk_chars`（既定90文字）で分割して合成し、0.12秒の無音で連結。100文字超を1チャンクで生成すると、モデルの学習上限に近づき金属的な高域ノイズが出ることがある。
- seedは声質安定のため固定（プリセット値）。`generation.seed_stride` がある場合のみ文ごとに加算（既存こいしは0＝従来と同じ）

### POST /tts/batch（掛け合い一括生成）

セグメント配列を1リクエストで受け取り、**声ごとにグループ化 → バッチ合成 → 元の順序で連結**して1ファイルで返す。
交互の掛け合いでもGPUをまとめて使えるため、行ごとの `POST /tts` より大幅に速い。

```json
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

| 項目 | 必須 | 説明 |
| --- | --- | --- |
| `segments[].text` | はい | 1〜2000文字 |
| `segments[].voice_id` | いいえ | 省略時は既定voice |
| `segments[].style` | いいえ | 300文字以内 |
| `segments[].gap_after_ms` | いいえ | そのセグメント後の無音（0〜5000、`gap_ms` を上書き） |
| `gap_ms` | いいえ | セグメント間の無音（既定250、0〜5000） |
| `format` | いいえ | `ogg` / `opus` / `mp3` / `wav` |

レスポンス: 単一音声ファイル（`audio/ogg` / `audio/mpeg` / `audio/wav`）。

| ヘッダー | 内容 |
| --- | --- |
| `X-Segments` | セグメント数 |
| `X-Segment-Durations` | 各セグメントの長さ（秒、カンマ区切り） |
| `X-Total-Duration` | 総尺（秒） |
| `X-Cache` | `hits=N,misses=M` |
| `X-Segment-Cache` | セグメントごとの `H`（hit）/`M`（miss） |
| `X-Batches` | 実際の推論バッチ数 |
| `X-Compute-Seconds` | サーバー側の処理秒数 |
| `X-Voice-Ids` | 使用voiceの一覧 |
| `X-Audio-Format` | 実際の音声形式 |

- セグメントは**声ごと**にまとめてバッチ合成し、最後に元の順序へ戻す（順序・声の混入なし）。
- 同一セグメント（text＋voice＋style＋プリセット）はディスク/メモリにキャッシュされ、再送・再起動後は推論なしで返る。
- 実測（交互6行・短文）: 単発6回 11.84秒 → バッチ1回 5.92秒（約2.0倍）。
- 同期処理のため、長編ではクライアントのタイムアウトを長めにする（非同期ジョブは今後）。

## 音声レジストリ（データ駆動）

`voices/registry.json` が「ブリッジが公開する声」の唯一の定義。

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
    }
  ]
}
```

- `preset` はモデル・caption・seed・生成パラメータを持つプリセットJSON。
- `generation.chunk_chars` で1回の生成チャンク長を指定できる（既定90）。長文を1チャンクで生成するとモデルの学習上限（約30秒）に近づき、12–16kHzの金属的なノイズが増えるため、90以下を推奨。
- `generation.duration_scale` で尺を補正できる。話者参照を使うと尺が伸びるため、こいしは0.90で理想形の約15秒を維持。
- `generation.reference_min_chars`（既定0）を超える長さのテキストだけ話者参照を使う。短い効果音（キス音・息・笑いなど）は参照をスキップし、高域の破裂音を保つ。
- `generation.short_text_duration_scale` は参照をスキップした短いテキストの尺補正（こいし/魔理沙は1.0）。
- `speaker_reference` があるプリセットは、そのWAVを話者条件付けに使う（相対パスはプリセット基準）。
  - こいし v1.2.1 は理想形セリフの4〜12秒を参照。marisa v1.0.2（T1c）も参照あり。
  - 旧N4プリセットの `reference_wav` は記録用メタ情報で、条件付けには使わない。
- `status: adopted` のものだけが `/voices` と `/tts` で利用できる。
- 新しいキャラクターは **プリセットJSON + registryエントリ** の追加だけで反映（コード変更・再ビルド不要、再起動のみ）。
- 同じモデル構成のvoiceは `RuntimePool` が1つの `InferenceRuntime` を共有するため、切替時にモデルを再ロードしない。
- `IRODORI_BRIDGE_VOICES_REGISTRY` でレジストリパスを変更可。registryが無い場合は従来の `IRODORI_BRIDGE_PRESET` 単一音声にフォールバック。
- `IRODORI_BRIDGE_DEFAULT_VOICE` を設定すると既定voiceを上書きできる（未採用IDは無視）。

## 動作確認

```bat
.venv\Scripts\python.exe scripts\bridge_info.py
scripts\bridge_tts_test.bat
```

- `bridge_info.py`: 接続情報と `/health` の内容を表示（キーは表示しない）
- `bridge_tts_test.bat`: `/tts` を1回実行し、`outputs\bridge_test\tts_test.ogg` を保存
- 形式確認: `ffprobe -v error -show_entries stream=codec_name,sample_rate,channels -of default=nw=1 outputs\bridge_test\tts_test.ogg`

## バッチ・キャッシュ設定

| 環境変数 | 既定 | 説明 |
| --- | --- | --- |
| `IRODORI_BRIDGE_CHUNK_CHARS` | 90 | プリセットに `generation.chunk_chars` が無い場合の分割長 |
| `IRODORI_BRIDGE_DIALOGUE_MAX_SEGMENTS` | 500 | `/tts/batch` の最大セグメント数 |
| `IRODORI_BRIDGE_DIALOGUE_BATCH_SIZE` | 4 | 1回の推論バッチにまとめる最大数（VRAMに応じて調整） |
| `IRODORI_BRIDGE_DIALOGUE_GAP_MS` | 250 | 既定のセグメント間無音 |
| `IRODORI_BRIDGE_TTS_CACHE` | on | `off`/`0` でキャッシュ無効 |
| `IRODORI_BRIDGE_TTS_CACHE_DIR` | `outputs/tts_cache` | ディスクキャッシュ先 |
| `IRODORI_BRIDGE_TTS_CACHE_MAX_ITEMS` | 512 | メモリLRUの最大件数 |

キャッシュキーは「プリセット指紋（caption/seed/generation/model/参照WAV）+ voice_id + style + text」。
プリセットを更新すると自動的に別キーになる。不要になったら `outputs/tts_cache` を削除してよい。

## トラブルシュート

- `401`: Bearerトークン不一致。`bridge\.env` の `IRODORI_BRIDGE_API_KEY` を確認（表示はローカルのみ）。信頼IP以外から叩いていないかも確認。
- `404` (`unknown voice_id`): `GET /voices` で返るIDのみ指定可能。プリセット追加後はブリッジ再起動が必要。
- `503`: モデルロード中。`/health` の `loading` を確認して再試行。
- 一部が金属的/通話っぽい: 長文を1チャンク（約25〜30秒）で生成すると発生しやすい。プリセットの `generation.chunk_chars` を90以下にする（既定90）。
- 起動直後に落ちる: `logs\bridge_*.log` を確認。Tailscale未ログインだと `tailscale ip -4` が空になる。
- ポート競合: `netstat -ano | findstr :8765` で既存プロセスを確認し、`scripts\stop_bridge.bat` で停止。
- TTSのたびに黒いCMDが一瞬出る: ffmpegの子プロセスが原因。`bridge/audio.py` で `CREATE_NO_WINDOW` + 非表示 `STARTUPINFO` を指定し、Chocolateyのshimではなく実体の `ffmpeg.exe` を優先している。`run_bridge.bat` のコンソールは起動確認用なので、起動後に閉じてよい（常駐は `pythonw.exe`）。
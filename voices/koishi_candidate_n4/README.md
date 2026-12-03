# こいし（N4 正式採用候補）

`N4：無邪気＋不思議な間` を**採用候補**として独立保存したプリセット。
最終採用の確定はしていない。既定声 `../koishi/presets.json` と `../koishi/adopted.json` は未変更。

## 保存内容

| パス | 内容 |
| --- | --- |
| `preset.json` | caption全文・seed・全生成パラメータ・モデル版・環境・参照WAVのハッシュ |
| `reference/N4_full_20261130.wav` | 生成済みN4音声のコピー（元ファイルは不変） |
| `script_emotions.json` | 感情検証用の10セリフ |
| `../../outputs/candidate_n4_verification/<日時>/` | 感情別WAV・`settings.json`・`metrics.json`・`audition.html` |

## 固定設定（N4）

- caption: `明るく愛嬌のある少女の声。無邪気で好奇心旺盛、いたずらっぽく楽しそうに話す。軽やかで弾力のある発声。ときどき不思議で、つかみどころのない間が混じる。`
- seed: `20261130`（各文 = seed_base + 行番号）
- steps: 40 / linear / fp32
- CFG: text 3.0, caption 3.5, independent, min_t 0.5 / max_t 1.0
- duration_scale 1.0 / trim_tail true / 参照音声なし（VoiceDesign）
- model: `phasefield-audio/Irodori-TTS-v4.1-Anime`
  - revision `6b259f5baa5e236b3d14cbd1f8555ca87d92b530`
  - base `Aratako/Irodori-TTS-v4.1-Small`
  - codec `Aratako/Semantic-DACVAE-Japanese-32dim` @ `47376ee24834d7a05a48ebabfe3cde29b3c5e214`
  - Irodori-TTS code `f01c08cd40c0afa62a862439a5de12f6dcf62054`
- 環境: Python 3.10.10 / torch 2.10.0+cu128 / CUDA 12.8 / RTX 3090 / driver 610.88

## 感情検証の再実行

```bat
scripts\run_emotion_set.bat
.venv\Scripts\python.exe scripts\analyze_emotion_set.py --run outputs\candidate_n4_verification\<日時>
```

`analyze_emotion_set.py` は基準音声とのMFCC類似度・F0・重心を `metrics.json` に保存し、
試聴ページを指標付きで再生成する。

## 感情・場面の検証（2026-11-30 21:34）

出力: `outputs/candidate_n4_verification/2026-11-30_2134/`

- 10セリフ（日常会話/喜び/いたずら/驚き/不満/悲しみ/不思議/戦闘/小さな笑い/大笑い）
- **設定はN4のまま**。変更はセリフと行番号分のseedのみ（20261130〜20261139）
- 出力: 48 kHz / モノラル / PCM16

| 感情 | 推定F0 | 重心 | MFCC類似度 | 長さ |
|---|---|---|---|---|
| 日常会話 | 328 Hz | 979 Hz | 0.996 | 5.40s |
| 喜び | 295 Hz | 1334 Hz | 0.985 | 6.36s |
| いたずら | 372 Hz | 1062 Hz | 0.996 | 8.72s |
| 驚き | 328 Hz | 955 Hz | 0.996 | 4.92s |
| 不満 | 291 Hz | 933 Hz | 0.989 | 6.28s |
| 悲しみ | 322 Hz | 1426 Hz | 0.996 | 6.92s |
| 不思議な発言 | 324 Hz | 882 Hz | 0.992 | 10.88s |
| 戦闘時の掛け声 | 314 Hz | 1761 Hz | 0.991 | 6.48s |
| 小さな笑い | 303 Hz | 827 Hz | 0.994 | 5.16s |
| 大笑い | 294 Hz | 1161 Hz | 0.992 | 5.52s |

MFCC平均のコサイン類似度は全感情で 0.985〜0.996。話者埋め込みではないため、
同一人物性の最終判断は聴感で行う。戦闘時は重心が高く（1761Hz）、悲しみは息混じり（1426Hz）で、
感情による音響変化は出ている。

## 安定化検証と採用 v1.1.0（2026-12-03 22:17）

`stabilize.json` で、読み上げごとの声質ばらつきの原因を切り分けた。

- ページ: `outputs/candidate_auditions/koishi_stabilize_2026-12-03_2217/audition.html`
- K0：参照なし・seed固定（従来）
- K1：参照なし・行ごとseed
- K2：参照音声あり・seed固定
- K3：参照音声あり・行ごとseed

| 条件 | 感情MFCC | 朗読MFCC | 朗読F0ばらつき | 朗読重心 |
| --- | --- | --- | --- | --- |
| K0 | 0.9865 | 0.9901 | 21.2 Hz | 1320 Hz |
| K1 | 0.9873 | 0.9898 | 29.3 Hz | 1114 Hz |
| K2 | **0.9910** | **0.9936** | **13.7 Hz** | 1629 Hz |
| K3 | 0.9892 | 0.9903 | 25.7 Hz | 1273 Hz |

- **seedをずらしても改善しない**（K1）。原因はseedではなく、参照音声の有無だった。
- K2は最も安定（MFCC 0.9936、F0ばらつき13.7Hz）だが、明るい帯域に寄るため**今回は不採用**。
- ユーザー判断により、こいしは **K0（参照なし・seed固定）を維持**。`voices/koishi_candidate_n4/preset.json` のまま。
- K2の検証データとページは履歴として残す（`voices/koishi/` は削除済み）。
- 旧 `reference_wav` は条件付けに使わない（`speaker_reference` のみ有効）。

## 理想声参照 v1.2.0（2026-12-04）

テキストによる声質変化を抑えるため、理想形セリフの中央8秒を話者参照に固定した。

- 理想形: 「ふふ、知ってたよ。無意識に分かっちゃうもん。…でも最後に勝つのは私だよ、お兄ちゃん」
- 参照: `voices/koishi/reference/koishi_ideal_mid8.wav`（理想形の4〜12秒）
- 設定: `speaker_reference` / `cfg_scale_speaker=5.0` / `duration_scale=0.90` / `chunk_chars=90`
- 結果（理想との平均距離 / テキスト間一致）:
  - 参照なし: 0.003542 / 0.994553
  - 採用条件: **0.001057 / 0.997253**
  - 理想形の尺: 14.96秒（K0 15.0秒）
- ページ: `outputs/timbre_final/2026-12-04_0045/index.html`
- 旧N4プリセットは履歴として残す。

## 注意

- 参照WAVはコピー。元の `outputs/voice_preview_cute_r4/.../N4_full_20261130.wav` は変更していない。
- 感情検証では **caption・モデル・サンプリング設定を変更しない**。変えるのはセリフと行番号分のseedのみ。
- 本プリセットは採用候補であり、最終採用や既定声の変更ではない。
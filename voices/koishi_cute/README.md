# こいし（少女ボイス候補）— 探索用ワークスペース

アニメに登場する可愛らしい少女の声を目指す**探索用**プリセット。
`Irodori-TTS-v4.1-Anime` の VoiceDesign（caption のみ）で生成する。

> [!IMPORTANT]
> ここは候補探索用であり、**既定声は変更しない**。
> 既定声は `../koishi/presets.json`、採用確定は `../koishi/adopted.json`。
> このフォルダの候補を採用するまで、既定設定には触れない。

## 構成

| パス | 内容 |
| --- | --- |
| `presets.json` | コンセプト・避ける声質・生成パラメータ・seed・候補A〜E（各2 caption） |
| `../../scripts/generate_voice_grid.py` | グリッド生成スクリプト |
| `../../scripts/voicedesign_grid_page.py` | 試聴HTMLビルダー |
| `../../scripts/run_grid.bat` | バックグラウンド実行ラッパー |
| `../../outputs/voice_preview_cute/<日時>/` | WAV・`settings.json`・`audition.html` |

## 生成内容

- **グリッド**: 候補5 × caption 2種 × seed 3種 = 30クリップ（3文の共通セリフ）
- **フル**: 候補ごとに caption `a1` / 最初のseed で7文（前回と同じ文章）
- **絵文字版**: 候補ごとに公式絵文字アノテーション（😊😏😠🥺）付き3文
- seed は全候補共通。各文の seed = `seed_base + 行番号`（行番号は0始まり）
- caption 以外の条件（model / steps / CFG / precision / schedule / duration）は全クリップ同一

## 実行

```bat
scripts\run_grid.bat
```

個別に試す場合:

```bat
.venv\Scripts\python.exe scripts\generate_voice_grid.py --candidates A C --seeds 20261130 424242 --only short
```

出力先の `audition.html` をブラウザで開く。caption・seed・生成設定はページ内に併記される。

## 最新の実行結果（2026-11-30）

出力: `outputs/voice_preview_cute/2026-11-30_2028/`

- 40クリップ = short 30（5候補 × 2caption × 3seed） + full 5 + emoji 5
- 形式: 48 kHz / モノラル / PCM16、計測ピッチ中央値 **313〜324 Hz**
  （前回の成人女性版は 238〜287 Hz。YIN・fmin120/fmax450で計測）
- seed を変えても音声長は同一（duration predictor は text と caption に依存）
- 既定声 `../koishi/presets.json` と `../koishi/adopted.json` は未変更

## R2: 方向性比較（2026-11-30 20:44）

前回「ピッチが高いだけ」と評価されたため、**高さを指示する語を排除**し、
声質・発声・演技の記述に置き換えた5方向。CFG caption は自然さ重視で 4.0 → 3.5。

- 出力: `outputs/voice_preview_cute_r2/directions_2026-11-30/`
- 構成: 5候補 × 2 seed（`20261130` / `424242`）× 7文 = 10クリップ
- seed `20261130` は前回までと同一ノイズ条件（比較用）
- 方向性: A 丸い声質 / B いたずら演技 / C 透明感と間 / D 笑顔と感情 / E 自然体・地声

```bat
scripts\run_grid.bat --presets voices\koishi_cute\directions_r2.json --only full --full-per-seed --out-dir outputs\voice_preview_cute_r2\directions_2026-11-30
```

## R3: 基準Eの低音調整（2026-11-30 21:13）

基準: `E v1 / seed 20261130 / 39.44秒`（コピーのみ、SHA256一致を確認）。

- 出力: `outputs/voice_preview_cute_r3/e_tuning_b_2026-11-30/`
- 6候補 = REF（E） + V1〜V5。**すべて同一条件**（CFG caption 3.5・参照なし・seed 20261130・7文）
- 実測（YIN 120–450Hz, 15秒）: **-6.9%〜-13.8%** のピッチ低下
  - V3: -6.9% / 重心937Hz（低音化の中で最も抜けが良い）
  - V5: -13.8% / 重心536Hz（最も低い）
  - V1: -9.1% / 531Hz、V2: -6.9% / 471Hz、V4: -7.9% / 427Hz（柔らかい/暗め）
- 知見: 「低い声」を明示するとピッチは下がるが、高域も大きく落ちる（重心 1419→430〜940Hz）。
  明瞭さ・抜けの良さを足すと重心が上がる（V3）。
- 参照音声（E）＋低音captionは、参照の声質が勝ってピッチが下がらなかった（S1 -2.4% / S2 -3.2%＝わずかに上昇）。
  そのため最終6候補は caption のみ・同一条件とした。

## R4: 明るい愛嬌の少女ボイス（2026-11-30 21:24）

要望「明るく愛嬌のある自然なアニメ少女。中高音域で刺さらないが明瞭・抜けの良い。軽やかで弾力。生意気・いたずら・気まぐれ。こもり/過度な高音/ささやき/ゆったりは避ける」に沿って、
前回V3を基準（BASE）に5案を生成。**全候補で同一条件**（CFG caption 3.5・参照なし・seed 20261130・7文）。

- 出力: `outputs/voice_preview_cute_r4/target_2026-11-30/`
- 6候補 = BASE（前回V3） + N1〜N5

| ID | 狙い | F0 | BASE比 | 重心 | 2–4k | 4–8k | 長さ |
|---|---|---|---|---|---|---|---|
| BASE | 前回V3 | 288 Hz | ±0% | 937 Hz | 7.1% | 3.8% | 41.28s |
| N1 | 明るい愛嬌＋明瞭バランス | 303 Hz | +5.3% | 918 Hz | 7.5% | 1.9% | 39.40s |
| N2 | 生意気・いたずら＋軽快 | 307 Hz | +6.9% | 1171 Hz | 10.3% | 4.2% | 37.84s |
| N3 | 抜けの良さ・明瞭さ重視 | 285 Hz | +0.8% | 863 Hz | 7.9% | 1.7% | 38.84s |
| N4 | 無邪気＋不思議な間 | 313 Hz | +8.8% | 1278 Hz | 9.9% | 6.0% | 39.36s |
| N5 | 活発・気まぐれ＋豊かな抑揚 | 317 Hz | +10.4% | 1349 Hz | 13.2% | 4.9% | 39.68s |

- N2 は明瞭さ（2–4k 10.3%）と速さ（37.84s）のバランス型。
- N1 は高域の余韻が少なく（4–8k 1.9%）、刺さりを抑えたい場合の候補。
- N3 はBASEよりわずかに低く、最も高域が少ない（4–8k 1.7%）。
- N4/N5 はREFに近い明るさ（重心1278/1349Hz）。「過度な高音」に感じる可能性あり。

## 参照音声（公式機能）を使う場合の計画

caption だけで声質が定まらない場合、公式の style-controlled voice cloning を使う。

1. 方向性が採用された候補から、短いクリーンなクリップを3〜4本（合計30秒程度）選ぶ
2. `--ref-wavs` で参照し、caption は「演技・感情」だけを記述する
   （公式推奨: 参照音声＝声のアイデンティティ、caption＝感情・話し方）
3. 参照と矛盾する caption は音質劣化や条件の綱引きを起こすため避ける

注意: 参照音声があってもピッチが上がるという未回答のIssue報告（#9）がある。
参照は「声質の固定」には有効だが、ピッチの完全な制御は保証されない。

## 注意

- 絵文字アノテーションは公式対応だが再現性にばらつきがある（公式Issue #35）。
  採用判断は caption × seed のグリッドを主、絵文字版を参考とする。
- SilentCipher 透かしが自動適用され、内部で 48k→44.1k→48k のリサンプルが入る（公式挙動）。

## 使用している公式パラメータ

`infer.py` / `ioridi_tts.inference_runtime.SamplingRequest` に実装されているものだけを使用:

- `caption`（VoiceDesign）, `no_ref`（参照音声なし）
- `seed`, `num_steps`, `t_schedule_mode`, `cfg_scale_text`, `cfg_scale_caption`,
  `cfg_guidance_mode`, `cfg_min_t`, `cfg_max_t`, `duration_scale`, `trim_tail`
- `model_precision` / `codec_precision`（fp32）

ピッチ変更処理や独自の音響加工は行っていない。絵文字はモデル公式の
スタイル制御（`EMOJI_ANNOTATIONS.md`）に基づく。
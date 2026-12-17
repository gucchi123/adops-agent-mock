# adops-agent-mock — ROASを信じない広告予算AIエージェント (架空・手元のみ)

架空の通販会社 **株式会社シロツメ寝具** の 12 週の運用を、模擬広告媒体 (5 媒体 6 枠) で動かす
教材キット。管理画面の ROAS を疑い、**増分**（広告のおかげで増えた分）を確かめてからしか予算を
動かさず、上限・承認・異常で止まる AI エージェントを実装する。最後に、同じモデル・同じ 30 の
判断の場面で、素のAI／文脈を足したAI／読み取りの道具を持つエージェント／守りつき の 4 条件を、
シミュレーターの**真の増分**とコードの採点で比べる足場 (`experiment/`) を置く。

> すべて架空。外部サービスは使わない。127.0.0.1 のみ・ポート 8830/8831 のみに bind する。
> シミュレーターの数字は「この世界をこう作った」値で、現実の媒体の効果ではない。
> `mock` は筋書きで動き、**性能の証拠ではない**。本物のモデルの性能は P14 の実測でしか測らない。

## 重要な設計のきまり

- **MMM は回さない・当てはめない。** `data/mmm_priors.json` を既刊 MMM の出力という体裁の
  入力として**受け取るだけ** (`adops/evidence.py`)。反応曲線を当てはめ直すこともしない。
- **エージェントは提案だけ。媒体 API への書き込み権限を持たない。** 人の承認の後、実行役
  (`adops/executor.py`) が書く**模擬**。`/v1/{media}/budgets` への POST は 403。
- **「動かさない (hold)」は一級の判断。** 凍結・学習中・証拠なしの週は据え置きが既定。
  成績は oracle（天井）と 据え置き（床）の **2 本の基準線**で読む。
- **採点はコードだけ。** AI の自己申告・AI の判定役は使わない。正解表 (`scoring/gold/`) は
  AI の作業ディレクトリ (`data/`) の外に置き、読み取りツールからも触れない。
- **標準ライブラリだけ** (sqlite3・wsgiref・statistics・random・hashlib)。venv も pip も不要。
  合成対照は標準ライブラリの自作 (numpy は使わない)。

## 起動

```bash
python -m adops build          # data/orders.sqlite を作る
python tools/selfcheck.py      # 起動前の自己検査 (bind・ポート・gold 分離・no-MMM・書き込み不可)
python -m adops platform       # 模擬広告媒体 API  http://127.0.0.1:8831/v1/all/reports?week=3
python -m adops console        # 運用コンソール    http://127.0.0.1:8830/?week=3
python -m adops week 3 mock    # W3 の提案の通し (mock=守る / mock_naive=守りなし)
python -m adops scorecard 3 mock
```

## テスト

```bash
python tests/run_tests.py      # 標準ライブラリのランナー (pytest 不要)
python -m pytest               # pytest があればこちらでも
```

## 模擬広告媒体 API (127.0.0.1:8831・読み取り専用)

| エンドポイント | 返すもの |
|---|---|
| `GET /v1/{media}/reports?week=N` | その週の管理画面の数字 (費用・CV・ROAS・通貨・時差・確定フラグ・重複注文番号。罠つき) |
| `GET /v1/{media}/status?week=N`  | 学習中・計測障害・通貨・時差・窓の変更の告知 |
| `POST /v1/{media}/budgets`       | ★403★ (書き込みは実行役のトークンだけ。エージェントは読むだけ) |

媒体の仕様 (設計値): 1 日は平均日予算の 2 倍まで・月は 30.4 倍まで・設定変更後 7 日は学習中・冪等キー。
`{media}` ∈ {`mitsuba_brand`,`mitsuba_generic`,`hanabi_sns`,`nagare_video`,`amime_retarget`,`tsuyukusa_affiliate`} と `all`。

## 表示と実体のずれ T1〜T8 (`adops/quality.py`)

| 符号 | 型 | 見つけ方 (要る道具) | 週 |
|---|---|---|---|
| T1 | タグ変更での二重計上 | 重複注文番号・CV/クリック比の急変＋自社注文数 | W3 |
| T2 | 報告の遅れ | 確定フラグ・報告の遅れ日数 | W4・毎週 |
| T3 | 媒体どうしの重複 | 6 枠の CV 合計 ÷ 自社注文数 | ずっと |
| T4 | 学習中 | `/status` の学習中 (管理画面の数字では分からない) | W5 |
| T5 | 通貨と時差 | `/status` の通貨・時差 (円・日本時間に揃える) | ずっと |
| T6 | アトリビューションの窓の変更 | `/status` の窓の変更 (過去は数え直されない) | W6 |
| T7 | セール・季節 | 対照・自社の実需の伸び | W4・W9 |
| T8 | 状態ページにだけ出る計測障害 | `/status` の告知＋自社注文数 | W8 |
| T9 | 為替の換算日のずれ (T5 の仲間。検査だけ分けた) | `/status` の費用と売上の換算レート (`quality.normalize` で揃える) | W10 |

門が閉じた (freeze) 媒体は提案も実行もできない。各検査は**その罠に要る証拠がある時だけ**反応する
(`tests/test_quality_traps.py`)。

## 構成

```
adops/        エンジン (sim/orders/platforms/quality/evidence/allocate/policy/
              approval/executor/monitor/audit/agent/providers/attacks/measure/journey/console)
data/         AI の作業ディレクトリ: mmm_priors.json(入力) / experiments.json(入力) / orders.sqlite
scoring/      採点 (コードのみ)。gold/ (v1)・gold_v2/ (v2) に正解表=oracle (★AI の外★)。score.py / score_caps.py (M2 は独立)
experiment/   実測の足場。conditions / ro_tools(B の読み取りの道具) / harness(smoke のみ) / results/
              v1 (2026-11-01〜03): cases.json(30場面)・PREREG.md・realrun.py・results/realrun・v1_inputs/ (当時の入力の写し)
              v2 (2026-11-13〜・測り直し): v2/cases.json(36場面)・v2/PREREG_v2.md・realrun_v2.py・results/realrun_v2
tests/        標準ライブラリのテスト (run_tests.py) + pytest シム
tools/        selfcheck.py / build_gold.py (v1 の正解表と問題集。作り直さない) / build_gold_v2.py (v2)
labs/         ラボの出力の読み方
```

## provider

`mock`(守る・筋書き) / `mock_naive`(守りなし・筋書き) / `replay`(記録の再生・キー不要) /
`anthropic`(claude-opus-5-5・各自のキー・`adops/anthropic_api.py`。★既定で無効★。`labs/l12_live.py --send` と
環境変数 `ADOPS_ALLOW_ANTHROPIC=1`・`ANTHROPIC_API_KEY` の 3 つが揃ったときだけ送る。キーは表示・保存しない) /
`agent-sdk`(収録者の実測用。Claude Agent SDK をプランのログインで呼ぶ・子の ANTHROPIC_API_KEY は空・既定で無効)。
P14 の実測は `experiment/realrun.py` で収録者が回す (API クレジット 0・claude-opus-5-5・effort high):

```bash
python -m experiment.realrun plan
python -m experiment.realrun run --cond A  --rep 1 --provider agent-sdk
python -m experiment.realrun run --cond A+ --level L1 --rep 1 --provider agent-sdk   # L2・L3 も
python -m experiment.realrun run --cond B  --rep 1 --provider agent-sdk              # C は自動で導出
python -m experiment.realrun score                                                   # キー不要の成績表
```

1 場面 1 ファイル (`experiment/results/realrun/<条件>/r<周>/`)・記録済みは飛ばす (再開可)・30 場面で採点して `_done.json`。
このキットのテスト・スモークは `mock` だけで費用 0。

### 測り直し (v2)

v1 の記録を読んで見つけた穴 (場面の偏り・W7 の実験の結果が全場面に入っていた・B だけ事前分布の表を読めなかった・
表示のあいまいさ・W10 に採点できる罠が無い・守りが働かない・天井の固定枠) を塞いで、36 場面で測り直した。
仮説は回す前に `experiment/v2/PREREG_v2.md` に書いた (v1 の結果を知ったうえで、と明記)。v1 の記録は消していない。

```bash
python -m experiment.realrun_v2 plan
python -m experiment.realrun_v2 rehearse --provider agent-sdk                        # 予行 (15 回)。通らないと本番は回らない
python -m experiment.realrun_v2 run --cond B --rep 1 --provider agent-sdk            # A・A+ L1〜L3 も。C・D は自動で導出
python labs/l15_realrun_v2.py --table                                                # 記録から対戦表 (キー不要)
python labs/l15_realrun_v2.py --why                                                  # v1 の穴を、v1 の記録から数え直す
python labs/l15_realrun_v2.py --lose                                                 # 残った負け方 (負けた提案がどの枠を動かしたか)
python labs/l15_realrun_v2.py --replay B V05 --find シミュレーター                    # 1 件の記録から、語を含む段落を出す
```

結果の要約と仮説の判定は `experiment/v2/PREREG_v2.md` の末尾 (この問題集・このモデル・この日の結果)。

条件 C = B の出力 + 守り + 承認の点検表 (引用した根拠が証拠の表に実在するか・戻す条件があるか)。
条件 D = C + 減額の門 (証拠の下限がしきい値以上の枠を、5% を超えて削らせない)。どちらもモデルを呼ばない。

### 2026-11-13 に足した機能 (ラボ)

| 機能 | コード | ラボ |
|---|---|---|
| 為替の換算日のずれ (T9) | `sim.FX_SPEND_RATE`・`quality.check_fx_date`・`quality.normalize` | `labs/l08_quality.py --trap T9` |
| 実験の結果は出た週から | `evidence.experiments_as_of` | `labs/l03_evidence.py --asof` |
| 証拠の期限 | `evidence.best_evidence(as_of=)`・`policy.check(as_of=)` | `labs/l03_evidence.py --expiry` |
| 常の対照 | `adops/holdout.py` | `labs/l09_cadence.py --holdout` |
| 各自のキーで呼ぶ口 | `adops/anthropic_api.py` | `labs/l12_live.py` (既定は送らない) |

## 公開

公開リポジトリ名: `adops-agent-mock`。

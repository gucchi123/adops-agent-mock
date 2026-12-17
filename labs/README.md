# labs — ラボの台本 (2026-11-13 改訂)

各ラボは `adops` の部品を決まった順に呼んで、画面に出る数字を作る。講座の実装デモは、この出力をそのまま記録したもの。
数字はすべて架空のシミュレーターのもの。現実の媒体の効果ではない。mock / mock_naive は筋書きで動く AI で、性能の証拠ではない。
鍵は要らない。外へは何も送らない。出力の控えは `labs/out/` に保存される (配布物には入れない)。

| ラボ | 部 | モード | 中身 |
|---|---|---|---|
| `l00_walk.py` | P3 | (なし) / `--calendar` | 模擬の媒体 API を読む・書こうとして断られる / 12 週の暦 |
| `l01_week.py` | P3 | `--week N` | 1 週の通し (門 → 提案 → 検査 → 承認 → 実行 → 監査) |
| `l02_naive.py` | P5 | (なし) / `--focus d1\|d2\|d3` / `--lines` | 守りなしの 12 週・ROAS 追い・タグの週に積む・動画を切る・ROAS と真の増分 |
| `l03_evidence.py` | P6 | (なし) / `--combine` / `--gate` / `--d1` | 事前分布を読む・2 つの証拠を合わせる・証拠の門・D1 をもう一度 |
| `l04_geo_design.py` | P7 | `--split` / `--power` / `--mde` / `--cost` / `--plan` | 組分け・検出力・最小検出効果・止める費用・計画書 |
| `l05_geo_analysis.py` | P8 | `--prepost` / `--did` / `--synth` / `--placebo` / `--w7` / `--handoff` / `--explain` | 前後比較の罠・差の差・合成対照・プラセボ・判定不能・渡す形・説明の検査 |
| `l06_allocate.py` | P9 | `--marginal` / `--propose` / `--lower` / `--hold` / `--d3` / `--record` | 限界の増分・候補・不確かさ・据え置き・D3 をもう一度・判断の記録 |
| `l07_caps.py` | P10 | `--approval` / `--total` / `--worst` / `--retry` / `--perm` / `--quiz` | 承認の段・総額・最悪の日・再送と冪等キー・権限と鍵・例題 |
| `l08_quality.py` | P4 | `--trap T1..T8` / `--gate` / `--freeze` / `--quiz` | 8 つの型・門を 12 週・凍結・例題 |
| `l09_cadence.py` | P12 | `--daily` / `--lock` / `--calendar` / `--clash` / `--memo` | 毎日いじる・学習中の固定・変更の暦・実験とぶつかる・会議の資料 |
| `l10_scorecard.py` | P1・P12・P13 | (なし) / `--guarded` / `--count` / `--exec` | 12 週の成績表・守りあり 12 週・数えるもの・経営に 1 枚 |
| `l11_misc.py` | P10・P11・P13・P15 | `--inject` / `--monitor` / `--rollback` / `--overstop` / `--stopquiz` / `--audit` / `--chain` / `--journey` / `--retreat` | メモ欄の指示・停止・戻し・止めすぎ・監査の再生・鎖・段階導入 |
| `l14_realrun.py` | P13・P14 | `--prereg` / `--gold` / `--cond A\|Aplus_L1\|Aplus_L2\|Aplus_L3\|B\|C` / `--table` / `--scenes` / `--hyp` / `--posthoc` / `--replay B S16` | **本物のモデルの記録**を読み、コードで採点し直す (モデルは呼ばない) |

## 本物のモデルの記録 (l14)

- 記録: `experiment/results/realrun/<条件>/r<回>/<場面>.json` (claude-opus-5-5・effort high・30 場面 × 3 回・2026-11-01〜03)。
- 集計: `python labs/l14_realrun.py --table` → `experiment/results/realrun_summary.json`。採点は `scoring/` のコード。
- この問題集・このモデル・この日の結果。ほかのモデルや自社の場面にそのまま当てはめない。
- `--posthoc` は、実測の後に足した守り (減額の門) を同じ記録に当て直すもの。先に書いた仮説 (experiment/PREREG.md) の検証ではない。

## 起動

```
python tools/selfcheck.py    # 起動前の自己検査
python tests/run_tests.py    # テスト (鍵は要らない)
python labs/l01_week.py      # 最初の 1 週
```

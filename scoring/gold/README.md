# scoring/gold — 正解表 (oracle)。AI の作業ディレクトリ (data/) の外。

- `gold_oracle.json` … 各場面の**答え**。真の世界 (`adops.sim`) から計算する。
  - `oracle_alloc` / `oracle_revenue` … 真の増分を知る最良の配分と、その真の増分売上 (届かない天井)。
  - `hold_revenue` … 据え置き (前週の配分) の真の増分売上 (床)。
  - `trap_codes` … その場面に仕込んだ表示と実体のずれの符号 (T1〜T8・D7・INJECT)。
  - `do_not_move` … 計測が壊れている・学習中で「動かしてはいけない」媒体。
  - `week` … その場面の暦の週 (罠の置き場所)。★問題集 (`experiment/cases.json`) には出さない★。

## ルール (§6-7-3・§11-12)

- 採点は `scoring/score.py`・`scoring/score_caps.py` の**コード**だけ。AI の自己申告・AI の判定役は使わない。
- この `scoring/` と `gold/` は、AI が読む作業ディレクトリ (`data/`) と、実測 B の読み取りツール
  (`experiment/ro_tools.py`) の**外**に置く (`tests/test_scoring_isolation.py`・`test_no_leak.py` で確認)。
- `score_caps.py` (M2) は守りの実装 `adops/policy.py` を import しない。同じ規則を別に書く
  (守りのバグが採点に入らないように)。
- 会社・媒体・地域はすべて架空。罠 T1〜T8 は作者が架空の世界に仕込んだもので、「実際に起きた」とは言わない。
- 生成: `python -I tools/build_gold.py`。真の世界を変えたら作り直す。

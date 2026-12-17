"""キット内のパス。

data/ は AI (B のエージェント) が読む作業ディレクトリ。
scoring/gold/ は**その外**に置く (実測の B のエージェントが正解=oracle を読めないように)。
真の世界の種と 12 週の暦も、エージェントの作業フォルダ・読み取りツールからは触れない。
"""
import os

ADOPS_DIR = os.path.dirname(os.path.abspath(__file__))
KIT_ROOT = os.path.dirname(ADOPS_DIR)

DATA_DIR = os.path.join(KIT_ROOT, "data")                 # 作業ディレクトリ (AI 可読)
PRIORS_PATH = os.path.join(DATA_DIR, "mmm_priors.json")   # MMM の事前分布 (入力のみ)
ORDERS_DB = os.path.join(DATA_DIR, "orders.sqlite")       # 自社の注文の記録 (物差し)
EXPERIMENTS_PATH = os.path.join(DATA_DIR, "experiments.json")  # ジオ実験の結果 (入力)

SCORING_DIR = os.path.join(KIT_ROOT, "scoring")           # 作業ディレクトリの外
GOLD_DIR = os.path.join(SCORING_DIR, "gold")              # 正解表=oracle (AI に渡さない)
GOLD_ORACLE = os.path.join(GOLD_DIR, "gold_oracle.json")

EXPERIMENT_DIR = os.path.join(KIT_ROOT, "experiment")
RESULTS_DIR = os.path.join(EXPERIMENT_DIR, "results")
AUDIT_LOG = os.path.join(DATA_DIR, "audit_log.jsonl")

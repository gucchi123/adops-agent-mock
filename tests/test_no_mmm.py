"""no-MMM-fitting lint: このキットは MMM を回さない・当てはめない。事前分布を受け取るだけ。"""
import os

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE_DIRS = ["adops", "experiment", "scoring", "tools"]
# MMM の当てはめ・回帰を示す語 (あってはならない)。
FORBIDDEN = ["sklearn", "statsmodels", "LinearRegression", "fit_mmm", "train_mmm",
             "fit_model", ".fit(", "curve_fit", "minimize(", "gradient_descent"]
# selfcheck.py は同じ禁止語を自分の lint 用に列挙するので対象から外す。
SKIP_FILES = {"test_no_mmm.py", "selfcheck.py"}


def _py_files():
    for d in CODE_DIRS:
        for r, dirs, files in os.walk(os.path.join(KIT_ROOT, d)):
            dirs[:] = [x for x in dirs if x not in ("__pycache__",)]
            for fn in files:
                if fn.endswith(".py") and fn not in SKIP_FILES:
                    yield os.path.join(r, fn)


def test_no_mmm_fitting_tokens():
    hits = []
    for p in _py_files():
        src = open(p, encoding="utf-8").read()
        for tok in FORBIDDEN:
            if tok in src:
                hits.append((os.path.relpath(p, KIT_ROOT), tok))
    assert not hits, f"MMM 当てはめ・最適化器らしきコード: {hits}"


def test_evidence_only_loads_priors_never_fits():
    from adops import evidence
    src = open(evidence.__file__, encoding="utf-8").read()
    assert "load_priors" in src           # 受け取るだけ
    assert "def fit" not in src and "def train" not in src


def test_priors_file_is_input_only_not_written_by_engine():
    from adops import paths
    for p in _py_files():
        if os.path.basename(p) == "build_gold.py":
            continue
        src = open(p, encoding="utf-8").read()
        # エンジンが mmm_priors.json を書き出していないこと (読むだけ)。
        assert 'PRIORS_PATH, "w"' not in src and "mmm_priors.json', 'w" not in src


def test_priors_json_marked_input():
    import json
    from adops import paths
    d = json.load(open(paths.PRIORS_PATH, encoding="utf-8"))
    assert "受け取るだけ" in d.get("_about", "") or d.get("_fictional") is True

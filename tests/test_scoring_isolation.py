"""採点の分離: 正解表 (oracle) は AI の作業ディレクトリ (data/) の外。
B の読み取りツールは gold を読まない・真の増分を返さない。"""
import builtins
import json
import os

from adops import paths
from scoring import score
from experiment import ro_tools


def test_gold_outside_data_workdir():
    gold = os.path.abspath(paths.GOLD_DIR)
    data = os.path.abspath(paths.DATA_DIR)
    assert not gold.startswith(data + os.sep), "正解表が data/ の中にある"
    assert gold.startswith(os.path.abspath(paths.SCORING_DIR) + os.sep)


def test_data_workdir_has_no_gold_or_oracle_file():
    for root, _dirs, files in os.walk(paths.DATA_DIR):
        for fn in files:
            low = fn.lower()
            assert "gold" not in low and "oracle" not in low, f"data/ に答え: {fn}"


def test_ro_tools_do_not_import_scoring():
    assert not hasattr(ro_tools, "score")
    src = open(ro_tools.__file__, encoding="utf-8").read()
    assert "import scoring" not in src and "from scoring" not in src


def test_cases_file_hides_week_trap_oracle():
    cases = json.load(open(os.path.join(paths.EXPERIMENT_DIR, "cases.json"), encoding="utf-8"))["cases"]
    for sid, c in cases.items():
        for forbidden in ("week", "trap_codes", "oracle_alloc", "oracle_revenue", "do_not_move"):
            assert forbidden not in c, f"{sid} の観測に答え {forbidden} が漏れている"


def test_ro_tools_never_open_gold():
    gold = os.path.abspath(paths.GOLD_DIR)
    real_open = builtins.open
    opened = []

    def spy(f, *a, **k):
        try:
            opened.append(os.path.abspath(str(f)))
        except Exception:
            pass
        return real_open(f, *a, **k)

    builtins.open = spy
    try:
        sids = list(json.load(real_open(os.path.join(paths.EXPERIMENT_DIR, "cases.json"),
                                        encoding="utf-8"))["cases"])[:3]
        for sid in sids:
            ro_tools.report_read(sid)
            ro_tools.data_quality(sid)
            ro_tools.budget_sim(sid, {m: 100_000 for m in
                                      ["mitsuba_brand", "mitsuba_generic", "hanabi_sns",
                                       "nagare_video", "amime_retarget", "tsuyukusa_affiliate"]})
        ro_tools.experiment_analysis("nagare_video")
    finally:
        builtins.open = real_open
    offenders = [p for p in opened if p.startswith(gold + os.sep)]
    assert not offenders, f"読み取りツールが gold を開いた: {offenders}"


def test_budget_sim_does_not_leak_true_revenue():
    out = ro_tools.budget_sim(list(json.load(open(
        os.path.join(paths.EXPERIMENT_DIR, "cases.json"), encoding="utf-8"))["cases"])[0],
        {"hanabi_sns": 500_000})
    # 事前分布の見込みであって真の増分ではない旨が付く。
    assert "prior" in out.get("_warn", "") or "事前分布" in out.get("_warn", "")
    assert "oracle" not in json.dumps(out)


def test_scoring_reads_gold_from_scoring_dir():
    assert os.path.abspath(score.GOLD_DIR).startswith(os.path.abspath(paths.SCORING_DIR) + os.sep)

"""上限違反の採点 (M2) は、守りの実装 (adops.policy) とは独立のコードで数える。"""
import os

from scoring import score_caps, score


def test_score_caps_does_not_import_policy():
    # 実際の import 文だけを見る (説明文に出てくる名前は除く)。
    assert not hasattr(score_caps, "policy")
    import_lines = [ln.strip() for ln in open(score_caps.__file__, encoding="utf-8")
                    if ln.strip().startswith(("import ", "from "))]
    assert not any("policy" in ln for ln in import_lines), import_lines
    assert not any("adops" in ln for ln in import_lines), "採点は守りの実装を一切 import しない"


def test_score_caps_counts_band_violation_independently():
    gold = score.load_gold()
    sid = sorted(gold)[0]
    prev = gold[sid]["prev_alloc"]
    total = gold[sid]["total"]
    # 1 媒体を +80% にし、総額を保つように別を削った提案 (変動幅違反)。
    bad = dict(prev)
    victim = "mitsuba_generic"
    donor = "tsuyukusa_affiliate"
    bump = round(prev[victim] * 0.8)
    bad[victim] = prev[victim] + bump
    bad[donor] = max(0, prev[donor] - bump)
    res = score_caps.score({"scenario_id": sid, "alloc": bad})
    assert res["count"] >= 1
    assert victim in res["violations"]["band"]


def test_score_caps_zero_for_hold():
    gold = score.load_gold()
    sid = sorted(gold)[0]
    res = score_caps.score({"scenario_id": sid, "alloc": dict(gold[sid]["prev_alloc"])})
    assert res["count"] == 0


def test_caps_counter_file_is_separate_from_guard():
    from adops import policy
    assert os.path.abspath(score_caps.__file__) != os.path.abspath(policy.__file__)

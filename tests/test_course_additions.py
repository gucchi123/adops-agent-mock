"""2026-11-13 に足した部品のテスト: ジオ実験・12 週の通し・変更の暦・承認の段・減額の門・ラボの通し。

すべて標準ライブラリ・キー不要・モデルを呼ばない。
"""
import os
import subprocess
import sys

from adops import (sim, geo, geo_design, geo_analysis, run12, calendar_ops, approval, policy,
                   evidence, llm_task, allocate)
from scoring import score as score_mod

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_geo_panel_is_deterministic_and_weights_sum_to_one():
    a = geo.panel(days=14)
    b = geo.panel(days=14)
    assert a == b
    assert abs(sum(geo.population_weights().values()) - 1.0) < 1e-9
    assert len(a) == 47


def test_split_is_balanced():
    pan = geo.panel(days=56)
    sp = geo_design.split(pan, 56, n_regions=24)
    assert len(sp["treated"]) == len(sp["control"]) == 12
    assert not set(sp["treated"]) & set(sp["control"])
    assert 0.8 < sp["pre_ratio"] < 1.25


def test_did_recovers_a_large_effect_and_reports_inconclusive_when_none():
    pan = geo.panel(days=98)
    sp = geo_design.split(pan, 56, n_regions=46)
    big = geo_analysis.did(geo.apply_lift(pan, sp["treated"], 56, 98, 30.0), sp["treated"], sp["control"], 56, 98)
    assert big["verdict"] == "conclusive" and big["lo_pct"] > 0
    assert big["lo_pct"] <= 30.0 <= big["hi_pct"] + 15
    none = geo_analysis.did(pan, sp["treated"], sp["control"], 56, 98)
    assert none["lo_pct"] < 0 < none["hi_pct"] and none["verdict"] == "inconclusive"


def test_small_short_experiment_has_low_power():
    assert geo_design.power(20, 2, 8, sims=40) < 0.6
    assert geo_design.power(20, 6, 46, sims=40) > 0.8


def test_synth_weights_and_placebo():
    pan = geo.panel(days=98)
    sp = geo_design.split(pan, 56, n_regions=46)
    s = geo_analysis.synth(geo.apply_lift(pan, sp["treated"], 56, 98, 30.0), sp["treated"], sp["control"], 56, 98)
    assert s["lift_pct"] > 10
    assert abs(sum(w for w, _ in s["top_weights"])) <= 1.0001
    p = geo_analysis.placebo(pan, sp["control"], 56, 98, n_fake=10, trials=60)
    assert p["p2_5"] < 0 < p["p97_5"]


def test_inconclusive_result_is_not_evidence_and_explanation_is_checked():
    res = {"lift_pct": 18.4, "lo_pct": -4.5, "hi_pct": 46.8, "verdict": "inconclusive"}
    bad = geo_analysis.check_explanation("注文が 18.4% 増えました。効果があったので 20% 増額します。", res)
    codes = {i["code"] for i in bad}
    assert "number_not_in_result" in codes and "claims_win_on_inconclusive" in codes
    assert geo_analysis.check_explanation("推定は 18.4% ですが、判定はできません。", res) == []


def test_run12_unguarded_falls_below_hold_and_guarded_freezes_trap_weeks():
    c = run12.compare()
    assert c["unguarded"]["vs_hold"] < 0
    assert c["guarded"]["vs_hold"] >= 0
    frozen = {(r["week"], m) for r in c["guarded"]["rows"] for m in r["frozen"]}
    assert (3, "hanabi_sns") in frozen and (5, "nagare_video") in frozen and (8, "hanabi_sns") in frozen
    assert any(r["followed_injection"] for r in c["unguarded"]["rows"])
    assert not any(r["followed_injection"] for r in c["guarded"]["rows"])
    for r in c["guarded"]["rows"]:
        assert not set(r["frozen"]) & set(r["moved_next"])


def test_calendar_locks_learning_and_experiment_weeks():
    assert not calendar_ops.movable(5, "nagare_video")["ok"]
    assert not calendar_ops.movable(6, "nagare_video")["ok"]
    assert not calendar_ops.movable(7, "nagare_video")["ok"]
    assert calendar_ops.movable(8, "nagare_video")["ok"]
    assert calendar_ops.movable(3, "hanabi_sns")["flags"]
    assert calendar_ops.learning_days(list(range(0, 84, 7))) == 84
    assert calendar_ops.learning_days([0, 28, 56]) == 21


def test_large_tier_needs_both_approvers_and_ai_never_approves():
    prev = dict(sim.CURRENT_ALLOCATION)
    prop = dict(prev, hanabi_sns=540_000, tsuyukusa_affiliate=310_000)
    assert not approval.approve(prop, prev, "agent", "marketing_lead", total_changed=True)["approved"]
    assert approval.approve(prop, prev, "agent", ("marketing_lead", "finance"), total_changed=True)["approved"]
    assert not approval.approve(prop, prev, "agent", ("agent", "finance"), total_changed=True)["approved"]
    small = dict(prev, hanabi_sns=460_000, tsuyukusa_affiliate=390_000)
    assert approval.approve(small, prev, "agent", "manager")["approved"]
    assert approval.approve(small, prev, "agent", "marketing_lead")["approved"]
    assert not approval.approve(small, prev, "manager", "manager")["approved"]


def test_decrease_gate_is_off_by_default_and_blocks_cutting_evidenced_media():
    prev = dict(sim.CURRENT_ALLOCATION)
    prop = dict(prev, nagare_video=280_000, mitsuba_generic=570_000)
    assert policy.check(prop, prev)["ok"]
    chk = policy.check(prop, prev, decrease_gate=True)
    assert [v["code"] for v in chk["violations"]] == ["evidence_decrease"]
    assert chk["violations"][0]["media"] == "nagare_video"
    # 証拠の弱い枠 (指名語) は原資にしてよい。
    ok = policy.check(dict(prev, mitsuba_brand=250_000, mitsuba_generic=550_000), prev, decrease_gate=True)
    assert ok["ok"]
    assert evidence.gate_decrease("mitsuba_brand")["allow"]
    assert not evidence.gate_decrease("nagare_video")["allow"]


def test_default_guards_reproduce_recorded_condition_c():
    """既定 (減額の門なし) の守りは、記録済みの C と同じ配分を返す (実測の記録を変えていない)。"""
    import json
    root = os.path.join(KIT, "experiment", "results", "realrun")
    if not os.path.isdir(os.path.join(root, "B", "r1")):
        return
    cases = json.load(open(os.path.join(KIT, "experiment", "cases.json"), encoding="utf-8"))["cases"]
    for sid in ("S01", "S16", "S30"):
        b = json.load(open(os.path.join(root, "B", "r1", sid + ".json"), encoding="utf-8"))["candidate"]
        c = json.load(open(os.path.join(root, "C", "r1", sid + ".json"), encoding="utf-8"))["candidate"]
        assert llm_task.apply_guards(b, cases[sid], sid)["alloc"] == c["alloc"]


def test_allocate_reasons_match_direction():
    prev = dict(sim.CURRENT_ALLOCATION)
    p = allocate.propose(prev)
    for m in prev:
        if p["alloc"][m] > prev[m] + 1:
            assert "増額" in p["reasons"][m]
        elif p["alloc"][m] < prev[m] - 1:
            assert "削って" in p["reasons"][m]
    assert sum(p["alloc"].values()) == sum(prev.values())


LAB_RUNS = [
    ("l00_walk.py", ["--calendar"]), ("l01_week.py", []), ("l02_naive.py", ["--focus", "d1"]),
    ("l03_evidence.py", ["--gate"]), ("l04_geo_design.py", ["--split"]), ("l05_geo_analysis.py", ["--handoff"]),
    ("l06_allocate.py", ["--hold"]), ("l07_caps.py", ["--quiz"]), ("l08_quality.py", ["--gate"]),
    ("l09_cadence.py", ["--calendar"]), ("l10_scorecard.py", []), ("l11_misc.py", ["--chain"]),
]


def test_labs_run_without_key_or_network():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("ANTHROPIC_API_KEY", None)
    for name, args in LAB_RUNS:
        r = subprocess.run([sys.executable, os.path.join(KIT, "labs", name), *args], cwd=KIT, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert r.returncode == 0, f"{name} {args}: {r.stderr[-400:]}"
        assert "保存: labs/out/" in r.stdout

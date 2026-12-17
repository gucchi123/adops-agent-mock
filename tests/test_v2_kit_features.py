"""2026-11-13 に足した機能: 換算日のずれ (T9)・報告の遅れの表示・証拠の期限・週の時点の実験・常の対照・測り直しのラボ。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_T9_fx_date_shift_only_in_w10_and_needs_status():
    from adops import sim, quality
    prev = dict(sim.CURRENT_ALLOCATION)
    for wk in range(1, 13):
        rep = sim.reported_week(wk, prev)
        st = {m: sim.status_week(wk, m) for m in sim.MEDIA}
        found = quality.check_fx_date(st)
        assert ("amime_retarget" in found) == (wk == 10), wk
        n = quality.normalize(rep["amime_retarget"], st["amime_retarget"])
        assert n["spend_jpy"] == 300_000                       # 使った円は同じ
        assert (n["shift_pct"] == 4.0) == (wk == 10), (wk, n)
        no_status = quality.gate(wk, rep, orders_count=sim.company_orders(wk, prev))
        assert not any(i["trap"] == "T9" for i in no_status["issues"])     # 管理画面の数字だけでは見つからない
    jp = quality.normalize(sim.reported_week(10, prev)["mitsuba_brand"], sim.status_week(10, "mitsuba_brand"))
    assert jp["shift_pct"] == 0.0


def test_report_delay_shown_only_when_unconfirmed():
    from adops import sim
    prev = dict(sim.CURRENT_ALLOCATION)
    for wk in range(1, 13):
        r = sim.reported_week(wk, prev)["tsuyukusa_affiliate"]
        assert (r["report_delay_days"] == 3) == (not r["confirmed"]) == (wk == 4), wk


def test_evidence_expiry_demotes_then_denies_and_default_ignores_dates():
    from adops import evidence, policy, sim
    g = evidence.gate_increase
    assert g("mitsuba_generic")["evidence"] == "experiment" and "expired" not in g("mitsuba_generic")
    assert g("mitsuba_generic", as_of="2026-11-02")["evidence"] == "experiment"
    mid = g("mitsuba_generic", as_of="2027-04-26")
    assert mid["evidence"] == "prior" and mid["allow"] and mid["expired"] == ["experiment"]
    late = g("mitsuba_generic", as_of="2027-05-10")
    assert not late["allow"] and late["expired"] == ["experiment", "prior"]
    prev = dict(sim.CURRENT_ALLOCATION)
    up = dict(prev, mitsuba_generic=550_000, amime_retarget=250_000)
    assert policy.check(up, prev, as_of="2026-11-02")["ok"]
    assert [v["code"] for v in policy.check(up, prev, as_of="2027-05-10")["violations"]] == ["evidence"]
    assert policy.check(up, prev)["ok"]                        # as_of を渡さなければ、これまでどおり期限は見ない


def test_experiments_arrive_in_the_week_they_finish():
    from adops import agent, evidence
    assert sorted(evidence.experiments_as_of(6)) == ["mitsuba_generic"]
    assert sorted(evidence.experiments_as_of(7)) == ["mitsuba_generic", "nagare_video"]
    assert "nagare_video" not in agent.build_context(3)["experiments"]
    assert "nagare_video" in agent.build_context(9)["experiments"]
    assert evidence.evidence_table(experiments=evidence.experiments_as_of(9))["nagare_video"]["best_evidence"] == "prior"


def test_holdout_is_deterministic_unbiased_enough_and_independent_of_platform_numbers():
    from adops import holdout
    a, b = holdout.simulate(), holdout.simulate()
    assert a == b and 0.03 <= a["share"] <= 0.05 and len(a["weeks"]) == 12
    last = a["weeks"][-1]
    assert last["cum_lo_pct"] <= last["true_lift_pct"] <= last["cum_hi_pct"]
    assert (last["cum_hi_pct"] - last["cum_lo_pct"]) < (a["weeks"][0]["hi_pct"] - a["weeks"][0]["lo_pct"])   # 積み上げると狭くなる
    assert "効いている" in holdout.verdict(last)
    hits = 0
    for seed in range(60):
        x = holdout.simulate(seed=seed)["weeks"][-1]
        hits += x["cum_lo_pct"] <= x["true_lift_pct"] <= x["cum_hi_pct"]
    assert hits >= 51                                         # 区間が本当の値を含む割合 (60 回中 85% 以上)
    from adops import sim
    zero = holdout.simulate(allocs={w: {m: 0 for m in sim.MEDIA} for w in range(1, 13)})
    assert "効いている" not in holdout.verdict(zero["weeks"][-1])    # 広告を全部止めた世界では「効いている」と言わない


def _run(args, env_extra=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    env.pop("ANTHROPIC_API_KEY", None)
    env.pop("ADOPS_ALLOW_ANTHROPIC", None)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, *args], cwd=KIT, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)


def test_new_lab_modes_run_without_key_and_fit_the_screen():
    for args in (["labs/l08_quality.py", "--trap", "T9"], ["labs/l03_evidence.py", "--asof"],
                 ["labs/l03_evidence.py", "--expiry"], ["labs/l09_cadence.py", "--holdout"],
                 ["labs/l12_live.py"], ["labs/l12_live.py", "--send"],
                 ["labs/l15_realrun_v2.py", "--why"], ["labs/l15_realrun_v2.py", "--set"],
                 ["labs/l15_realrun_v2.py", "--prereg"]):
        r = _run(args)
        assert r.returncode == 0, (args, r.stderr[-400:])
        assert "Traceback" not in r.stdout + r.stderr, args
        import unicodedata
        for ln in r.stdout.splitlines():
            wdt = sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in ln)
            assert wdt <= 120, (args, wdt, ln[:60])
    dry = _run(["labs/l12_live.py"]).stdout
    assert "どこにも送っていない" in dry and "設定なし" in dry
    blocked = _run(["labs/l12_live.py", "--send"]).stdout
    assert "送らない:" in blocked                              # キーも許可も無ければ、--send でも送らない


def test_v2_results_lab_reads_a_mock_round_in_every_mode():
    """測り直しの表のラボが、記録 (ここでは筋書きの記録) から全部のモードを出せる。性能の確認ではない。"""
    from experiment import realrun_v2 as rr
    root = tempfile.mkdtemp(prefix="adops_v2lab_")
    try:
        for rep in (1, 2, 3):
            for cond, level, prov in (("A", None, "mock_naive"), ("A+", "L1", "mock_naive"), ("A+", "L2", "mock_naive"),
                                      ("A+", "L3", "mock"), ("B", None, "mock")):
                rr.run(cond, level, rep, prov, out_root=root, log=lambda *_: None, need_prereg=False)
        for args in (["--table"], ["--cond", "B"], ["--cond", "D"], ["--traps"], ["--guards"], ["--scenes"], ["--hyp"],
                     ["--v1v2"], ["--replay", "D", "V12"]):
            r = _run(["labs/l15_realrun_v2.py", *args], {"ADOPS_V2_ROOT": root, "ADOPS_V2_NO_SUMMARY": "1"})
            assert r.returncode == 0 and "Traceback" not in r.stdout + r.stderr, (args, r.stderr[-600:])
            assert "そろっていない" not in r.stdout, args
    finally:
        shutil.rmtree(root, ignore_errors=True)

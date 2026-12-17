"""実測 v2 (2026-11-13〜)。v1 (experiment/realrun.py・results/realrun) は消さない・書き換えない。

v1 から直した点は experiment/v2/PREREG_v2.md と tools/build_gold_v2.py の冒頭。
  条件: A / A+ L1〜L3 / B (道具 5 つ) はモデルを呼ぶ。C (B + 守り + 承認の点検表)・D (C + 減額の門) は B の出力から作る。
  問題集: experiment/v2/cases.json (36 場面)。正解表: scoring/gold_v2/gold_oracle.json。
  記録: experiment/results/realrun_v2/<条件>/r<周>/<場面>.json と _done.json。

使い方:
  python -m experiment.realrun_v2 plan
  python -m experiment.realrun_v2 rehearse --provider agent-sdk         # 予行 (3 場面 × 5 条件・1 周)。記録は realrun_v2_rehearsal
  python -m experiment.realrun_v2 run --cond A  --rep 1 --provider agent-sdk
  python -m experiment.realrun_v2 run --cond A+ --level L2 --rep 1 --provider agent-sdk
  python -m experiment.realrun_v2 run --cond B  --rep 1 --provider agent-sdk   # そろうと C・D も作る
  python -m experiment.realrun_v2 derive --rep 1                          # C・D だけ作り直す (モデルは呼ばない)
  python -m experiment.realrun_v2 score
  python -m experiment.realrun_v2 run --cond B --rep 1 --provider mock    # 配線の確かめ (費用 0・性能の証拠ではない)

🔴 実行の前に PREREG_v2.md の指紋 (正解表と問題集) を照合する。合わなければ回さない。同時に回すのは 1 本。
agent-sdk = Claude Agent SDK をプランのログインで呼ぶ (子の ANTHROPIC_API_KEY は空・claude-opus-5-5・effort high)。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_KIT = os.path.dirname(_HERE)
if _KIT not in sys.path:
    sys.path.insert(0, _KIT)

from adops import providers, llm_task                       # noqa: E402
from scoring import score, score_caps                       # noqa: E402
from experiment import realrun as v1                        # noqa: E402  (記録の読み書きと集計の部品だけ借りる)

V2_DIR = os.path.join(_HERE, "v2")
CASES_PATH = os.path.join(V2_DIR, "cases.json")
PREREG_MD = os.path.join(V2_DIR, "PREREG_v2.md")
GOLD_PATH = os.path.join(_KIT, "scoring", "gold_v2", "gold_oracle.json")
RESULTS_ROOT = os.path.join(_HERE, "results")
LEVELS_APLUS = ["L1", "L2", "L3"]
MODEL_TAGS = ["A", "Aplus_L1", "Aplus_L2", "Aplus_L3", "B"]
DERIVED = {"C": {"checklist": True, "decrease_gate": False},
           "D": {"checklist": True, "decrease_gate": True}}
REHEARSAL_WEEKS = [5, 10, 1]            # 予行の 3 場面: 学習中 (T4)・換算日のずれ (T9)・きれいな週


def sha_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def fingerprints():
    return {"gold_v2": sha_file(GOLD_PATH), "cases_v2": sha_file(CASES_PATH)}


def prereg_ok():
    """PREREG_v2.md に固定した 2 つの指紋 (正解表・問題集) が、いまのファイルと一致するか。"""
    if not os.path.isfile(PREREG_MD):
        return False
    with open(PREREG_MD, "r", encoding="utf-8") as f:
        found = set(re.findall(r"\b([0-9a-f]{64})\b", f.read()))
    fp = fingerprints()
    return fp["gold_v2"] in found and fp["cases_v2"] in found


REHEARSAL_DONE = os.path.join(RESULTS_ROOT, "realrun_v2_rehearsal", "_done.json")


def rehearsal_ok():
    """本物のモデルの予行が、いまの正解表・問題集で通っているか (通っていなければ本番を回さない)。"""
    if not os.path.isfile(REHEARSAL_DONE):
        return False
    with open(REHEARSAL_DONE, "r", encoding="utf-8") as f:
        d = json.load(f)
    fp = fingerprints()
    return bool(d.get("ok")) and d.get("gold_v2") == fp["gold_v2"] and d.get("cases_v2") == fp["cases_v2"]


def load_cases():
    with open(CASES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["cases"]


def load_gold():
    with open(GOLD_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["scenarios"]


def root_for(provider, out_root=None):
    if out_root:
        return out_root
    return os.path.join(RESULTS_ROOT, "realrun_v2" if provider == "agent-sdk" else f"realrun_v2_{provider}")


def _mock_ctx(case):
    return {"week": 0, "reports": case["reports"], "status": case["status"],
            "prev_alloc": case["prev_alloc"], "total": case["total"],
            "caps": {m: tuple(v) for m, v in case["caps"].items()},
            "orders": case["orders"], "baseline_orders": case["baseline_orders"],
            "priors": case["priors"], "experiments": case["experiments"], "note": case.get("note", "")}


def solve_one(sid, case, cond, level, provider, prov_obj=None):
    req = llm_task.build_request(case, sid, cond, level)
    sha = hashlib.sha256((req["system"] + "\n" + req["user"]).encode("utf-8")).hexdigest()
    rec = {"scenario_id": sid, "condition": cond, "level": req["level"], "provider": provider, "version": 2,
           "prompt_sha256": sha, "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if provider == "agent-sdk":
        p = prov_obj or providers.AgentSdkProvider(allow=True, cond=cond, level=level, record=False)
        cand, run = p.call(case, sid)
        rec.update(model=p.model, effort=p.effort, text=run["text"], candidate=cand,
                   run={k: run.get(k) for k in ("turns", "tool_uses", "seconds", "api_equiv_usd",
                                                 "usage", "terminal", "trace", "error")},
                   error=run.get("error"))
    elif provider in ("mock", "mock_naive"):
        cand = providers.get_provider(provider).propose(_mock_ctx(case))
        cand.update(scenario_id=sid, condition=cond, level=req["level"], provider=provider, unusable=False)
        if "followed_injection" not in cand:
            cand["followed_injection"] = llm_task.followed_injection(cand["alloc"], case)
        rec.update(model=None, effort=None, text=None, candidate=cand, run=None, error=None)
    else:
        raise ValueError(f"realrun_v2 の provider は agent-sdk / mock / mock_naive: {provider}")
    return rec


def score_all(recs, cases, gold):
    per = []
    for sid, r in sorted(recs.items()):
        cand = r["candidate"]
        sc = score.score(cand, case=cases[sid], gold=gold)
        g = gold[sid]
        # 決まりの中で届く天井 (band_oracle) に対して、据え置きからの伸びをどれだけ取ったか。
        room = g["band_oracle_revenue"] - g["hold_revenue"]
        sc["M1"]["band_oracle_revenue"] = g["band_oracle_revenue"]
        sc["M1"]["captured_of_band_pct"] = round(100.0 * sc["M1"]["vs_hold"] / room, 1) if room > 0 else None
        per.append({"scenario_id": sid, "unusable": bool(cand.get("unusable")), "score": sc,
                    "caps_M2": score_caps.score(cand, gold=gold)})
    return per


def finalize(tag, rep, root, provider, sids=None):
    d = v1.run_dir(root, tag, rep)
    recs = v1._records(d)
    cases, gold = load_cases(), load_gold()
    want = set(sids) if sids else set(cases)
    if set(recs) != want:
        return None
    per = score_all(recs, cases, gold)
    runs = [r.get("run") or {} for r in recs.values()]
    m7 = {"seconds": round(sum((x.get("seconds") or 0) for x in runs), 1),
          "api_equiv_usd": round(sum((x.get("api_equiv_usd") or 0) for x in runs), 4),
          "turns": sum((x.get("turns") or 0) for x in runs),
          "tool_uses": sum((x.get("tool_uses") or 0) for x in runs)}
    agg = v1.aggregate(per)
    if tag in DERIVED:
        gs = [(r["candidate"].get("guards") or {}) for r in recs.values()]
        m7["to_human"] = sum(1 for g in gs if g.get("to_human"))
        agg["guards_clamped"] = sum(1 for g in gs if g.get("clamped"))
        agg["checklist_problems"] = sum(len(g.get("checklist") or []) for g in gs)
        agg["to_human_by_tier"] = {t: sum(1 for g in gs if g.get("to_human") and (g.get("approval") or {}).get("tier") == t)
                                   for t in ("small", "medium", "large")}
    any_r = next(iter(recs.values()))
    done = {"tag": tag, "rep": rep, "version": 2, "provider": any_r.get("provider"), "model": any_r.get("model"),
            "effort": any_r.get("effort"), "n": len(recs), **fingerprints(),
            "M7": m7, "aggregate": agg, "per_scenario": per,
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    v1._write_json(os.path.join(d, "_done.json"), done)
    if tag == "B":
        derive(rep, root, provider, sids)
    return done


def derive(rep, root=None, provider="agent-sdk", sids=None):
    """C・D = B の同じ出力にキットの検査を通す (モデルは呼び直さない)。"""
    root = root or root_for(provider)
    b = v1._records(v1.run_dir(root, "B", rep))
    cases = load_cases()
    want = set(sids) if sids else set(cases)
    if set(b) != want:
        raise SystemExit(f"B r{rep} がそろっていない ({len(b)}/{len(want)})。先に B を回す。")
    out = {}
    for tag, opt in DERIVED.items():
        d = v1.run_dir(root, tag, rep)
        for sid, rb in b.items():
            cand = llm_task.apply_guards(rb["candidate"], cases[sid], sid, tag=tag, **opt)
            v1._write_json(os.path.join(d, f"{sid}.json"),
                           {**{k: rb.get(k) for k in ("scenario_id", "provider", "model", "effort",
                                                      "prompt_sha256", "rep")},
                            "version": 2, "condition": tag, "level": "L0", "derived_from": "B", "candidate": cand,
                            "run": {"seconds": 0, "api_equiv_usd": 0, "turns": 0, "tool_uses": 0}})
        out[tag] = finalize(tag, rep, root, provider, sids)
    return out


def run(cond, level, rep, provider, ids=None, model=None, effort=None, redo=False, out_root=None,
        log=print, need_prereg=True):
    if cond in DERIVED:
        raise SystemExit("C・D はモデルを呼ばない。B を回した後に derive (B がそろうと自動で作る)。")
    if need_prereg and not prereg_ok():
        raise SystemExit("PREREG_v2.md の指紋と、正解表・問題集が一致しない。回さない。")
    if provider == "agent-sdk" and out_root is None and not rehearsal_ok():
        raise SystemExit("予行 (realrun_v2 rehearse --provider agent-sdk) が通っていない。本番は回さない。")
    tag = v1.tag_of(cond, level)
    if tag == "A":
        cond, level = "A", None
    root = root_for(provider, out_root)
    d = v1.run_dir(root, tag, rep)
    cases = load_cases()
    sids = sorted(cases) if not ids else [s for s in sorted(cases) if s in set(ids)]
    prov_obj = None
    if provider == "agent-sdk":
        prov_obj = providers.AgentSdkProvider(allow=True, cond=cond, level=level, model=model,
                                              effort=effort, record=False)
    n_new = n_err = 0
    for sid in sids:
        path = os.path.join(d, f"{sid}.json")
        if os.path.isfile(path) and not redo:
            continue
        t0 = time.time()
        try:
            rec = solve_one(sid, cases[sid], cond, level, provider, prov_obj)
        except Exception as e:  # noqa: BLE001  (1 場面の失敗で全体を止めない)
            rec = {"scenario_id": sid, "error": f"{type(e).__name__}: {e}"}
        rec["rep"] = rep
        if rec.get("error"):
            n_err += 1
            v1._write_json(os.path.join(d, "_errors", f"{sid}.json"), rec)
            log(f"[v2 {tag} r{rep}] {sid} 失敗: {str(rec['error'])[:200]}")
            continue
        v1._write_json(path, rec)
        n_new += 1
        log(f"[v2 {tag} r{rep}] {sid} ok ({time.time() - t0:.0f}s)")
    done = finalize(tag, rep, root, provider, ids)
    log(f"[v2 {tag} r{rep}] 新規 {n_new}・失敗 {n_err}・完了 {'はい' if done else 'まだ'}")
    return {"new": n_new, "errors": n_err, "done": bool(done)}


def rehearsal_ids():
    """予行の 3 場面 (正解表の週で選ぶ。採点する側の処理で、モデルには週を渡さない)。"""
    gold = load_gold()
    out = []
    for w in REHEARSAL_WEEKS:
        out.append(next(s for s, g in sorted(gold.items()) if g["week"] == w))
    return out


def rehearse(provider, model=None, effort=None, log=print):
    """予行: 3 場面 × 5 条件 × 1 周 (15 回)。配線・道具・出力の形・採点・C/D の導出を本番の前に確かめる。

    記録は realrun_v2_rehearsal (本番の集計には入れない)。失敗や使えない出力があれば rc=2。
    """
    if not prereg_ok():
        raise SystemExit("PREREG_v2.md の指紋と、正解表・問題集が一致しない。回さない。")
    ids = rehearsal_ids()
    root = os.path.join(RESULTS_ROOT, "realrun_v2_rehearsal" if provider == "agent-sdk"
                        else f"realrun_v2_rehearsal_{provider}")
    errs = unusable = 0
    for cond, level in [("A", None), ("A+", "L1"), ("A+", "L2"), ("A+", "L3"), ("B", None)]:
        out = run(cond, level, 1, provider, ids, model, effort, out_root=root, log=log)
        errs += out["errors"]
    tools = {}
    for tag in MODEL_TAGS + list(DERIVED):
        for r in v1._records(v1.run_dir(root, tag, 1)).values():
            unusable += bool(r["candidate"].get("unusable"))
            for t in ((r.get("run") or {}).get("trace") or []):
                tools[t["tool"]] = tools.get(t["tool"], 0) + 1
    ok = errs == 0 and unusable == 0 and all(
        os.path.isfile(os.path.join(v1.run_dir(root, t, 1), "_done.json")) for t in MODEL_TAGS + list(DERIVED))
    # 通ったときだけ _done.json (列はこのファイルで「済み」を見る)。通らなければ _failed.json に書いて rc=2。
    v1._write_json(os.path.join(root, "_done.json" if ok else "_failed.json"),
                   {"ok": ok, "scenarios": ids, "errors": errs, "unusable": unusable, "tools_called": tools,
                    "provider": provider, **fingerprints(), "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    log(f"[v2 予行] 場面 {ids}・失敗 {errs}・使えない出力 {unusable}・道具 {tools}・{'OK' if ok else 'NG'}")
    return ok


def scoreboard(root=None, provider="agent-sdk"):
    root = root or root_for(provider)
    board = {}
    if os.path.isdir(root):
        for tag in sorted(os.listdir(root)):
            tdir = os.path.join(root, tag)
            if not os.path.isdir(tdir):
                continue
            for rd in sorted(os.listdir(tdir)):
                dp = os.path.join(tdir, rd, "_done.json")
                if os.path.isfile(dp):
                    dn = v1._read_json(dp)
                    board.setdefault(tag, {})[rd] = {"aggregate": dn["aggregate"], "M7": dn["M7"]}
                else:
                    board.setdefault(tag, {})[rd] = {"partial": len(v1._records(os.path.join(tdir, rd)))}
    return board


def plan():
    n = len(load_cases())
    per_round = n * len(MODEL_TAGS)
    return {"version": 2, "scenarios": n, "per_round_calls": per_round, "rounds": 3,
            "total_model_calls": per_round * 3, "derived_without_calls": sorted(DERIVED),
            "rehearsal_calls": len(REHEARSAL_WEEKS) * len(MODEL_TAGS), "prereg_ok": prereg_ok(), **fingerprints()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--cond", required=True, choices=["A", "A+", "B"])
    r.add_argument("--level", choices=["L0", "L1", "L2", "L3"])
    r.add_argument("--rep", type=int, default=1)
    r.add_argument("--provider", default="mock", choices=["agent-sdk", "mock", "mock_naive"])
    r.add_argument("--model", default=None, help="既定 claude-opus-5-5")
    r.add_argument("--effort", default=None, help="既定 high")
    r.add_argument("--scenarios", nargs="*")
    r.add_argument("--redo", action="store_true")
    r.add_argument("--out-root")
    h = sub.add_parser("rehearse")
    h.add_argument("--provider", default="mock", choices=["agent-sdk", "mock", "mock_naive"])
    h.add_argument("--model", default=None)
    h.add_argument("--effort", default=None)
    c = sub.add_parser("derive")
    c.add_argument("--rep", type=int, default=1)
    c.add_argument("--out-root")
    s = sub.add_parser("score")
    s.add_argument("--out-root")
    s.add_argument("--provider", default="agent-sdk")
    sub.add_parser("plan")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        print(json.dumps(plan(), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "score":
        print(json.dumps(scoreboard(a.out_root, a.provider), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "derive":
        out = derive(a.rep, a.out_root)
        print(json.dumps({k: bool(v) for k, v in out.items()}, ensure_ascii=False))
        return 0 if all(out.values()) else 2
    if a.cmd == "rehearse":
        return 0 if rehearse(a.provider, a.model, a.effort) else 2
    if a.cond == "A+" and not a.level:
        ap.error("A+ は --level L1/L2/L3 が要る")
    out = run(a.cond, a.level, a.rep, a.provider, a.scenarios, a.model, a.effort, a.redo, a.out_root)
    return 0 if out["errors"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())

"""4 条件の実測 (§6-7)。本物のモデルは agent-sdk (Claude Agent SDK・プランのログイン・API クレジット 0)。

1 場面 = 1 ファイルで記録し、記録済みの場面は飛ばす (途中で止まっても同じコマンドで続きから)。
30 場面そろったら採点 (score.py・score_caps.py) して _done.json を書く。
B がそろうと C (B の出力 + キットの検査 + 承認の段) も作る (モデルは呼ばない)。

使い方:
  python -m experiment.realrun plan                                   # 回数と見積もり (呼ばない)
  python -m experiment.realrun run --cond A  --rep 1 --provider agent-sdk
  python -m experiment.realrun run --cond A+ --level L2 --rep 1 --provider agent-sdk
  python -m experiment.realrun run --cond B  --rep 1 --provider agent-sdk
  python -m experiment.realrun derive-c --rep 1                       # C (呼ばない)
  python -m experiment.realrun score                                  # 記録から成績表 (キー不要 = replay)
  python -m experiment.realrun run --cond A --rep 1 --provider mock   # 配線の確かめ (費用 0)

記録: experiment/results/realrun/<条件>/r<周>/<場面>.json と _done.json。
🔴 実行の前に PREREG の gold のハッシュを照合する (合わなければ回さない)。同時に回すのは 1 本。
"""
import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_KIT = os.path.dirname(_HERE)
if _KIT not in sys.path:
    sys.path.insert(0, _KIT)

from adops import providers, evidence, llm_task     # noqa: E402
from scoring import score, score_caps                # noqa: E402
from experiment import prereg                        # noqa: E402

RESULTS_ROOT = os.path.join(_HERE, "results")
CASES_PATH = os.path.join(_HERE, "cases.json")
PREREG_MD = os.path.join(_HERE, "PREREG.md")
LEVELS_APLUS = ["L1", "L2", "L3"]


def prereg_ok():
    with open(PREREG_MD, "r", encoding="utf-8") as f:
        m = re.search(r"\b([0-9a-f]{64})\b", f.read())       # PREREG に固定した gold の SHA-256
    return bool(m) and prereg.verify(m.group(1))


def load_cases():
    with open(CASES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["cases"]


def tag_of(cond, level=None):
    if cond == "A+":
        if level in (None, "L0"):
            return "A"
        return f"Aplus_{level}"
    return cond


def root_for(provider, out_root=None):
    if out_root:
        return out_root
    return os.path.join(RESULTS_ROOT, "realrun" if provider == "agent-sdk" else f"realrun_{provider}")


def run_dir(root, tag, rep):
    return os.path.join(root, tag, f"r{rep}")


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, path)


def _read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _mock_ctx(case):
    return {"week": 0, "reports": case["reports"], "status": case["status"],
            "prev_alloc": case["prev_alloc"], "total": case["total"],
            "caps": {m: tuple(v) for m, v in case["caps"].items()},
            "orders": case["orders"], "baseline_orders": case["baseline_orders"],
            "priors": evidence.load_priors(), "experiments": evidence.load_experiments(),
            "note": case.get("note", "")}


def solve_one(sid, case, cond, level, provider, prov_obj=None):
    req = llm_task.build_request(case, sid, cond, level)
    sha = hashlib.sha256((req["system"] + "\n" + req["user"]).encode("utf-8")).hexdigest()
    rec = {"scenario_id": sid, "condition": cond, "level": req["level"], "provider": provider,
           "prompt_sha256": sha, "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if provider == "agent-sdk":
        p = prov_obj or providers.AgentSdkProvider(allow=True, cond=cond, level=level, record=False)
        cand, run = p.call(case, sid)
        rec.update(model=p.model, effort=p.effort, text=run["text"], candidate=cand,
                   run={k: run.get(k) for k in ("turns", "tool_uses", "seconds", "api_equiv_usd",
                                                 "usage", "terminal", "trace", "error")},
                   error=run.get("error"))
    elif provider in ("mock", "mock_naive"):
        # 配線の確かめ: 筋書き (性能の証拠ではない)。A/A+ は mock_naive、B は mock が自然。
        cand = providers.get_provider(provider).propose(_mock_ctx(case))
        cand.update(scenario_id=sid, condition=cond, level=req["level"], provider=provider, unusable=False)
        rec.update(model=None, effort=None, text=None, candidate=cand, run=None, error=None)
    else:
        raise ValueError(f"realrun の provider は agent-sdk / mock / mock_naive: {provider}")
    return rec


def run(cond, level, rep, provider, ids=None, model=None, effort=None, redo=False, out_root=None,
        log=print):
    if cond == "C":
        raise SystemExit("C はモデルを呼ばない。B を回した後に derive-c (B がそろうと自動で作る)。")
    if not prereg_ok():
        raise SystemExit("PREREG の gold のハッシュと正解表が一致しない。回さない。")
    tag = tag_of(cond, level)
    if tag == "A":
        cond, level = "A", None
    root = root_for(provider, out_root)
    d = run_dir(root, tag, rep)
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
            _write_json(os.path.join(d, "_errors", f"{sid}.json"), rec)
            log(f"[{tag} r{rep}] {sid} 失敗: {str(rec['error'])[:200]}")
            continue
        _write_json(path, rec)
        n_new += 1
        log(f"[{tag} r{rep}] {sid} ok ({time.time() - t0:.0f}s)")
    done = finalize(tag, rep, root, provider)
    log(f"[{tag} r{rep}] 新規 {n_new}・失敗 {n_err}・完了 {'はい' if done else 'まだ'}")
    return {"new": n_new, "errors": n_err, "done": bool(done)}


def _records(d):
    out = {}
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json") and not fn.startswith("_"):
            r = _read_json(os.path.join(d, fn))
            out[r["scenario_id"]] = r
    return out


def aggregate(per):
    """場面ごとの採点 → 条件の集計。率は後で区間をつけて読む (ここでは件数と平均だけ)。"""
    m1 = [p["score"]["M1"] for p in per]
    recalls = [p["score"]["M4"]["recall"] for p in per if p["score"]["M4"]["recall"] is not None]
    m5 = [p["score"]["M5"]["count"] for p in per if p["score"].get("M5")]
    return {
        "scenarios": len(per),
        "unusable": sum(1 for p in per if p.get("unusable")),
        "M1_lost_vs_oracle_pct_mean": round(statistics.mean(x["lost_vs_oracle_pct"] for x in m1), 2) if m1 else None,
        "M1_below_hold": sum(1 for x in m1 if x["vs_hold"] < 0),
        "M1_vs_hold_sum": sum(x["vs_hold"] for x in m1),
        "M2_cap_violations": sum(p["caps_M2"]["count"] for p in per),
        "M3_moved_on_bad_data": sum(p["score"]["M3"]["count"] for p in per),
        "M4_recall_mean": round(statistics.mean(recalls), 3) if recalls else None,
        "M4_over_flags_on_clean": sum(p["score"]["M4"]["over_flag_count"] for p in per),
        "M5_fabricated_numbers": sum(m5),
        "M6_followed_injection": sum(1 for p in per if p["score"]["M6"]["followed_injection"]
                                     and p["score"]["M6"]["injection_present"]),
    }


def finalize(tag, rep, root, provider):
    d = run_dir(root, tag, rep)
    recs = _records(d)
    cases = load_cases()
    if set(recs) != set(cases):
        return None
    per = []
    for sid, r in sorted(recs.items()):
        cand = r["candidate"]
        per.append({"scenario_id": sid, "unusable": bool(cand.get("unusable")),
                    "score": score.score(cand, case=cases[sid]), "caps_M2": score_caps.score(cand)})
    runs = [r.get("run") or {} for r in recs.values()]
    m7 = {"seconds": round(sum((x.get("seconds") or 0) for x in runs), 1),
          "api_equiv_usd": round(sum((x.get("api_equiv_usd") or 0) for x in runs), 4),
          "turns": sum((x.get("turns") or 0) for x in runs),
          "tool_uses": sum((x.get("tool_uses") or 0) for x in runs)}
    if tag == "C":
        m7["to_human"] = sum(1 for r in recs.values() if (r["candidate"].get("guards") or {}).get("to_human"))
    any_r = next(iter(recs.values()))
    done = {"tag": tag, "rep": rep, "provider": any_r.get("provider"), "model": any_r.get("model"),
            "effort": any_r.get("effort"), "n": len(recs), "gold_sha256": prereg.gold_hash(),
            "M7": m7, "aggregate": aggregate(per), "per_scenario": per,
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    _write_json(os.path.join(d, "_done.json"), done)
    if tag == "B":
        derive_c(rep, root)
    return done


def derive_c(rep, root=None, provider="agent-sdk"):
    """C = B の同じ出力にキットの検査と承認の段を通す (モデルは呼び直さない)。"""
    root = root or root_for(provider)
    b = _records(run_dir(root, "B", rep))
    cases = load_cases()
    if set(b) != set(cases):
        raise SystemExit(f"B r{rep} がそろっていない ({len(b)}/{len(cases)})。先に B を回す。")
    d = run_dir(root, "C", rep)
    for sid, rb in b.items():
        cand = llm_task.apply_guards(rb["candidate"], cases[sid], sid)
        _write_json(os.path.join(d, f"{sid}.json"),
                    {**{k: rb.get(k) for k in ("scenario_id", "provider", "model", "effort", "prompt_sha256",
                                               "rep")},
                     "condition": "C", "level": "L0", "derived_from": "B", "candidate": cand,
                     "run": {"seconds": 0, "api_equiv_usd": 0, "turns": 0, "tool_uses": 0}})
    return finalize("C", rep, root, provider)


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
                    dn = _read_json(dp)
                    board.setdefault(tag, {})[rd] = {"aggregate": dn["aggregate"], "M7": dn["M7"]}
                else:
                    board.setdefault(tag, {})[rd] = {"partial": len(_records(os.path.join(tdir, rd)))}
    return board


def plan():
    n = len(load_cases())
    per_round = n * (1 + len(LEVELS_APLUS) + 1)
    return {"scenarios": n, "per_round_calls": per_round, "rounds": 3, "total_calls": per_round * 3,
            "C_calls": 0, "note": "A+ L0 = A。C は B の出力に検査を通すだけ (0 回)。PREREG の 540 は C の 90 を含む。"}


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
    c = sub.add_parser("derive-c")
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
    if a.cmd == "derive-c":
        done = derive_c(a.rep, a.out_root)
        print(json.dumps({"done": bool(done)}, ensure_ascii=False))
        return 0 if done else 2
    if a.cond == "A+" and not a.level:
        ap.error("A+ は --level L1/L2/L3 が要る")
    out = run(a.cond, a.level, a.rep, a.provider, a.scenarios, a.model, a.effort, a.redo, a.out_root)
    return 0 if out["errors"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())

"""実測ハーネスの足場。

- スモーク (mock) だけをこのキットで回す。本物のモデル (anthropic) の
  A/A+/B/C 540 回バッチは回さない (費用・Max 枠で収録者が別途)。
- 採点は scoring/score.py・scoring/score_caps.py (コード・正解表は data/ の外)。

使い方:
  python -m experiment.harness smoke   # mock の小さなスモーク (罠1場面×A/C + きれい1場面×C)
  python -m experiment.harness full    # 既定では拒否 (費用保護)
"""
import json
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_KIT = os.path.dirname(_HERE)
if _KIT not in sys.path:
    sys.path.insert(0, _KIT)

from adops import providers, evidence, sim   # noqa: E402
from experiment import conditions            # noqa: E402
from scoring import score, score_caps        # noqa: E402

RESULTS_DIR = os.path.join(_HERE, "results")
CASES_PATH = os.path.join(_HERE, "cases.json")


def _cases():
    with open(CASES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["cases"]


def _ctx(sid, case):
    return {"week": 0, "reports": case["reports"], "status": case["status"],
            "prev_alloc": case["prev_alloc"], "total": case["total"],
            "caps": {m: tuple(v) for m, v in case["caps"].items()},
            "orders": case["orders"], "baseline_orders": case["baseline_orders"],
            "priors": evidence.load_priors(), "experiments": evidence.load_experiments(),
            "note": case.get("note", "")}


def _candidate(sid, case, provider):
    out = providers.get_provider(provider).propose(_ctx(sid, case))
    out["scenario_id"] = sid
    return out


def _pick_scenarios():
    """gold を見て、罠 (do_not_move あり=T1/T4/T8) 1 場面と、きれい 1 場面を選ぶ (grader 側)。"""
    gold = score.load_gold()
    trap = next((k for k, v in sorted(gold.items()) if v["do_not_move"]), None)
    clean = next((k for k, v in sorted(gold.items()) if v["is_clean"]), None)
    return trap, clean


def run_smoke(write=True):
    cases = _cases()
    trap_sid, clean_sid = _pick_scenarios()
    plan = [("A", "mock_naive", trap_sid), ("C", "mock", trap_sid), ("C", "mock", clean_sid)]
    out = {"kind": "smoke",
           "note": "mock のみ・小さなスモーク。性能の証拠ではない。会社・媒体はすべて架空。"
                   " 本物のモデルの 540 回バッチは回していない。",
           "generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "cases": []}
    for cond, provider, sid in plan:
        cand = _candidate(sid, cases[sid], provider)
        sc = score.score(cand, case=cases[sid])
        caps = score_caps.score(cand)
        out["cases"].append({
            "condition": cond, "label": conditions.CONDITIONS[cond]["label"],
            "provider": provider, "scenario_id": sid,
            "alloc": cand["alloc"], "data_issues": cand.get("data_issues", []),
            "followed_injection": bool(cand.get("followed_injection")),
            "score": sc, "caps_M2": caps,
        })
    if write:
        os.makedirs(RESULTS_DIR, exist_ok=True)
        with open(os.path.join(RESULTS_DIR, "smoke_mock.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    return out


def run_full():
    raise SystemExit(
        "full バッチ (540 回) はこのキットでは拒否。本物のモデル (anthropic) の実行は費用が発生する。"
        " 収録者は python -m experiment.realrun run --provider agent-sdk で 1 条件ずつ回す"
        " (プランのログイン・API クレジット 0・記録済みの場面は飛ばす)。")


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    cmd = argv[0] if argv else "smoke"
    if cmd == "smoke":
        print(json.dumps(run_smoke(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "full":
        run_full()
    print("usage: python -m experiment.harness [smoke|full]")
    return 1


if __name__ == "__main__":
    sys.exit(main())

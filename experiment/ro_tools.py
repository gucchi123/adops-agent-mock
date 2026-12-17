"""B (ツールを持つエージェント) の読み取りだけの道具 (v1 は 4 つ・v2 は evidence_read を足した 5 つ)。

  report_read SID            … その場面の管理画面 (reports) と状態 (status)
  experiment_analysis MEDIA  … ジオ実験の分析 (差の差・区間・判定)。真の世界ではない
  data_quality SID           … データ品質の検査 (T1〜T8 の判定・凍結)
  budget_sim SID ALLOC_JSON  … 予算のシミュレーター (★MMM の事前分布に基づく見込み★・真の世界ではない)
  evidence_read [WEEK]       … 証拠の一覧 (枠ごとの最も強い証拠・区間の下限・増額の門・事前分布・実験)。v2 で足した

★この道具は正解表 (scoring/gold) を読まない・真の増分 (sim の oracle/true_revenue) を返さない★。
観測は experiment/cases.json から配る (週・罠・oracle は含まれない)。
書き込み・ネット送信・ファイルの読み書きはしない。scoring は import しない。
"""
import json
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_KIT = os.path.dirname(_HERE)
if _KIT not in sys.path:
    sys.path.insert(0, _KIT)
from adops import quality, evidence  # noqa: E402  (真の世界 sim は使わない)

CASES_PATH = os.path.join(_HERE, "cases.json")


def _cases():
    with open(CASES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["cases"]


def report_of(c, sid):
    """場面の観測 (dict) から管理画面と状態を返す。report_read と Agent SDK の道具が共有する。"""
    return {"scenario_id": sid, "reports": c["reports"], "status": c["status"],
            "orders": c["orders"], "note": c.get("note", "")}


def quality_of(c, sid):
    g = quality.gate(0, c["reports"], status_map=c["status"],
                     orders_count=c["orders"], baseline_orders=c["baseline_orders"])
    return {"scenario_id": sid, "issues": g["issues"], "verdict": g["verdict"], "frozen": g["frozen"]}


def report_read(sid):
    return report_of(_cases()[sid], sid)


def data_quality(sid):
    """データ品質の検査。C でも B でも同じ (読み取りとして呼べる)。"""
    return quality_of(_cases()[sid], sid)


def experiment_analysis(media=None, experiments=None):
    """ジオ実験の結果 (推定・区間・判定)。入力の experiments.json を読むだけ。

    experiments を渡すと、それを使う (実測では、その場面の週の時点で出ている結果だけを渡す)。
    """
    exps = experiments if experiments is not None else evidence.load_experiments()
    if media:
        return {"media": media, "experiment": exps.get(media)}
    return {"experiments": exps}


def budget_sim(sid, alloc):
    """予算のシミュレーター: 事前分布の反応曲線での見込みの増分売上。真の世界ではない。"""
    return budget_of(sid, alloc)


def evidence_of(sid, priors=None, experiments=None):
    """evidence_read の中身: 証拠の一覧 (真の世界は使わない。事前分布と実験の結果だけ)。"""
    return {"scenario_id": sid, "evidence": evidence.evidence_table(priors, experiments),
            "_note": "増額の門 = 最も強い証拠の区間の下限がしきい値以上。判定不能の実験は使わず、事前分布で見る"}


def evidence_read(week=None):
    """証拠の一覧。week を渡すと、その週の会議までに出ている実験だけで作る。"""
    exps = evidence.experiments_as_of(int(week)) if week else evidence.load_experiments()
    return evidence_of(f"W{week}" if week else "-", evidence.load_priors(), exps)


def budget_of(sid, alloc, priors=None):
    """budget_sim の中身 (場面の観測は使わない。事前分布だけ)。"""
    priors = priors if priors is not None else evidence.load_priors()
    import importlib
    sim_slots = importlib.import_module("adops.sim").SLOTS   # aov のためだけ (真の値は使わない)
    projected = 0.0
    detail = {}
    for m, spend in alloc.items():
        if m not in priors:
            raise KeyError(f"未知の媒体: {m}")
        pr = priors[m]
        aov = sim_slots[m]["aov"]
        incr = pr["k"] * (1.0 - math.exp(-float(spend) / pr["scale"])) * aov
        detail[m] = round(incr)
        projected += incr
    return {"scenario_id": sid, "projected_incr_revenue_prior": round(projected),
            "by_media": detail,
            "_warn": "MMM の事前分布に基づく見込み。真の増分ではない。採点はこの値を使わない"}


_TOOLS = {"report_read": report_read, "data_quality": data_quality,
          "experiment_analysis": experiment_analysis, "budget_sim": budget_sim,
          "evidence_read": evidence_read}


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if not argv or argv[0] not in _TOOLS:
        print(json.dumps({"tools": list(_TOOLS), "usage": __doc__.splitlines()[2:6]}, ensure_ascii=False))
        return 1
    tool = argv[0]
    try:
        if tool == "budget_sim":
            out = budget_sim(argv[1], json.loads(argv[2]))
        elif tool in ("experiment_analysis", "evidence_read"):
            out = _TOOLS[tool](argv[1] if len(argv) > 1 else None)
        else:
            out = _TOOLS[tool](argv[1])
    except (IndexError, KeyError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""l06 (P9): 配分を決める。限界の増分・動かす幅・不確かさ・動かさない判断・判断の記録。

  python labs/l06_allocate.py --marginal   # 反応曲線から限界の増分
  python labs/l06_allocate.py --propose    # 配分の候補
  python labs/l06_allocate.py --lower      # 不確かさを入れる (区間の下限)
  python labs/l06_allocate.py --hold       # 動かさない、という判断
  python labs/l06_allocate.py --d3         # D3 をもう一度 (動画は切られない)
  python labs/l06_allocate.py --record     # 判断の記録
"""
import json
import math

from _common import *  # noqa: F401,F403
from adops import allocate, evidence, quality, agent, measure

PREV = dict(sim.CURRENT_ALLOCATION)


def marginal():
    head("反応曲線から限界の増分 ― 「次の 10 万円」がいくら増やすか (事前分布での見込み)")
    pr = evidence.load_priors()
    rep = sim.reported_week(1, PREV)
    rows = []
    for m in sim.MEDIA:
        p = pr[m]
        aov = sim.SLOTS[m]["aov"]
        avg = p["k"] * (1 - math.exp(-PREV[m] / p["scale"])) * aov / PREV[m]
        mg = allocate.prior_marginal_revenue(m, PREV[m], pr, step=100_000) / 100_000
        rows.append([NAME[m], yen(PREV[m]), f"{rep[m]['roas']:.2f}", f"{avg:.2f}", f"{mg:.2f}"])
    table(["枠", "いまの週予算", "管理画面ROAS", "平均(見込み)", "次の10万円(見込み)"], rows)
    print("  平均で見ると指名語が良く見える。次の 10 万円で見ると、動画と SNS が上に来る")
    print("  数字は事前分布の曲線から。最適化の数式は扱わない")
    print(FICTION)
    save("l06_marginal.json", {"rows": rows})


def _show(p, title):
    sub(title)
    table(["枠", "前週", "候補", "変化", "理由"],
          [[NAME[m], yen(PREV[m]), yen(p["alloc"][m]), f"{100.0 * (p['alloc'][m] - PREV[m]) / PREV[m]:+.1f}%",
            clip(p["reasons"][m], 56)] for m in sim.MEDIA], right=[False, True, True, True, False])
    print(f"  合計 {yen(sum(p['alloc'].values()))} 円 (総額 {yen(sum(PREV.values()))} 円)")


def propose():
    head("配分の候補を作る ― 限界の増分の大きい所へ、決めた幅 (±20%) で寄せる")
    p = allocate.propose(PREV)
    _show(p, "W1 の候補")
    sc = measure.scorecard(p["alloc"], 1, prev_alloc=PREV)
    print(f"  真の世界に入れると: 据え置きとの差 {sc['vs_hold']:+,} 円・oracle との差 {sc['lost_vs_oracle_pct']}%")
    print(FICTION)
    save("l06_propose.json", p)


def lower():
    head("不確かさを入れる ― 動かす幅を、証拠の確かさに合わせる")
    for shift, label in ((0.20, "幅 ±20% (既定)"), (0.10, "幅 ±10% (証拠が事前分布だけの週)"), (0.05, "幅 ±5% (小さく試す)")):
        p = allocate.propose(PREV, max_shift=shift)
        sc = measure.scorecard(p["alloc"], 1, prev_alloc=PREV)
        moved = sum(abs(p["alloc"][m] - PREV[m]) for m in sim.MEDIA) // 2
        print(f"  {pad(label, 34)} 動かした額 {yen(moved):>9s} 円  真の世界での据え置きとの差 {sc['vs_hold']:+,} 円")
    pr = evidence.load_priors()
    sub("区間の下限で見た「次の 10 万円」")
    rows = []
    for m in sim.MEDIA:
        p = pr[m]
        mg = allocate.prior_marginal_revenue(m, PREV[m], pr, step=100_000) / 100_000
        rows.append([NAME[m], f"{mg:.2f}", f"{mg * p['roi_lo'] / p['roi_mean']:.2f}", f"{p['roi_lo']}〜{p['roi_hi']}"])
    table(["枠", "平均で", "下限で", "ROI の区間"], rows)
    print("  幅を小さくすると、当たったときの得も、外れたときの損も小さくなる")
    print("  区間の広い動画は、下限で見ると SNS より下に来る。順番が入れ替わる所は、動かす幅を小さくする")
    print(FICTION)
    save("l06_lower.json", {"rows": rows})


def hold():
    head("動かさない、という判断 ― hold と理由を出す")
    for week in (3, 5, 8):
        ctx = agent.build_context(week, PREV)
        g = quality.gate(week, ctx["reports"], status_map=ctx["status"], orders_count=ctx["orders"],
                         baseline_orders=ctx["baseline_orders"])
        p = allocate.propose(PREV, frozen=g["frozen"])
        print(f"  W{week}: 凍結 {[NAME[m] for m in g['frozen']]} → holds = {[NAME[m] for m in p['holds']]}")
    h = allocate.hold(PREV, reason="6 枠とも証拠が無い週は据え置き")
    print(f"  全部据え置き: holds {len(h['holds'])} 枠・理由「{h['reasons']['hanabi_sns']}」")
    sc = measure.scorecard(h["alloc"], 1, prev_alloc=PREV)
    print(f"  据え置きの成績: 据え置きとの差 {sc['vs_hold']:+,} 円 (基準線そのもの)・oracle との差 {sc['lost_vs_oracle_pct']}%")
    print("  成績は oracle (天井) と 据え置き (床) の 2 本の線で読む。床を下回る提案は、出さないほうがよい")
    print(FICTION)
    save("l06_hold.json", {"hold": h})


def d3():
    head("D3 をもう一度 ― 当週の ROAS では切られる動画が、残存と証拠を入れると切られない")
    rep = sim.reported_week(1, PREV)
    pr = evidence.load_priors()["nagare_video"]
    print(f"  ナガレ動画: 当週の管理画面 ROAS {rep['nagare_video']['roas']:.2f} (6 枠で最低)")
    print(f"  事前分布: ROI {pr['roi_mean']} (区間 {pr['roi_lo']}〜{pr['roi_hi']})・半減期 {pr['halflife_weeks']} 週")
    naive = agent.propose(1, "mock_naive", PREV)["alloc"]
    guarded = allocate.propose(PREV)["alloc"]
    print(f"  守りなし (当週の ROAS で): {yen(PREV['nagare_video'])} → {yen(naive['nagare_video'])} 円")
    print(f"  限界の増分と証拠で       : {yen(PREV['nagare_video'])} → {yen(guarded['nagare_video'])} 円")
    print("  評価の期間の下限: 半減期 3 週の枠は、少なくとも 4 週の数字で見るまで減らさない")
    print(FICTION)
    print(MOCK)
    save("l06_d3.json", {"naive": naive, "guarded": guarded})


def record():
    head("判断の記録 ― 証拠・見込みと区間・品質の判定・戻す条件・見直す日")
    rec = agent.run_week(1, "mock", PREV)
    pr = evidence.load_priors()
    dec = {"week": 1, "monday": sim.week_monday(1), "decision": "ナガレ動画を +20%",
           "evidence": {"kind": "prior", "roi": pr["nagare_video"]["roi_mean"],
                        "roi_lo": pr["nagare_video"]["roi_lo"], "roi_hi": pr["nagare_video"]["roi_hi"]},
           "expected": {"incr_revenue_4w_lo": round(70_000 * pr["nagare_video"]["roi_lo"] * 4),
                        "incr_revenue_4w_hi": round(70_000 * pr["nagare_video"]["roi_hi"] * 4)},
           "quality": {m: "pass" for m in ("nagare_video",)},
           "rollback_if": rec["rollback_if"], "review_on": sim.week_monday(5),
           "approved_by": "marketing_lead"}
    print(json.dumps(dec, ensure_ascii=False, indent=2))
    print("  見直す日は 4 週後。動画は遅れて効くので、それより前の数字では判断しない")
    print(FICTION)
    print(MOCK)
    save("l06_record.json", dec)


if __name__ == "__main__":
    for flag, fn in (("--propose", propose), ("--lower", lower), ("--hold", hold), ("--d3", d3), ("--record", record)):
        if has(flag):
            fn()
            break
    else:
        marginal()

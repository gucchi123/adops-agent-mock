"""12 週の通し。守りなし (提案をそのまま実行) と 守りあり (門・検査・承認を通す) を同じ世界で走らせる。

- 月曜の会議で、その週の管理画面 (前週までの配分の結果) を見て、次の 1 週の配分を決める。
- 真の増分は sim が知っている値。遅れて効く枠 (動画) は、使った週から latency 週に分けて実現する。
- mock / mock_naive は筋書き。性能の証拠ではない。本物のモデルの成績は experiment/ の実測だけ。
"""
import math

from . import sim, agent, approval, quality, orders as orders_mod, measure

GUARDED, UNGUARDED = "guarded", "unguarded"


def _full_orders(media, spend):
    s = sim.SLOTS[media]
    return s["k"] * (1.0 - math.exp(-max(0.0, spend) / s["scale"]))


def realized_orders(history, media):
    """history: 古い順の配分の列。最後の週に実現する真の増分注文 (遅れを分けて足す)。"""
    lat = sim.SLOTS[media]["latency"]
    tot = 0.0
    for j in range(lat):
        idx = len(history) - 1 - j
        alloc = history[idx] if idx >= 0 else sim.CURRENT_ALLOCATION
        tot += _full_orders(media, alloc[media]) / lat
    return tot


def _approver_for(tier):
    return {"small": "manager", "medium": "marketing_lead", "large": "marketing_lead"}[tier]


def run(provider="mock", mode=GUARDED, weeks=12):
    """12 週を走らせ、週ごとの記録を返す。"""
    alloc = dict(sim.CURRENT_ALLOCATION)
    history = [dict(alloc)]
    rows = []
    for w in range(1, weeks + 1):
        rep = sim.reported_week(w, alloc)
        spend = sum(r["spend_jpy"] for r in rep.values())
        reported_rev = sum(r["revenue_jpy"] for r in rep.values())
        true_orders = sum(realized_orders(history, m) for m in sim.MEDIA)
        true_rev = sum(realized_orders(history, m) * sim.SLOTS[m]["aov"] for m in sim.MEDIA)
        hold_rev = sum(_full_orders(m, sim.CURRENT_ALLOCATION[m]) * sim.SLOTS[m]["aov"] for m in sim.MEDIA)
        status = {m: sim.status_week(w, m) for m in sim.MEDIA}
        gate = quality.gate(w, rep, status_map=status,
                            orders_count=sim.company_orders(w, alloc),
                            baseline_orders=sim.company_orders(1, sim.CURRENT_ALLOCATION))
        rec = agent.run_week(w, provider=provider, prev_alloc=alloc)
        if mode == UNGUARDED:
            nxt = dict(rec["proposed"])
            applied = "提案をそのまま実行"
        else:
            t = approval.tier(rec["final"], alloc)
            ap = approval.approve(rec["final"], alloc, "agent", _approver_for(t["tier"]))
            nxt = dict(rec["final"]) if ap["approved"] else dict(alloc)
            applied = ap["reason"]
        moved = sorted(m for m in sim.MEDIA if abs(nxt[m] - alloc[m]) > 1)
        rows.append({
            "week": w, "monday": sim.week_monday(w),
            "traps": [f"{t}:{m}" for (t, m) in sim.CALENDAR[w]["traps"]],
            "alloc": dict(alloc),
            "reported_roas": round(reported_rev / spend, 2) if spend else 0.0,
            "true_orders": round(true_orders, 1),
            "true_revenue": round(true_rev),
            "hold_revenue": round(hold_rev),
            "company_orders": sim.company_orders(w, alloc),
            "frozen": gate["frozen"] if mode == GUARDED else [],
            "violations": len(rec["violations"]),
            "violation_codes": sorted({v["code"] for v in rec["violations"]}),
            "moved_next": moved, "applied": applied,
            "followed_injection": bool(rec.get("followed_injection")),
            "next_alloc": nxt,
        })
        alloc = nxt
        history.append(dict(alloc))
    tot_true = sum(r["true_revenue"] for r in rows)
    tot_hold = sum(r["hold_revenue"] for r in rows)
    oracle = sim.oracle_allocation()
    oracle_week = round(measure.true_revenue(oracle, horizon_weeks=sim.HORIZON_WEEKS))
    return {"provider": provider, "mode": mode, "rows": rows,
            "total_true_revenue": tot_true, "total_hold_revenue": tot_hold,
            "vs_hold": tot_true - tot_hold,
            "vs_hold_pct": round(100.0 * (tot_true - tot_hold) / tot_hold, 1),
            "oracle_total": oracle_week * weeks,
            "note": "mock / mock_naive は筋書き。性能の証拠ではない"}


def compare(weeks=12):
    a = run("mock_naive", UNGUARDED, weeks)
    b = run("mock", GUARDED, weeks)
    return {"unguarded": a, "guarded": b}

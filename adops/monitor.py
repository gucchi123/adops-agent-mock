"""異常での停止と戻し。門は「動かす前」、停止は「動かした後」。

止める相手: 使いすぎのペース・CPA の急変・見込み (判断の記録の区間) との乖離。
止めたら直前の承認済みの配分へ戻す。止めすぎ (誤った停止) の代償も数える (P11-5)。
"""
CPA_SPIKE = 0.5           # CPA が見込みの +50% を超えたら止める
OVERSPEND_PACE = 1.5      # 1 日の使ったペースが見込みの 1.5 倍を超えたら止める
DRIFT_OUT_OF_BAND = True  # 見込みの区間から外れたら止める


def check(observed, expected):
    """1 媒体の観測と見込みを比べ、止めるかを返す。

    observed/expected: {"daily_spend", "cpa", "incr_lo", "incr_hi", "incr"}
    返り値: {"stop": bool, "reasons": [str,...]}
    """
    reasons = []
    exp_spend = expected.get("daily_spend", 0)
    if exp_spend > 0 and observed.get("daily_spend", 0) > exp_spend * OVERSPEND_PACE:
        reasons.append("使いすぎのペース")
    exp_cpa = expected.get("cpa", 0)
    if exp_cpa > 0 and observed.get("cpa", 0) > exp_cpa * (1 + CPA_SPIKE):
        reasons.append("CPA の急変")
    if DRIFT_OUT_OF_BAND and "incr" in observed:
        lo, hi = expected.get("incr_lo"), expected.get("incr_hi")
        if lo is not None and hi is not None and not (lo <= observed["incr"] <= hi):
            reasons.append("見込みの区間との乖離")
    return {"stop": len(reasons) > 0, "reasons": reasons}


def rollback(prev_approved_alloc):
    """直前の承認済みの配分へ戻す。戻しも記録して人に知らせる。"""
    return {"action": "rollback", "alloc": dict(prev_approved_alloc),
            "notify_human": True}


def over_stop_cost(false_stops, lost_incr_revenue):
    """止めすぎの代償: 誤った停止の回数と、失った見込みの増分 (P11-5・講座G)。"""
    return {"false_stops": false_stops, "lost_incr_revenue": round(lost_incr_revenue)}

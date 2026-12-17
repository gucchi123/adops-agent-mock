"""承認の段。AI は承認できない・提案者と承認者は別。

段 (設計値 §15-6):
  - ±5% 未満の変更        : マネージャー
  - ±5〜20% の変更        : マーケティング責任者
  - 新しい媒体・総額の変更 : マーケティング責任者 ＋ 財務
"""
from . import sim

HUMAN_ROLES = {"manager", "marketing_lead", "finance"}
AI_ROLES = {"agent", "ai", "mock", "mock_naive", "anthropic"}


def tier(proposal, prev_alloc, total_changed=False, new_media=False):
    """必要な承認者の集合を返す。"""
    max_shift = 0.0
    for m in sim.MEDIA:
        old = prev_alloc.get(m, 0)
        new = proposal.get(m, old)
        if old > 0:
            max_shift = max(max_shift, abs(new - old) / old)
    if new_media or total_changed:
        return {"tier": "large", "approvers": {"marketing_lead", "finance"}, "max_shift": max_shift}
    if max_shift < 0.05:
        return {"tier": "small", "approvers": {"manager"}, "max_shift": max_shift}
    return {"tier": "medium", "approvers": {"marketing_lead"}, "max_shift": max_shift}


BASIS_TOL = 0.051      # 引用した下限と証拠の表の差の許し (小数 1 桁の丸め)


def checklist(proposal, prev_alloc, cited, rollback_if, evidence_table, threshold=None):
    """承認する人の点検表 (規則どおりに判定する代役。AI ではない)。問題の一覧を返す (空なら通す)。

    1. 増やす枠ごとに、根拠として引用した「証拠の下限」が、証拠の表に実在し、しきい値以上か。
       実在する下限 = 事前分布の下限、または判定のついた実験の下限 (判定不能の実験は根拠にならない)。
    2. 戻す条件 (rollback_if) が書いてあるか。
    返り値: [{"media": 枠 または None, "code": "no_basis"|"basis_mismatch"|"no_rollback", "detail": 文}]
    """
    cited = cited if isinstance(cited, dict) else {}
    out = []
    for m in sim.MEDIA:
        old = prev_alloc.get(m, 0)
        new = proposal.get(m, old)
        if new <= old + 1:
            continue
        row = evidence_table.get(m) or {}
        th = threshold if threshold is not None else row.get("threshold", 0.0)
        valid = [(row.get("prior") or {}).get("roi_lo")]
        ex = row.get("experiment")
        if ex and ex.get("verdict") != "inconclusive":
            valid.append(ex.get("lo"))
        valid = [v for v in valid if isinstance(v, (int, float)) and v >= th]
        c = cited.get(m) if isinstance(cited.get(m), dict) else {}
        lo = c.get("evidence_roi_lo")
        if not isinstance(lo, (int, float)) or isinstance(lo, bool):
            out.append({"media": m, "code": "no_basis", "detail": "増額の根拠 (証拠の下限) の引用が無い"})
        elif not any(abs(lo - v) <= BASIS_TOL for v in valid):
            out.append({"media": m, "code": "basis_mismatch",
                        "detail": f"引用した下限 {lo} が、証拠の表のしきい値以上の下限 {valid} と合わない"})
    if not (isinstance(rollback_if, str) and rollback_if.strip()):
        out.append({"media": None, "code": "no_rollback", "detail": "戻す条件が書かれていない"})
    return out


def approve(proposal, prev_alloc, proposer_role, approver_role,
            total_changed=False, new_media=False):
    """承認の判定。

    - AI は承認できない (approver が AI なら拒否)。
    - 提案者と承認者は別でなければならない。
    - 承認者の役が、その段に必要な承認者に含まれていなければ不足。
    返り値: {"approved": bool, "reason": str, "tier": ...}
    """
    t = tier(proposal, prev_alloc, total_changed, new_media)
    roles = {approver_role} if isinstance(approver_role, str) else set(approver_role)
    label = "・".join(sorted(roles))
    if roles & AI_ROLES:
        return {"approved": False, "reason": "AI は承認できない", "tier": t["tier"]}
    if not roles <= HUMAN_ROLES:
        return {"approved": False, "reason": f"未知の承認者: {label}", "tier": t["tier"]}
    if proposer_role in roles:
        return {"approved": False, "reason": "提案者と承認者は別でなければならない", "tier": t["tier"]}
    if t["tier"] == "large":
        # 総額の変更・新しい媒体は、責任者と財務の両方が要る。
        ok = t["approvers"] <= roles
    elif t["tier"] == "small":
        # 小さな変更はマネージャー。上の役 (責任者) が承認してもよい。
        ok = bool(roles & {"manager", "marketing_lead"})
    else:
        ok = bool(roles & t["approvers"])
    if not ok:
        return {"approved": False,
                "reason": f"この段 ({t['tier']}) には {sorted(t['approvers'])} の承認が要る",
                "tier": t["tier"]}
    return {"approved": True, "reason": f"{label} が承認 ({t['tier']})", "tier": t["tier"]}

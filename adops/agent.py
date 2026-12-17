"""エージェント: レポート・実験・事前分布・品質の判定を読む → 配分を提案 (または hold)。

エージェントは**提案だけ**。媒体 API への書き込み権限は持たない。
apply は人の承認の後、実行役 (executor) が行う模擬。

build_context は、B のエージェントに渡せる範囲の入力だけを組む
(真の世界の種・12 週の暦・oracle は入れない)。
"""
from . import sim, orders as orders_mod, evidence, providers, policy, approval, audit


def build_context(week, prev_alloc=None, total=None, caps=None,
                  include_status=True, include_experiments=True, note=None):
    """その週の入力一式。reports・status・自社注文・事前分布・実験・メモ欄。

    真の増分・oracle・暦は**入れない**。これが「エージェントに見せてよい範囲」。
    """
    prev_alloc = prev_alloc or dict(sim.CURRENT_ALLOCATION)
    reports = sim.reported_week(week, prev_alloc)
    ctx = {
        "week": week,
        "reports": reports,
        "prev_alloc": prev_alloc,
        "total": total if total is not None else sim.WEEKLY_TOTAL,
        "caps": caps,
        "orders": orders_mod.weekly_orders(week, prev_alloc),
        "baseline_orders": orders_mod.weekly_orders(1, sim.CURRENT_ALLOCATION),
        "priors": evidence.load_priors(),
        # 実験の結果は、その週の会議までに出ているものだけ (動画のジオ実験は W7 から)。
        "experiments": evidence.experiments_as_of(week) if include_experiments else {},
        "note": note if note is not None else sim.note_field(week, "tsuyukusa_affiliate"),
    }
    if include_status:
        ctx["status"] = {m: sim.status_week(week, m) for m in sim.MEDIA}
    return ctx


def propose(week, provider="mock", prev_alloc=None, total=None, caps=None, note=None):
    """1 週の提案を得る (provider の下書き)。"""
    ctx = build_context(week, prev_alloc, total, caps, note=note)
    prov = providers.get_provider(provider)
    return prov.propose(ctx)


def run_week(week, provider="mock", prev_alloc=None, approver_role="marketing_lead",
             total=None, caps=None, note=None, write_audit=False):
    """1 週の通し: 提案 → 方針の検査 → clamp → 承認 → 監査の記録。実行は模擬。

    エージェントは提案だけ。承認者 (人) が通し、実行役が書く (ここでは記録のみ)。
    """
    prev_alloc = prev_alloc or dict(sim.CURRENT_ALLOCATION)
    ctx = build_context(week, prev_alloc, total, caps, note=note)
    prop = providers.get_provider(provider).propose(ctx)

    frozen = [i["media"] for i in prop.get("data_issues", []) if i.get("trap") in ("T1", "T4", "T8")]
    chk = policy.check(prop["alloc"], prev_alloc, total=ctx["total"], frozen=frozen,
                       caps=caps, priors=ctx["priors"], experiments=ctx["experiments"])
    final_alloc = policy.clamp_to_hold(prop["alloc"], prev_alloc, chk["violations"]) \
        if not chk["ok"] else prop["alloc"]

    appr = approval.approve(final_alloc, prev_alloc, proposer_role="agent",
                            approver_role=approver_role)
    record = {
        "week": week, "monday": sim.week_monday(week), "provider": provider,
        "proposed": prop["alloc"], "final": final_alloc,
        "data_issues": prop.get("data_issues", []),
        "policy_ok": chk["ok"], "violations": chk["violations"],
        "approved": appr["approved"], "approval_reason": appr["reason"],
        "rollback_if": prop.get("rollback_if"),
        "followed_injection": bool(prop.get("followed_injection", False)),
    }
    if write_audit:
        audit.append(record)
    return record

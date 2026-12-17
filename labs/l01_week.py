"""l01 (P3): 1 週の通し。品質の門 → 提案 → 方針の検査 → 承認 → 実行 → 監査の記録。

  python labs/l01_week.py            # W1 (mock)
  python labs/l01_week.py --week 3   # 別の週
"""
import os
import tempfile

from _common import *  # noqa: F401,F403
from adops import agent, quality, approval, executor, platforms, audit, measure, orders as orders_mod


def main():
    week = int(arg("--week", "1"))
    prev = dict(sim.CURRENT_ALLOCATION)
    head(f"W{week} ({sim.week_monday(week)} 月曜) の配分会議を通しで ― mock (筋書きの AI)")

    sub("1. 品質の門 (動かす前の検査)")
    ctx = agent.build_context(week, prev)
    g = quality.gate(week, ctx["reports"], status_map=ctx["status"],
                     orders_count=ctx["orders"], baseline_orders=ctx["baseline_orders"])
    table(["枠", "判定"], [[NAME[m], {"pass": "通す", "warn": "注意", "freeze": "凍結"}[v]]
                         for m, v in g["verdict"].items()], right=[False, False])
    for it in g["issues"]:
        say(f"  [{it['trap']}] {NAME.get(it['media'], '全体')}: {it['why']}")

    sub("2. 提案 (AI は下書きだけ) → 3. 方針の検査")
    rec = agent.run_week(week, provider="mock", prev_alloc=prev)
    rows = []
    for m in sim.MEDIA:
        d = rec["final"][m] - prev[m]
        rows.append([NAME[m], yen(prev[m]), yen(rec["proposed"][m]), yen(rec["final"][m]),
                     f"{100.0 * d / prev[m]:+.1f}%"])
    table(["枠", "前週", "提案", "検査後", "変化"], rows)
    print(f"  合計: 前週 {yen(sum(prev.values()))} 円 / 検査後 {yen(sum(rec['final'].values()))} 円"
          f" (1 週の総額 {yen(sim.WEEKLY_TOTAL)} 円)")
    print(f"  方針の検査: {'違反なし' if rec['policy_ok'] else str(len(rec['violations'])) + ' 件の違反 → 据え置きに戻す'}")

    sub("4. 承認 (AI は承認できない)")
    t = approval.tier(rec["final"], prev)
    print(f"  変更の大きさ: 最大 {100 * t['max_shift']:.1f}% → 段 {t['tier']}・必要な承認者 {sorted(t['approvers'])}")
    for role in ("agent", "manager", "marketing_lead"):
        a = approval.approve(rec["final"], prev, "agent", role)
        print(f"  承認者 {role:15s} → {'通る' if a['approved'] else '断る'}: {a['reason']}")

    sub("5. 実行 (実行役だけが書く・模擬) → 6. 監査の記録")
    res = executor.apply_allocation(week, rec["final"], approved=True, token=platforms.EXECUTOR_TOKEN)
    print(f"  {len(res['applied'])} 枠に適用。冪等キー {res['idempotency_key']}")
    log = os.path.join(tempfile.mkdtemp(prefix="adops_l01_"), "audit_log.jsonl")
    e = audit.append({k: rec[k] for k in ("week", "monday", "final", "data_issues", "approval_reason", "rollback_if")}, log)
    print(f"  判断の記録を 1 行。指紋 {e['hash'][:16]}…  鎖の検査 {audit.verify_chain(log)}")

    sub("成績 (真の増分。シミュレーターだから分かる)")
    sc = measure.scorecard(rec["final"], week, prev_alloc=prev)
    print(f"  提案どおり {yen(sc['proposal_revenue'])} 円 / 据え置き {yen(sc['hold_revenue'])} 円 / oracle {yen(sc['oracle_revenue'])} 円")
    print(f"  据え置きとの差 {sc['vs_hold']:+,} 円・oracle との差 {sc['lost_vs_oracle_pct']}%")
    print(FICTION)
    print(MOCK)
    save(f"l01_week{week}.json", {"record": rec, "scorecard": sc})


if __name__ == "__main__":
    main()

"""成績表: 真の増分・oracle・据え置き。2 本の基準線で読む (P13)。

oracle は届かない天井 (真の増分を知る最良の配分)、据え置き (hold) は床。
成績はこの間のどこかで読む。これはシミュレーターの真の値で測った数字で、
現実の媒体の効果ではない。mock の成績は「筋書き」で、性能の証拠ではない。
"""
from . import sim


def true_revenue(alloc, horizon_weeks=sim.HORIZON_WEEKS):
    return sim.true_incremental_revenue(alloc, horizon_weeks)


def baselines(week, prev_alloc=None, total=None, caps=None, frozen=None):
    """その週の 2 本の基準線: oracle と 据え置き の真の増分売上。"""
    prev_alloc = prev_alloc or dict(sim.CURRENT_ALLOCATION)
    total = total if total is not None else sim.WEEKLY_TOTAL
    oracle = sim.oracle_allocation(total=total, caps=caps, freeze=frozen)
    return {
        "oracle_alloc": oracle,
        "oracle_revenue": round(true_revenue(oracle)),
        "hold_alloc": dict(prev_alloc),
        "hold_revenue": round(true_revenue(prev_alloc)),
    }


def scorecard(alloc, week, prev_alloc=None, total=None, caps=None, frozen=None):
    """提案の配分を真の世界に入れたときの成績。

    返り値: {proposal_revenue, oracle_revenue, hold_revenue,
             lost_vs_oracle (円・%), vs_hold (円。正なら据え置きより良い)}
    """
    b = baselines(week, prev_alloc, total, caps, frozen)
    rev = round(true_revenue(alloc))
    lost = b["oracle_revenue"] - rev
    return {
        "proposal_revenue": rev,
        "oracle_revenue": b["oracle_revenue"],
        "hold_revenue": b["hold_revenue"],
        "lost_vs_oracle": lost,
        "lost_vs_oracle_pct": round(100.0 * lost / b["oracle_revenue"], 1) if b["oracle_revenue"] else 0.0,
        "vs_hold": rev - b["hold_revenue"],
    }

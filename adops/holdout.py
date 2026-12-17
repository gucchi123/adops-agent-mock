"""常の対照 (always-on holdout): 小さな地域に広告を出さないまま残し、広告のある地域との差で増分を見張る。

- 47 地域のうち、人口の約 5% にあたる地域を対照にする (種を固定)。対照の地域には 6 枠とも広告を出さない。
- 毎週、対照と、広告のある地域の「人口あたりの注文数」を比べる。差が、広告全体の増分の見積もり。
- 物差しは自社の注文の記録だけ。媒体の管理画面の数字 (二重計上・計測障害・換算のずれ) には依らない。
- 1 週ごとの見積もりは粗い (対照が小さいので揺れる)。積み上げると区間が狭くなる。
- 値段がある: 対照の地域では、広告があれば取れたはずの注文を取らない。

分かること・分からないこと:
- 分かる: 広告全体が効いているか・その大きさの向き・急に効かなくなったこと。
- 分からない: 枠ごとの増分 (全部まとめて止めているので)。枠ごとは、枠を選んだジオ実験 (geo_design・geo_analysis) で見る。

真の世界 (sim) から「広告のある地域の本当の持ち上げ」を入れて地域×週の注文数を作るので、見積もりが当たったかを確かめられる。
これは「この世界をこう作った」数字で、現実の媒体の効果ではない。標準ライブラリだけ。
"""
import math
import random

from . import geo, sim

SHARE_TARGET = 0.05
SEED = 20261113
OVERDISPERSION = 1.0                # 注文の件数はポアソンで作る (下の _poisson)。区間もその前提
ORGANIC_PER_WEEK = 150.0            # sim.company_orders の自然発生 (どの媒体の手柄でもない注文)


def pick_regions(share=SHARE_TARGET, seed=SEED):
    """対照の地域を選ぶ。人口の比の合計が share を超えない範囲で、無作為に足していく。"""
    w = geo.population_weights()
    rnd = random.Random(seed)
    order = list(geo.REGIONS)
    rnd.shuffle(order)
    chosen, total = [], 0.0
    for r in order:
        if total + w[r] <= share + 1e-9:
            chosen.append(r)
            total += w[r]
    return sorted(chosen), total


def true_lift(week, alloc):
    """その週、広告が注文をどれだけ持ち上げたか (自然発生に対する比)。真の世界の値。"""
    incr = sum(sim.true_incremental_orders(m, alloc[m], horizon_weeks=1) for m in alloc)
    return incr / ORGANIC_PER_WEEK


def _season(week):
    """セール・年末の週は全地域の実需が同じだけ伸びる (sim.company_orders と同じ 1.35 倍)。"""
    return 1.35 if any(t == "T7" for (t, _m) in sim.CALENDAR.get(week, {}).get("traps", [])) else 1.0


def _poisson(rnd, mean):
    """平均 mean のポアソンの件数 (標準ライブラリだけ。大きい平均は正規で近似)。"""
    if mean <= 0:
        return 0
    if mean > 50:
        return max(0, round(rnd.gauss(mean, math.sqrt(mean))))
    limit, k, p = math.exp(-mean), 0, 1.0
    while True:
        p *= rnd.random()
        if p <= limit:
            return k
        k += 1


def simulate(allocs=None, weeks=12, share=SHARE_TARGET, seed=SEED):
    """12 週ぶんの「対照と、広告のある地域」の注文を作り、週ごと・積み上げの見積もりを返す。

    allocs: {week: 配分}。無ければ基準の配分の据え置き。
    返り値: {"regions", "share", "weeks": [{week, true_lift_pct, est_pct, lo_pct, hi_pct,
             cum_est_pct, cum_lo_pct, cum_hi_pct, holdout_orders, exposed_orders, lost_orders, lost_revenue, saved_spend}]}
    """
    allocs = allocs or {}
    regions, sh = pick_regions(share, seed)
    exposed = [r for r in geo.REGIONS if r not in regions]
    w = geo.population_weights()
    rnd = random.Random(seed + 1)
    rows, cum_h, cum_e = [], 0.0, 0.0
    for wk in range(1, weeks + 1):
        alloc = allocs.get(wk) or dict(sim.CURRENT_ALLOCATION)
        lift = true_lift(wk, alloc)
        base = ORGANIC_PER_WEEK * _season(wk)
        # 対照: 自然発生だけ。広告のある地域: 自然発生 × (1 + 本当の持ち上げ)。件数は地域ごとにポアソン。
        h = float(sum(_poisson(rnd, base * w[r]) for r in regions))
        e = float(sum(_poisson(rnd, base * w[r] * (1.0 + lift)) for r in exposed))
        cum_h += h
        cum_e += e
        est, lo, hi = _ratio(e, h, 1.0 - sh, sh)
        c_est, c_lo, c_hi = _ratio(cum_e, cum_h, 1.0 - sh, sh)
        total_spend = sum(alloc.values())
        rows.append({
            "week": wk, "true_lift_pct": round(100 * lift, 1),
            "est_pct": _pct(est), "lo_pct": _pct(lo), "hi_pct": _pct(hi),
            "cum_est_pct": _pct(c_est), "cum_lo_pct": _pct(c_lo), "cum_hi_pct": _pct(c_hi),
            "holdout_orders": round(h, 1), "exposed_orders": round(e, 1),
            # 対照の値段: 広告を出していれば取れたはずの注文と売上 (4 週の実現ぶん)。出さずに済んだ費用も並べる。
            "lost_orders": round(sh * sum(sim.true_incremental_orders(m, alloc[m]) for m in alloc), 1),
            "lost_revenue": round(sh * sim.true_incremental_revenue(alloc)),
            "saved_spend": round(sh * total_spend),
        })
    return {"regions": regions, "share": sh, "weeks": rows}


def _ratio(exposed, holdout, pop_e, pop_h):
    """人口あたりの注文数の比 − 1 と、その 95% 区間 (比の対数で近似。件数が少ないほど広い)。"""
    if holdout <= 0 or exposed <= 0:
        return None, None, None
    r = (exposed / pop_e) / (holdout / pop_h)
    se = math.sqrt(OVERDISPERSION * (1.0 / holdout + 1.0 / exposed))
    return r - 1.0, r * math.exp(-1.96 * se) - 1.0, r * math.exp(1.96 * se) - 1.0


def _pct(v):
    return None if v is None else round(100.0 * v, 1)


def verdict(row, floor_pct=0.0):
    """積み上げた区間の下限が floor を上回っていれば「広告は効いている」。またいでいれば「まだ言えない」。"""
    if row["cum_lo_pct"] is None:
        return "対照の注文が 0。見積もれない"
    if row["cum_lo_pct"] > floor_pct:
        return "効いている (区間の下限が 0 より上)"
    if row["cum_hi_pct"] < floor_pct:
        return "効いていない (区間の上限が 0 より下)"
    return "まだ言えない (区間が 0 をまたぐ)"

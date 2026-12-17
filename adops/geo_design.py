"""ジオ実験の設計: 組分け・検出力・最小検出効果・止める費用。標準ライブラリだけ。

検出力は式ではなく、作り話のデータで繰り返して数える (同じ分析を何度も当て、何割で見つかるか)。
数字はこの架空の世界のもの。現実の媒体の効果ではない。
"""
import random

from . import geo, geo_analysis, evidence, sim


def split(pan, pre_days, n_regions=None, seed=7):
    """過去の注文の動きが似た地域を組にし、組の中でくじを引く (層別の乱択)。

    返り値: {"treated": [...], "control": [...], "pairs": [(a, b), ...], "pre_ratio": 処置/対照 の過去の比}
    """
    rnd = random.Random(seed)
    ranked = sorted(geo.REGIONS, key=lambda r: sum(pan[r][:pre_days]), reverse=True)
    if n_regions:
        # 大きすぎる地域と小さすぎる地域を外し、中ほどから n_regions を使う。
        skip = max(0, (len(ranked) - n_regions) // 2)
        ranked = ranked[skip:skip + n_regions]
    treated, control, pairs = [], [], []
    for i in range(0, len(ranked) - 1, 2):
        a, b = ranked[i], ranked[i + 1]
        if rnd.random() < 0.5:
            a, b = b, a
        treated.append(a)
        control.append(b)
        pairs.append((a, b))
    t = geo.total(pan, treated, 0, pre_days)
    c = geo.total(pan, control, 0, pre_days)
    return {"treated": treated, "control": control, "pairs": pairs,
            "pre_ratio": round(t / c, 3) if c else None}


def power(lift_pct, weeks, n_regions, sims=200, pre_weeks=8, seed=100):
    """本当の効果が lift_pct % のとき、差の差の区間の下限が 0 を超える割合 (検出力)。"""
    hit = 0
    pre = pre_weeks * 7
    post = weeks * 7
    for i in range(sims):
        pan = geo.panel(days=pre + post, seed=seed + i)
        sp = split(pan, pre, n_regions=n_regions, seed=seed + i)
        pan2 = geo.apply_lift(pan, sp["treated"], pre, pre + post, lift_pct)
        r = geo_analysis.did(pan2, sp["treated"], sp["control"], pre, pre + post)
        if r["lo_pct"] > 0:
            hit += 1
    return round(hit / sims, 3)


def power_table(lifts=(5, 10, 20), weeks_list=(2, 4, 6), regions_list=(8, 24, 46), sims=120):
    rows = []
    for n in regions_list:
        for w in weeks_list:
            rows.append({"regions": n, "weeks": w,
                         **{f"lift_{lf}": power(lf, w, n, sims=sims) for lf in lifts}})
    return rows


def mde(weeks, n_regions, target=0.8, sims=120, candidates=(4, 6, 8, 10, 12, 15, 20, 25, 30, 40)):
    """検出力が target に届く最小の効果 (%)。届かなければ None。"""
    for lf in candidates:
        p = power(lf, weeks, n_regions, sims=sims)
        if p >= target:
            return {"mde_pct": lf, "power": p}
    return {"mde_pct": None, "power": None}


def holdout_cost(media, weeks, share, alloc=None, priors=None):
    """対照の地域で広告を止める間に失う見込み (事前分布での見込み。真の世界ではない)。

    share: 止める地域が売上に占める割合 (0〜1)。
    """
    priors = priors if priors is not None else evidence.load_priors()
    alloc = alloc or dict(sim.CURRENT_ALLOCATION)
    import math
    pr = priors[media]
    weekly_orders = pr["k"] * (1.0 - math.exp(-alloc[media] / pr["scale"]))
    lost_orders = weekly_orders * share * weeks
    return {"media": media, "weeks": weeks, "share": share,
            "lost_orders_expected": round(lost_orders, 1),
            "lost_revenue_expected": round(lost_orders * sim.SLOTS[media]["aov"]),
            "saved_spend": round(alloc[media] * share * weeks),
            "note": "事前分布での見込み。真の世界の値ではない"}


def plan(media, hypothesis_lift_pct, weeks, n_regions, sims=120):
    """実験の計画書の数字の欄 (検出力・費用)。文は人か AI が書き、数字はここから。"""
    p = power(hypothesis_lift_pct, weeks, n_regions, sims=sims)
    share = n_regions / 2 / geo.N_REGIONS
    return {"media": media, "hypothesis_lift_pct": hypothesis_lift_pct, "weeks": weeks,
            "regions": n_regions, "power": p,
            "verdict_rule": "差の差の区間の下限が 0 を超えたら効果あり。またげば判定不能",
            "stop_rule": "対照の地域の注文が見込みの区間を外れて落ちたら中止",
            "cost": holdout_cost(media, weeks, share),
            "ok_to_run": p >= 0.8}

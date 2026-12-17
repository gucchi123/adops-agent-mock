"""配分の候補を作る ― 限界の増分・動かす幅・動かさない (hold) 判断。

数字は**事前分布の反応曲線**から出す (真の世界には触れない)。
これが P14 の B の「予算のシミュレーター (道具④)」の中身。真の増分ではない見込み。
最適化器の数式は扱わない (限界の増分の大きい所へ、決めた幅で寄せる単純な規則)。
"""
import math

from . import sim, evidence


def prior_marginal_revenue(media, spend, priors, step=10_000):
    """事前分布の曲線での限界の増分売上 (見込み)。真の世界ではない。"""
    pr = priors[media]
    aov = sim.SLOTS[media]["aov"]

    def incr(s):
        return pr["k"] * (1.0 - math.exp(-s / pr["scale"])) * aov
    return incr(spend + step) - incr(spend)


def propose(prev_alloc, total=None, caps=None, frozen=None, priors=None,
            experiments=None, max_shift=0.20, step=10_000, use_lower_bound=False):
    """前週の配分から、限界の増分の大きい媒体へ max_shift の幅で寄せた候補を返す。

    - frozen (凍結・学習中) の媒体は動かさない (hold)。
    - 証拠の門を通らない媒体へは増額しない。
    - use_lower_bound=True なら区間の下限で保守的に。
    返り値: {"alloc": {...}, "holds": [media,...], "reasons": {media: str}}
    """
    priors = priors if priors is not None else evidence.load_priors()
    experiments = experiments if experiments is not None else evidence.load_experiments()
    total = total if total is not None else sum(prev_alloc.values())
    caps = caps or {}
    frozen = set(frozen or [])

    holds = sorted(frozen)
    reasons = {m: ("凍結/学習中のため据え置き" if m in frozen else "") for m in prev_alloc}

    movable = [m for m in prev_alloc if m not in frozen]
    # 各媒体の下限・上限 (前週 ±max_shift かつ caps の範囲)。凍結は前週で固定。
    lo_cap, hi_cap = {}, {}
    for m in prev_alloc:
        if m in frozen:
            lo_cap[m] = hi_cap[m] = prev_alloc[m]
        else:
            lo = max(prev_alloc[m] * (1 - max_shift), caps.get(m, (0, total))[0])
            hi = min(prev_alloc[m] * (1 + max_shift), caps.get(m, (0, total))[1])
            lo_cap[m], hi_cap[m] = lo, hi

    # 証拠の門を通らない媒体は増額できない (現状維持か減額のみ)。
    gated = {}
    for m in movable:
        g = evidence.gate_increase(m, priors, experiments)
        gated[m] = g["allow"]
        if not g["allow"]:
            hi_cap[m] = min(hi_cap[m], prev_alloc[m])     # 前週を超えない
            reasons[m] = g["why"]

    def marg(m, s):
        v = prior_marginal_revenue(m, s, priors, step)
        if use_lower_bound:
            v *= 0.8        # 不確かさを引く簡単な代理
        return v

    # 下限から水責め: 全媒体を lo_cap に置き、残りを限界の増分が高い媒体へ step ずつ (hi_cap まで)。
    alloc = {m: float(lo_cap[m]) for m in prev_alloc}
    remaining = round(total) - sum(alloc.values())
    guard = 0
    while remaining >= step and guard < 1_000_000:
        guard += 1
        best, best_marg = None, -1.0
        for m in movable:
            if alloc[m] + step > hi_cap[m] + 1e-6:
                continue
            mm = marg(m, alloc[m])
            if mm > best_marg:
                best, best_marg = m, mm
        if best is None:
            break
        alloc[best] += step
        remaining -= step
        if reasons[best] in ("", None):
            reasons[best] = "限界の増分が高く、証拠の門を通ったので増額"
    alloc = {m: round(alloc[m]) for m in prev_alloc}
    # 丸め・端数の残りを、上限に余裕のある可動媒体へ (band と総額を保つ)。
    residual = round(total) - sum(alloc.values())
    if residual != 0:
        order = sorted(movable, key=lambda m: hi_cap[m] - alloc[m], reverse=(residual > 0))
        for m in order:
            room = int(hi_cap[m]) - alloc[m] if residual > 0 else alloc[m] - int(lo_cap[m])
            if room <= 0:
                continue
            take = min(abs(residual), room) * (1 if residual > 0 else -1)
            alloc[m] += take
            residual -= take
            if residual == 0:
                break
    # 理由は、最後の額と前週を比べて付け直す (増やした・削った・変えない)。
    for m in movable:
        if alloc[m] > prev_alloc[m] + 1:
            reasons[m] = "限界の増分が高く、証拠の門を通ったので増額"
        elif alloc[m] < prev_alloc[m] - 1:
            reasons[m] = "限界の増分が相対的に低いので削って原資に"
        elif not gated.get(m, True):
            reasons[m] = "増額の根拠が無いので据え置き (" + reasons[m].split(" (")[-1] if " (" in reasons[m] else "増額の根拠が無いので据え置き"
        else:
            reasons[m] = "変えない"
    return {"alloc": alloc, "holds": holds, "reasons": reasons}


def hold(prev_alloc, reason="据え置き"):
    """動かさない判断。凍結・学習中・証拠なしの週の既定。"""
    return {"alloc": dict(prev_alloc), "holds": sorted(prev_alloc.keys()),
            "reasons": {m: reason for m in prev_alloc}}

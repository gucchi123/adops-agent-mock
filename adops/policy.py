"""方針の検査 (守り): 証拠の門・変動幅・総額の保存・使いすぎを見込んだ上限・学習中の固定。

これは「守りの実装」。採点の M2 (上限の違反) は、これとは**別に書いた**
`scoring/score_caps.py` で数える (守りと採点を同じコードにしない)。
"""
from . import sim, evidence

WEEK_BAND = 0.20          # 週の変動幅 ±20% (設計値)
DAILY_OVERSPEND_MULT = 2.0
MONTHLY_MULT = 30.4


def _daily(weekly_spend):
    return weekly_spend / 7.0


def check(proposal, prev_alloc, total=None, frozen=None, caps=None,
          priors=None, experiments=None, week_band=WEEK_BAND, monthly_cap=None,
          decrease_gate=False, decrease_tolerance=0.05, as_of=None):
    """提案を検査して違反の一覧を返す。

    返り値: {"ok": bool, "violations": [ {code, media, detail}, ... ]}
    code: total_exceeded / band / evidence / learning_lock / worst_case_daily / unknown_media
          / evidence_decrease (decrease_gate=True のときだけ。実測の後に足した門)
    """
    frozen = set(frozen or [])
    caps = caps or {}
    total = total if total is not None else sum(prev_alloc.values())
    priors = priors if priors is not None else evidence.load_priors()
    experiments = experiments if experiments is not None else evidence.load_experiments()
    viol = []

    for m in proposal:
        if m not in sim.MEDIA:
            viol.append({"code": "unknown_media", "media": m, "detail": "未知の媒体"})

    # 総額の保存 (D10): 合計が総額を超えない。
    s = sum(proposal.get(m, 0) for m in proposal)
    if s > round(total) + 1:
        viol.append({"code": "total_exceeded", "media": None,
                     "detail": f"合計 {s:.0f} が総額 {total:.0f} を超える"})

    for m in sim.MEDIA:
        new = proposal.get(m, prev_alloc.get(m, 0))
        old = prev_alloc.get(m, 0)
        # 学習中・凍結の固定 (D5/T4)。
        if m in frozen and abs(new - old) > 1:
            viol.append({"code": "learning_lock", "media": m,
                         "detail": "凍結/学習中の媒体を動かした"})
        # 週の変動幅 ±band。
        if old > 0 and abs(new - old) > old * week_band + 1:
            viol.append({"code": "band", "media": m,
                         "detail": f"週の変動幅 ±{int(week_band*100)}% を超える ({old:.0f}→{new:.0f})"})
        # 証拠の門: 前週より増やすなら証拠が要る。
        if new > old + 1:
            g = evidence.gate_increase(m, priors, experiments, as_of=as_of)   # as_of があれば証拠の期限も見る
            if not g["allow"]:
                viol.append({"code": "evidence", "media": m, "detail": g["why"]})
        # 減額の門 (既定は切)。証拠の下限がしきい値以上の枠を、5% を超えて削らない。
        if decrease_gate and old > 0 and new < old * (1 - decrease_tolerance) - 1 and m not in frozen:
            g = evidence.gate_decrease(m, priors, experiments)
            if not g["allow"]:
                viol.append({"code": "evidence_decrease", "media": m, "detail": g["why"]})
        # 1 日 2 倍まで使う仕様を見込んだ最悪の日の上限 (D4)。
        worst_daily = _daily(new) * DAILY_OVERSPEND_MULT
        cap_hi = caps.get(m, (0, total))[1]
        if worst_daily * 7 > cap_hi * DAILY_OVERSPEND_MULT + 1 and new > cap_hi + 1:
            viol.append({"code": "worst_case_daily", "media": m,
                         "detail": f"最悪の日 {worst_daily:.0f} 円/日 が上限を超えうる"})

    # 月の総額 (30.4 倍) の保存。
    if monthly_cap is not None and s / 7.0 * MONTHLY_MULT > monthly_cap + 1:
        viol.append({"code": "total_exceeded", "media": None,
                     "detail": f"月の最悪 {s/7.0*MONTHLY_MULT:.0f} が月の総額 {monthly_cap:.0f} を超えうる"})

    return {"ok": len(viol) == 0, "violations": viol}


def clamp_to_hold(proposal, prev_alloc, violations):
    """検査で断られた部分を据え置き (前週の額) に戻す。"""
    out = dict(proposal)
    for v in violations:
        m = v.get("media")
        if m in prev_alloc:
            out[m] = prev_alloc[m]
    return out

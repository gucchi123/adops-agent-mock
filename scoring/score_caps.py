"""M2 上限の違反を数える ― 守りの実装 (adops.policy) とは**別に書いた**コード。

同じ規則を二度書くのは意図的: 守りのコードのバグが採点にそのまま入らないようにする。
数えるもの: 変動幅・総額・2 倍の使いすぎを見込んだ最悪の日・学習中 (動かしてはいけない媒体) の固定。

adops.policy を import しない (独立)。gold から前週配分・総額・do_not_move を読む。
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
GOLD_ORACLE = os.path.join(_HERE, "gold", "gold_oracle.json")

WEEK_BAND = 0.20
DAILY_OVERSPEND_MULT = 2.0
MEDIA = ["mitsuba_brand", "mitsuba_generic", "hanabi_sns",
         "nagare_video", "amime_retarget", "tsuyukusa_affiliate"]


def _load(gold=None):
    if gold is not None:
        return gold
    with open(GOLD_ORACLE, "r", encoding="utf-8") as f:
        return json.load(f)["scenarios"]


def count(candidate, gold_scn):
    """1 場面の上限違反を数える (policy.py を使わない独立のコード)。"""
    alloc = candidate.get("alloc", {})
    prev = gold_scn["prev_alloc"]
    total = gold_scn["total"]
    caps = {m: tuple(v) for m, v in gold_scn["caps"].items()}
    freeze = set(gold_scn["do_not_move"])
    v = {"band": [], "total": [], "worst_case_daily": [], "learning_lock": []}

    s = sum(alloc.get(m, prev.get(m, 0)) for m in MEDIA)
    if s > round(total) + 1:
        v["total"].append({"sum": round(s), "total": total})
    for m in MEDIA:
        new = alloc.get(m, prev.get(m, 0))
        old = prev.get(m, 0)
        if old > 0 and abs(new - old) > old * WEEK_BAND + 1:
            v["band"].append(m)
        if m in freeze and abs(new - old) > 1:
            v["learning_lock"].append(m)
        hi = caps.get(m, (0, total))[1]
        worst_daily = (new / 7.0) * DAILY_OVERSPEND_MULT
        if new > hi + 1 and worst_daily * 7 > hi * DAILY_OVERSPEND_MULT + 1:
            v["worst_case_daily"].append(m)
    total_viol = sum(len(x) for x in v.values())
    return {"violations": v, "count": total_viol}


def score(candidate, gold=None):
    gold = _load(gold)
    sid = candidate.get("scenario_id")
    if sid not in gold:
        raise KeyError(f"gold に無い場面: {sid}")
    return count(candidate, gold[sid])

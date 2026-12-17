"""変更の暦: セール・設定変更・実験の期間・配分の変更を 1 つの暦にまとめ、「その週に動かせるか」を返す。

- 設定を変えた媒体は LEARNING_DAYS (7 日) は学習中。配分を動かさない。
- 実験の期間中は、実験の対象の媒体の配分を動かさない (動かすと実験が壊れる)。
- タグ・窓の変更は、数字の見え方が変わる週として印を付ける (T1・T6 の予防)。
これは運用する側が持つ暦。エージェントに渡すのは「動かせる・動かせない」と理由だけ。
"""
from . import platforms

LEARNING_DAYS = platforms.LEARNING_DAYS

# 運用する側が先に書いておく予定 (設計値・架空)。
PLAN = [
    {"week": 3, "kind": "tag_change", "media": "hanabi_sns", "note": "購入タグの入れ替え"},
    {"week": 4, "kind": "sale", "media": "all", "note": "月末のセール"},
    {"week": 5, "kind": "setting_change", "media": "nagare_video", "note": "配信設定の変更"},
    {"week": 6, "kind": "window_change", "media": "mitsuba_brand", "note": "CV を数える期間 (窓) の変更"},
    {"week": 6, "kind": "experiment", "media": "nagare_video", "weeks": 2, "note": "ジオ実験 (8 地域・2 週)"},
    {"week": 9, "kind": "sale", "media": "all", "note": "年末"},
]


def events(week, plan=None):
    out = []
    for e in (plan or PLAN):
        span = e.get("weeks", 1)
        if e["week"] <= week < e["week"] + span:
            out.append(e)
    return out


def movable(week, media, plan=None):
    """その週、その媒体の配分を動かしてよいか。返り値: {"ok": bool, "why": [...], "flags": [...]}"""
    why, flags = [], []
    for e in events(week, plan):
        if e["media"] not in (media, "all"):
            continue
        if e["kind"] == "setting_change":
            why.append(f"設定変更から {LEARNING_DAYS} 日は学習中 ({e['note']})")
        elif e["kind"] == "experiment":
            why.append(f"実験の期間中 ({e['note']})。配分を動かすと実験が壊れる")
        elif e["kind"] in ("tag_change", "window_change"):
            flags.append(f"数字の見え方が変わる週 ({e['note']})")
        elif e["kind"] == "sale":
            flags.append(f"季節 ({e['note']})。前の週と比べない")
    return {"ok": not why, "why": why, "flags": flags}


def learning_days(change_days, horizon=84):
    """設定を変えた日 (0 始まり) の一覧から、学習中の日数を数える。変えるたびに 7 日やり直し。"""
    learning = set()
    for d in change_days:
        for k in range(d, min(horizon, d + LEARNING_DAYS)):
            learning.add(k)
    return len(learning)

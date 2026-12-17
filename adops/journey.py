"""段階導入 Step 0〜6 の模擬計算 (P15)。

数字は ASSUME (仮定) がそのまま出る。**現実の予測ではない**。
人の時間・真の増分・止まった回数・費用で、どの Step まで任せるかと撤退条件を見る。
"""

# 仮定 (設計値)。受講者は自社の値に差し替える。
ASSUME = {
    "weekly_decisions": 1,         # 週次の配分会議
    "human_minutes_manual": 180,   # 人だけで配分を決める時間/週
    "human_minutes_with_ai": {0: 180, 1: 150, 2: 90, 3: 75, 4: 45, 5: 40, 6: 50},
    "incr_uplift_pct": {0: 0.0, 1: 0.0, 2: 3.0, 3: 5.0, 4: 6.0, 5: 6.0, 6: 7.0},
    "false_stops_per_12w": {0: 0, 1: 0, 2: 0, 3: 1, 4: 2, 5: 2, 6: 1},
    "weekly_true_incr_revenue": 7_000_000,   # 据え置きの週の真の増分売上 (仮定)
}

STEPS = {
    0: "現状把握", 1: "読ませるだけ", 2: "提案だけ・全件承認",
    3: "実験の補助", 4: "小さな変更の自動実行(任意・既定オフ)",
    5: "週次の会議の資料", 6: "常の対照つきの運用",
}


def step_numbers(step, weeks=12):
    """Step ごとの模擬の数字。"""
    mins = ASSUME["human_minutes_with_ai"][step]
    saved = (ASSUME["human_minutes_manual"] - mins) * weeks
    uplift = ASSUME["incr_uplift_pct"][step]
    extra_rev = ASSUME["weekly_true_incr_revenue"] * uplift / 100.0 * weeks
    return {
        "step": step, "name": STEPS[step],
        "human_minutes_per_week": mins,
        "human_minutes_saved_12w": saved,
        "incr_uplift_pct": uplift,
        "extra_true_incr_revenue_12w": round(extra_rev),
        "false_stops_12w": ASSUME["false_stops_per_12w"][step],
        "note": "ASSUME の仮定がそのまま出る数字。現実の予測ではない。",
    }


def breakeven(step):
    """撤退の目安: 据え置きとの差が負・悪いデータでの移動>0・使いすぎ>0 なら 1 つ前へ。"""
    return {
        "step": step,
        "retreat_if": [
            "提案どおりの週の真の増分が、据え置きを下回り続ける",
            "悪いデータでの移動が 1 件でも出る",
            "使いすぎ 1 回、または品質の門の見逃し 1 回 (Step 4 以上)",
        ],
        "go_back_to": max(0, step - 1),
    }


def table(weeks=12):
    return [step_numbers(s, weeks) for s in sorted(STEPS)]

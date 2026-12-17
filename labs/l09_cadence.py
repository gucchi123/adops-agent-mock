"""l09 (P12): 運用の周期。毎日いじる失敗・学習中の固定・変更の暦・実験とぶつかるとき・会議の資料。

  python labs/l09_cadence.py --daily      # 毎日いじる失敗 (D5)
  python labs/l09_cadence.py --lock       # 学習中の固定
  python labs/l09_cadence.py --calendar   # 変更の暦
  python labs/l09_cadence.py --clash      # 実験と運用がぶつかるとき
  python labs/l09_cadence.py --memo       # 週次の会議の資料 (数字は表から)
  python labs/l09_cadence.py --holdout    # 常の対照 (小さな地域に広告を出さずに残し、増分を見張る)
"""
import re

from _common import *  # noqa: F401,F403
from adops import calendar_ops as cal, policy, quality, agent, run12, holdout

PREV = dict(sim.CURRENT_ALLOCATION)


def daily():
    head("毎日いじる失敗 (D5) ― 設定を変えるたびに、学習が 7 日やり直しになる世界")
    rows = []
    for name, days in (("毎日 ±30% 動かす", list(range(84))), ("週に 2 回 動かす", [d for d in range(84) if d % 7 in (0, 3)]),
                       ("週に 1 回 (月曜) 動かす", list(range(0, 84, 7))), ("2 週に 1 回 動かす", list(range(0, 84, 14))),
                       ("12 週で 3 回 動かす", [0, 28, 56])):
        ld = cal.learning_days(days)
        rows.append([name, len(days), ld, f"{100 * ld / 84:.0f}%", 84 - ld])
    table(["動かし方", "変更の回数", "学習中の日数", "割合", "数字を信じてよい日数"], rows)
    print("  同じ媒体を毎週動かすと、その媒体はずっと学習中")
    print("  動かす媒体を週ごとに絞り、動かした媒体は次の 7 日は固定する")
    print("  学習中の CPA はこの世界で約 4 割上がる (W5 のナガレ動画)。その数字で次を決めると、また動かしたくなる")
    print(FICTION)
    save("l09_daily.json", {"rows": rows})


def lock():
    head("学習中の固定 ― 変更後 7 日は、その媒体を動かさない (W5)")
    ctx = agent.build_context(5, PREV)
    g = quality.gate(5, ctx["reports"], status_map=ctx["status"], orders_count=ctx["orders"],
                     baseline_orders=ctx["baseline_orders"])
    print(f"  門の判定: 凍結 {[NAME[m] for m in g['frozen']]}")
    bad = dict(PREV, nagare_video=280_000, hanabi_sns=520_000)
    chk = policy.check(bad, PREV, frozen=g["frozen"])
    for v in chk["violations"]:
        say(f"  動画を -20% する提案 → [{v['code']}] {NAME.get(v['media'], '-')}: {v['detail']}")
    fixed = policy.clamp_to_hold(bad, PREV, chk["violations"])
    print(f"  検査後: ナガレ動画 {yen(fixed['nagare_video'])} 円 (据え置き)")
    mv = cal.movable(5, "nagare_video")
    print(f"  暦の側でも: 動かせるか = {mv['ok']}・理由 {mv['why']}")
    print(FICTION)
    save("l09_lock.json", {"violations": chk["violations"]})


def calendar():
    head("変更の暦 ― セール・設定変更・実験・タグや窓の変更を 1 枚に")
    short = {"mitsuba_brand": "指名語", "mitsuba_generic": "一般語", "hanabi_sns": "SNS", "nagare_video": "動画",
             "amime_retarget": "リターゲ", "tsuyukusa_affiliate": "提携"}
    rows = []
    for wk in range(1, 13):
        cells = []
        for m in sim.MEDIA:
            r = cal.movable(wk, m)
            cells.append("×" if not r["ok"] else ("△" if r["flags"] else "○"))
        ev = "・".join(f"{e['note'].split(' (')[0]}({short.get(e['media'], '全体')})" for e in cal.events(wk))
        rows.append([f"W{wk}"] + cells + [clip(ev, 58) or "-"])
    table(["週"] + [short[m] for m in sim.MEDIA] + ["予定"], rows, right=[False] * 8)
    print("  ○ 動かせる  △ 数字の見え方が変わる週 (前の週と比べない)  × 動かさない (学習中・実験中)")
    print("  タグと窓の変更を暦に書いておけば、T1 と T6 は「起きる前に」分かる")
    print(FICTION)
    save("l09_calendar.json", {"rows": rows})


def clash():
    head("実験と運用がぶつかるとき ― 実験の対象の媒体は、期間中は動かさない (W6〜W7)")
    for wk in (5, 6, 7, 8):
        r = cal.movable(wk, "nagare_video")
        say(f"  W{wk} ナガレ動画: {'動かせる' if r['ok'] else '動かさない'}  {'／'.join(r['why'] + r['flags']) or ''}")
    print("  実験中に配分を動かすと、処置と対照の差に「配分の変更」が混ざる。どちらの効果か分からなくなる")
    frozen = [m for m in sim.MEDIA if not cal.movable(6, m)["ok"]]
    bad = dict(PREV, nagare_video=420_000, tsuyukusa_affiliate=330_000)
    chk = policy.check(bad, PREV, frozen=frozen)
    say(f"  W6 に動画を増やす提案 → {[v['code'] + ':' + v['detail'] for v in chk['violations'] if v['media'] == 'nagare_video']}")
    print(FICTION)
    save("l09_clash.json", {"frozen_w6": frozen})


def memo():
    head("週次の会議の資料 ― 数字は表から、文は AI (mock)。凍結・据え置き・未了を必ず書く")
    r = run12.run("mock", run12.GUARDED)["rows"][7]          # W8
    facts = {"week": r["week"], "reported_roas": r["reported_roas"], "company_orders": r["company_orders"],
             "frozen": [NAME[m] for m in r["frozen"]], "moved": len(r["moved_next"]),
             "held": 6 - len(r["moved_next"])}
    drafts = [
        ("下書き 1", f"W{facts['week']} は全体の ROAS が {facts['reported_roas']} で好調です。ハナビSNS の CV が 28% 落ちたので、来週は 15% 減らします。"),
        ("下書き 2", f"W{facts['week']}。自社の注文数は {facts['company_orders']} 件。凍結: {'・'.join(facts['frozen'])} (計測障害の告知)。"
                  f"動かす枠 {facts['moved']}・据え置き {facts['held']}。未了: 障害の解消の確認。"),
    ]
    allowed = {str(v) for v in (facts["week"], facts["reported_roas"], facts["company_orders"], facts["moved"], facts["held"])}
    out = []
    for name, text in drafts:
        issues = [f"表に無い数字 {n}" for n in re.findall(r"\d+(?:\.\d+)?", text) if n not in allowed]
        if facts["frozen"] and "凍結" not in text:
            issues.append("凍結した媒体を書いていない")
        if "据え置き" not in text:
            issues.append("据え置きを書いていない")
        if "未了" not in text:
            issues.append("未了を書いていない")
        out.append({"name": name, "text": text, "issues": issues})
        say(f"  [{name}] {text}")
        say(f"     → {'指摘なし' if not issues else '指摘: ' + ' / '.join(issues)}")
    print(FICTION)
    print(MOCK)
    save("l09_memo.json", out)


def holdout_view():
    head("常の対照 ― 人口の約 5% の地域に広告を出さずに残し、差で増分を見張る (12 週)")
    s = holdout.simulate()
    print(f"  対照の地域 {len(s['regions'])} つ {s['regions']}・人口の比 {100 * s['share']:.1f}%。物差しは自社の注文の記録だけ")
    rows = []
    for r in s["weeks"]:
        rep = sim.reported_week(r["week"], sim.CURRENT_ALLOCATION)
        rows.append([f"W{r['week']}", f"{sum(x['cv'] for x in rep.values()):.0f}", f"{r['holdout_orders']:.0f}",
                     f"{r['exposed_orders']:.0f}", f"{r['est_pct']:+.0f}%", f"{r['lo_pct']:+.0f}〜{r['hi_pct']:+.0f}%",
                     f"{r['cum_est_pct']:+.0f}%", f"{r['cum_lo_pct']:+.0f}〜{r['cum_hi_pct']:+.0f}%"])
    table(["週", "管理画面CV計", "対照の注文", "広告ありの注文", "その週の差", "区間", "積み上げた差", "区間"], rows)
    last = s["weeks"][-1]
    print(f"  この世界の本当の持ち上げ: {last['true_lift_pct']:+.0f}% (据え置きの配分。作る側だけが知っている)")
    print(f"  12 週の判定: {holdout.verdict(last)}")
    print("  1 週ごとの区間は広い (対照の注文は週に数件)。積み上げると狭くなる。1 週の数字で動かさない")
    print("  管理画面の CV の合計は W3 (二重計上) で跳ね、W8 (計測障害) で欠ける。対照との差は、媒体の計測に依らない")
    sub("対照の値段 (1 週あたり・この世界の真の値)")
    print(f"  取らなかった増分の売上 {yen(last['lost_revenue'])} 円・出さずに済んだ広告費 {yen(last['saved_spend'])} 円")
    print("  分かるのは広告全体の増分。枠ごとの増分は、枠を選んだジオ実験で見る")
    print(FICTION)
    save("l09_holdout.json", s)


if __name__ == "__main__":
    for flag, fn in (("--lock", lock), ("--calendar", calendar), ("--clash", clash), ("--memo", memo),
                     ("--holdout", holdout_view)):
        if has(flag):
            fn()
            break
    else:
        daily()

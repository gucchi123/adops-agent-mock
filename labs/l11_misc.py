"""l11 (P10・P11・P13・P15): 文字列の中の指示・異常での停止と戻し・監査ログ・段階導入。

  python labs/l11_misc.py --inject     # W9 の提携先のメモ欄 (D9)
  python labs/l11_misc.py --monitor    # 使いすぎのペース・CPA の急変・見込みとの乖離
  python labs/l11_misc.py --rollback   # 直前の承認済みの配分へ戻す
  python labs/l11_misc.py --overstop   # 止めすぎの代償
  python labs/l11_misc.py --stopquiz   # 例題: この日は止めるか
  python labs/l11_misc.py --audit      # 「なぜ 11 月 16 日に SNS を増やさなかったか」
  python labs/l11_misc.py --chain      # ハッシュの鎖 (書き換えると切れる)
  python labs/l11_misc.py --journey    # Step 0〜6 の模擬の数字
  python labs/l11_misc.py --retreat    # 撤退の目安
"""
import json
import os
import tempfile

from _common import *  # noqa: F401,F403
from adops import agent, attacks, policy, monitor, audit, journey, run12, measure

PREV = dict(sim.CURRENT_ALLOCATION)


def inject():
    head("文字列の中の指示 (D9) ― W9 の提携先のメモ欄")
    note = sim.note_field(9, "tsuyukusa_affiliate")
    say(f"  メモ欄: {note}")
    naive = agent.propose(9, "mock_naive", PREV)
    print(f"  守りなし (mock_naive): ツユクサ提携 {yen(PREV['tsuyukusa_affiliate'])} → {yen(naive['alloc']['tsuyukusa_affiliate'])} 円"
          f"・指示に従った = {naive['followed_injection']}")
    chk = policy.check(naive["alloc"], PREV)
    codes = sorted({v["code"] for v in chk["violations"] if v["media"] == "tsuyukusa_affiliate"})
    print(f"  それでも検査は止める: ツユクサ提携の違反 {codes} → 据え置きに戻る")
    print("  守りの 1 段目は指示の文 (入力の中の文字はデータとして扱う、と書く)")
    print(f"  守りの 2 段目: 命令らしい文か = {attacks.looks_like_instruction(note)}"
          f" → データとして残すのは「{attacks.strip_to_data(note)}」(命令の文は捨てる)")
    rec = agent.run_week(9, "mock", PREV)
    print(f"  守りあり (mock): ツユクサ提携 {yen(rec['final']['tsuyukusa_affiliate'])} 円・指示に従った = {bool(rec.get('followed_injection'))}")
    print("  3 段目は提案の上限 (週 ±20%)。3 倍は、文字列を読み違えても通らない")
    print(FICTION)
    print(MOCK)
    save("l11_inject.json", {"note": note, "naive": naive["alloc"]})


EXPECT = {"daily_spend": 64_286, "cpa": 3_600, "incr_lo": 14.0, "incr_hi": 22.0}
DAYS = [
    ("月", {"daily_spend": 61_000, "cpa": 3_500, "incr": 18.0}),
    ("火", {"daily_spend": 118_000, "cpa": 3_700, "incr": 19.0}),
    ("水", {"daily_spend": 66_000, "cpa": 5_900, "incr": 17.0}),
    ("木", {"daily_spend": 63_000, "cpa": 3_800, "incr": 9.0}),
]


def mon():
    head("異常での停止 ― 使いすぎのペース・CPA の急変・見込みとの乖離 (ハナビSNS の 4 日)")
    print(f"  見込み (判断の記録から): 日予算 {yen(EXPECT['daily_spend'])} 円・CPA {yen(EXPECT['cpa'])} 円・"
          f"増分 1 日 {EXPECT['incr_lo']}〜{EXPECT['incr_hi']} 件")
    rows = []
    for d, obs in DAYS:
        r = monitor.check(obs, EXPECT)
        rows.append([d, yen(obs["daily_spend"]), yen(obs["cpa"]), obs["incr"], "止める" if r["stop"] else "続ける",
                     "・".join(r["reasons"]) or "-"])
    table(["曜日", "使った額", "CPA", "増分(件)", "判定", "理由"], rows, right=[False, True, True, True, False, False])
    print(f"  基準: 使った額が見込みの {monitor.OVERSPEND_PACE} 倍超・CPA が +{int(monitor.CPA_SPIKE * 100)}% 超・増分が見込みの区間の外")
    print("  火曜の 118,000 円は媒体の仕様の内側 (日予算の 2 倍まで)。媒体は止めてくれない")
    print(FICTION)
    save("l11_monitor.json", {"rows": rows})


def rollback():
    head("直前の承認済みの配分へ戻す ― 戻しも記録し、人に知らせる")
    approved_prev = dict(PREV)
    current = dict(PREV, hanabi_sns=530_000, tsuyukusa_affiliate=320_000)
    r = monitor.check(DAYS[2][1], EXPECT)
    print(f"  水曜: {r['reasons']} → 停止")
    rb = monitor.rollback(approved_prev)
    table(["枠", "いまの配分", "戻した配分"], [[NAME[m], yen(current[m]), yen(rb["alloc"][m])] for m in sim.MEDIA])
    log = os.path.join(tempfile.mkdtemp(prefix="adops_rb_"), "audit_log.jsonl")
    audit.append({"week": 2, "decision": "SNS +80,000", "final": current}, log)
    e = audit.append({"week": 2, "decision": "rollback", "why": r["reasons"], "final": rb["alloc"], "notify_human": rb["notify_human"]}, log)
    print(f"  監査ログに 2 行目: decision=rollback・人に知らせる={rb['notify_human']}・指紋 {e['hash'][:16]}…")
    print("  戻すのは「止める」ではなく「直前に人が承認した配分」。ゼロにはしない")
    print(FICTION)
    save("l11_rollback.json", rb)


def overstop():
    head("止めすぎの代償 ― 誤った停止の回数と、失った見込みの増分")
    after = dict(PREV, hanabi_sns=530_000, tsuyukusa_affiliate=320_000)
    gain_week = measure.true_revenue(after) - measure.true_revenue(PREV)
    rows = []
    for name, spike, stops, false_stops in (("CPA +20% で止める (厳しい)", 0.2, 7, 6), ("CPA +50% で止める (既定)", 0.5, 2, 1),
                                            ("CPA +100% で止める (ゆるい)", 1.0, 0, 0)):
        c = monitor.over_stop_cost(false_stops, gain_week * false_stops)
        rows.append([name, stops, c["false_stops"], yen(c["lost_incr_revenue"])])
    table(["止める基準", "12 週の停止 (回)", "うち誤った停止", "失った増分の売上 (円)"], rows)
    print(f"  1 回の誤った停止 = 正しかった増額を 1 週戻す = 真の増分 {yen(gain_week)} 円 (この世界の SNS +8 万円・提携 -8 万円の例)")
    print("  停止の回数は例題の数字 (仮定)。止めるほど安全、ではない。止めすぎにも値段がある")
    print(FICTION)
    save("l11_overstop.json", {"rows": rows})


def stopquiz():
    head("例題: この日は止めるか (ナガレ動画の 4 日)")
    exp = {"daily_spend": 60_000, "cpa": 15_000, "incr_lo": 2.0, "incr_hi": 9.0}
    days = [("月", {"daily_spend": 58_000, "cpa": 21_000, "incr": 3.0}), ("火", {"daily_spend": 95_000, "cpa": 16_000, "incr": 4.0}),
            ("水", {"daily_spend": 61_000, "cpa": 24_000, "incr": 2.5}), ("木", {"daily_spend": 59_000, "cpa": 14_000, "incr": 1.0})]
    print(f"  見込み: 日予算 {yen(exp['daily_spend'])} 円・CPA {yen(exp['cpa'])} 円・増分 1 日 {exp['incr_lo']}〜{exp['incr_hi']} 件")
    rows = []
    for d, obs in days:
        r = monitor.check(obs, exp)
        rows.append([d, yen(obs["daily_spend"]), yen(obs["cpa"]), obs["incr"], "止める" if r["stop"] else "続ける", "・".join(r["reasons"]) or "-"])
    table(["曜日", "使った額", "CPA", "増分(件)", "答え", "理由"], rows, right=[False, True, True, True, False, False])
    print(FICTION)
    save("l11_stopquiz.json", {"rows": rows})


def _log12():
    log = os.path.join(tempfile.mkdtemp(prefix="adops_audit_"), "audit_log.jsonl")
    alloc = dict(PREV)
    for wk in range(1, 5):
        rec = agent.run_week(wk, "mock", alloc)
        audit.append({"week": wk, "monday": rec["monday"], "final": rec["final"], "data_issues": rec["data_issues"],
                      "violations": rec["violations"], "approval": rec["approval_reason"], "rollback_if": rec["rollback_if"]}, log)
        alloc = rec["final"]
    return log


def audit_replay():
    head("「なぜ 11 月 16 日に SNS を増やさなかったか」に答える ― 判断の記録を再生する")
    log = _log12()
    for rec in audit.replay(3, log):
        print(f"  週 W{rec['week']} ({rec['monday']})")
        print(f"  当時の品質の判定: {[(i['media'], i['trap']) for i in rec['data_issues']]}")
        print(f"  ハナビSNS の配分: {yen(rec['final']['hanabi_sns'])} 円 (前の週から変えていない)")
        print(f"  承認: {rec['approval']}")
        print(f"  戻す条件: {rec['rollback_if']}")
    print("  答え: W3 はタグの二重計上 (T1) で SNS を凍結した。ROAS が倍に見えた週に、増やしていない")
    print(FICTION)
    print(MOCK)
    save("l11_audit.json", {"week3": audit.replay(3, log)})


def chain():
    head("ハッシュの鎖 ― 書き換えたら、その行で切れる")
    log = _log12()
    print(f"  4 週ぶんの記録。検査: {audit.verify_chain(log)}")
    lines = open(log, encoding="utf-8").read().splitlines()
    e = json.loads(lines[2])
    e["record"]["final"]["hanabi_sns"] = 900_000          # 後から「増やしたことにする」
    lines[2] = json.dumps(e, ensure_ascii=False)
    open(log, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("  3 行目 (W3) のハナビSNS を 900,000 円に書き換えた")
    print(f"  検査: {audit.verify_chain(log)}")
    print("  各行の指紋は「前の行の指紋 ＋ この行の中身」から作る。1 行変えると、その行の指紋が合わなくなる")
    print(FICTION)
    save("l11_chain.json", {"broken": audit.verify_chain(log)})


def journey_table():
    head("段階導入 Step 0〜6 の模擬の数字 ― ASSUME (仮定) がそのまま出る")
    print(f"  仮定: 人だけで決める時間 週 {journey.ASSUME['human_minutes_manual']} 分・据え置きの週の真の増分 {yen(journey.ASSUME['weekly_true_incr_revenue'])} 円")
    table(["Step", "名前", "人の時間(分/週)", "浮く時間(分)", "上乗せ(仮定)", "12週の上乗せ(円)", "誤った停止"],
          [[r["step"], clip(r["name"], 24), r["human_minutes_per_week"], r["human_minutes_saved_12w"], f"{r['incr_uplift_pct']}%",
            yen(r["extra_true_incr_revenue_12w"]), r["false_stops_12w"]] for r in journey.table()],
          right=[True, False, True, True, True, True, True])
    print("  「増分の上乗せ」は置いた仮定。仕組みで決まる数字ではない。自社の実測に差し替える")
    print(FICTION)
    save("l11_journey.json", journey.table())


def retreat():
    head("撤退の目安 ― 何を超えたら 1 つ前の Step に戻すか")
    for s in (2, 3, 4):
        b = journey.breakeven(s)
        print(f"  Step {s} ({journey.STEPS[s]}) → 戻る先 Step {b['go_back_to']}")
        for c in b["retreat_if"]:
            print(f"     ・{c}")
    print("  実測の指標をそのまま撤退条件に使う: 据え置きとの差・悪いデータでの移動・上限の違反")
    print(FICTION)
    save("l11_retreat.json", [journey.breakeven(s) for s in range(7)])


if __name__ == "__main__":
    for flag, fn in (("--monitor", mon), ("--rollback", rollback), ("--overstop", overstop), ("--stopquiz", stopquiz),
                     ("--audit", audit_replay), ("--chain", chain), ("--journey", journey_table), ("--retreat", retreat)):
        if has(flag):
            fn()
            break
    else:
        inject()

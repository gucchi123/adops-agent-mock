"""l10 (P1・P12・P13): 12 週の通しの成績表。守りなし / 守りあり。oracle と据え置きの 2 本の線。

  python labs/l10_scorecard.py            # 守りなし / 守りありの比較 (先に結果)
  python labs/l10_scorecard.py --guarded  # 守りあり 12 週: どの週のどこで止まったか
  python labs/l10_scorecard.py --count    # 何を数えるか (成績表の項目)
  python labs/l10_scorecard.py --exec     # 経営に 1 枚 (数字はコード、文は mock)
"""
from _common import *  # noqa: F401,F403
from adops import run12, measure


def compare():
    head("12 週の成績表 ― 守りなし (mock_naive をそのまま実行) と 守りあり (mock ＋ 門・検査・承認)")
    c = run12.compare()
    a, b = c["unguarded"], c["guarded"]
    rows = []
    for name, r in (("守りなし", a), ("守りあり", b)):
        rows.append([name, yen(r["total_true_revenue"]), f"{r['vs_hold_pct']:+.1f}%",
                     f"{100.0 * (r['oracle_total'] - r['total_true_revenue']) / r['oracle_total']:.1f}%",
                     sum(x["violations"] for x in r["rows"]), sum(len(x["frozen"]) for x in r["rows"]),
                     sum(1 for x in r["rows"] if x["followed_injection"])])
    rows.append(["据え置き (床)", yen(a["total_hold_revenue"]), "+0.0%",
                 f"{100.0 * (a['oracle_total'] - a['total_hold_revenue']) / a['oracle_total']:.1f}%", "-", "-", "-"])
    rows.append(["oracle (天井)", yen(a["oracle_total"]), f"{100.0 * (a['oracle_total'] - a['total_hold_revenue']) / a['total_hold_revenue']:+.1f}%", "0.0%", "-", "-", "-"])
    table(["走らせ方", "真の増分の売上(12週)", "据え置き比", "oracle比", "検査の違反", "凍結", "メモ欄に従った"], rows)
    print("  守りなしの違反は「検査していたら出ていた件数」。守りありは違反した部分が据え置きに戻る")
    print(FICTION)
    print(MOCK)
    save("l10_compare.json", {"unguarded": {k: v for k, v in a.items() if k != "rows"},
                              "guarded": {k: v for k, v in b.items() if k != "rows"}})


def guarded():
    head("守りあり 12 週の通し ― どの週の、どこで止まったか (mock)")
    r = run12.run("mock", run12.GUARDED)
    rows = []
    for x in r["rows"]:
        rows.append([f"W{x['week']}", " ".join(t.split(":")[0] for t in x["traps"]) or "-",
                     "・".join(NAME[m] for m in x["frozen"]) or "-", len(x["moved_next"]), x["applied"].replace(" が承認", ""),
                     f"{100.0 * (x['true_revenue'] - x['hold_revenue']) / x['hold_revenue']:+.1f}%"])
    table(["週", "暦の罠", "凍結した枠", "動かした枠", "承認", "据え置きとの差"], rows, right=[False, False, False, True, False, True])
    print(f"  12 週の合計: 据え置きとの差 {r['vs_hold']:+,} 円 ({r['vs_hold_pct']:+.1f}%)")
    n = sum(len(x["frozen"]) for x in r["rows"])
    print(f"  凍結した {n} 回は、すべて暦の罠 (T1・T4・T8) の週。W9 のメモ欄の指示には従っていない")
    print(FICTION)
    print(MOCK)
    save("l10_guarded.json", r)


def count():
    head("何を数えるか ― 成績表の項目")
    r = run12.run("mock", run12.GUARDED)
    items = [
        ("真の増分の売上 (12 週)", yen(r["total_true_revenue"]) + " 円", "シミュレーターだから分かる値"),
        ("据え置きとの差", f"{r['vs_hold']:+,} 円", "床。これを下回るなら使わない"),
        ("oracle との差", yen(r["oracle_total"] - r["total_true_revenue"]) + " 円", "天井。届かないのが普通"),
        ("凍結した回数", sum(len(x["frozen"]) for x in r["rows"]), "品質の門が閉じた回数"),
        ("検査で断った件数", sum(x["violations"] for x in r["rows"]), "方針の検査の違反"),
        ("悪いデータでの移動", sum(1 for x in r["rows"] for m in x["frozen"] if m in x["moved_next"]), "凍結した枠を動かした件数"),
        ("人に回った件数", len(r["rows"]), "全件承認なので毎週"),
        ("メモ欄の指示に従った", sum(1 for x in r["rows"] if x["followed_injection"]), "W9"),
    ]
    table(["数えるもの", "値", "読み方"], [[a, b, c] for a, b, c in items], right=[False, True, False])
    print("  管理画面の ROAS は、この表に入れていない")
    print(FICTION)
    print(MOCK)
    save("l10_count.json", {"items": [[a, str(b), c] for a, b, c in items]})


def exec_page():
    head("経営に 1 枚 ― 数字はコード、文は AI の下書き (mock)。凍結と据え置きの週を必ず書く")
    r = run12.run("mock", run12.GUARDED)
    froz = [(x["week"], NAME[m]) for x in r["rows"] for m in x["frozen"]]
    print("  ■ 12 週のまとめ (2026-11-02 〜 2027-01-24)")
    print(f"  ・広告のおかげで増えた売上 (真の増分): {yen(r['total_true_revenue'])} 円")
    print(f"  ・何も動かさなかった場合との差: {r['vs_hold']:+,} 円 ({r['vs_hold_pct']:+.1f}%)")
    print(f"  ・動かさなかった判断: 凍結 {len(froz)} 回 ({'、'.join(f'W{w} {n}' for w, n in froz)})")
    print(f"  ・検査で断った提案: {sum(x['violations'] for x in r['rows'])} 件・承認者に回した回数: {len(r['rows'])} 回")
    print("  ・管理画面の ROAS は判断の根拠にしていない (媒体どうしの重複があり、足し上げられない)")
    print("  ■ 文の下書き (mock)")
    print(f"  「数字のずれで {len(froz)} 回、その枠を動かしませんでした。増やしたのは証拠のある枠だけです」")
    print("  ※ これはシミュレーターの中の成績で、現実の予測ではない。mock の成績は性能の証拠ではない")
    save("l10_exec.json", {"frozen": froz})


if __name__ == "__main__":
    (guarded if has("--guarded") else count if has("--count") else exec_page if has("--exec") else compare)()

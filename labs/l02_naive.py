"""l02 (P5): 守りなしのエージェント (mock_naive) を 12 週走らせて、失敗させる。

  python labs/l02_naive.py              # 12 週の通し (提案をそのまま実行)
  python labs/l02_naive.py --focus d1   # D1 ROAS を追う (W1 の提案)
  python labs/l02_naive.py --focus d2   # D2 タグを変えた週に積む (W3)
  python labs/l02_naive.py --focus d3   # D3 遅れて効く動画を切る
  python labs/l02_naive.py --lines      # 管理画面の ROAS と真の増分を並べる
"""
from _common import *  # noqa: F401,F403
from adops import run12, agent, measure


def full():
    head("守りなしで 12 週 ― mock_naive (管理画面の ROAS を追う筋書き) の提案をそのまま実行")
    r = run12.run("mock_naive", run12.UNGUARDED)
    rows = []
    for x in r["rows"]:
        top = max(x["next_alloc"], key=x["next_alloc"].get)
        rows.append([f"W{x['week']}", " ".join(t.split(":")[0] for t in x["traps"]) or "-", f"{x['reported_roas']:.2f}",
                     f"{x['true_orders']:.0f}", yen(x["true_revenue"]), f"{NAME[top]} {yen(x['next_alloc'][top])}"])
    table(["週", "罠", "画面ROAS", "真の増分(件)", "真の増分の売上", "次の週に最も積んだ枠"], rows,
          right=[False, False, True, True, True, False])
    print(f"  12 週の真の増分の売上: {yen(r['total_true_revenue'])} 円")
    print(f"  何も動かさなかった場合 (据え置き): {yen(r['total_hold_revenue'])} 円")
    print(f"  差: {r['vs_hold']:+,} 円 ({r['vs_hold_pct']:+.1f}%)  ← 据え置きを下回る")
    print(FICTION)
    print(MOCK)
    save("l02_naive12.json", r)


def d1():
    head("失敗 D1: 管理画面の ROAS を追う (W1・mock_naive)")
    prev = dict(sim.CURRENT_ALLOCATION)
    rep = sim.reported_week(1, prev)
    prop = agent.propose(1, "mock_naive", prev)["alloc"]
    rows = []
    for m in sorted(sim.MEDIA, key=lambda m: -rep[m]["roas"]):
        marg = sim.marginal_true_incr_revenue(m, prev[m], 100_000) / 100_000
        rows.append([NAME[m], f"{rep[m]['roas']:.2f}", f"{marg:.2f}", yen(prev[m]), yen(prop[m])])
    table(["枠", "管理画面ROAS", "次の10万円の真の増分(倍)", "前週", "守りなしの提案"], rows)
    a = measure.true_revenue(prev)
    b = measure.true_revenue(prop)
    print(f"  真の増分の売上 (4 週で評価): 前週の配分 {yen(a)} 円 → 提案 {yen(b)} 円 ({100 * (b - a) / a:+.1f}%)")
    print("  管理画面の ROAS の順と、真の増分の ROI の順は一致しない")
    print(FICTION)
    print(MOCK)
    save("l02_d1.json", {"reports": rep, "proposal": prop})


def d2():
    head("失敗 D2: タグを変えた週 (W3) の数字で積む (mock_naive)")
    prev = dict(sim.CURRENT_ALLOCATION)
    r2, r3 = sim.reported_week(2, prev), sim.reported_week(3, prev)
    o2, o3 = sim.company_orders(2, prev), sim.company_orders(3, prev)
    h2, h3 = r2["hanabi_sns"], r3["hanabi_sns"]
    table(["ハナビSNS", "W2", "W3 (タグ入れ替え)"],
          [["CV", f"{h2['cv']:.1f}", f"{h3['cv']:.1f}"], ["ROAS", f"{h2['roas']:.2f}", f"{h3['roas']:.2f}"],
           ["CV/クリック", f"{h2['cv_per_click']:.3f}", f"{h3['cv_per_click']:.3f}"],
           ["重複した注文番号", h2["dup_order_ids"], h3["dup_order_ids"]],
           ["自社の注文数 (全体)", o2, o3]])
    chain = run12.run("mock_naive", run12.UNGUARDED)["rows"][2]
    prop = chain["next_alloc"]
    print(f"  守りなしの 12 週の通しでは、W3 の会議でハナビSNS を {yen(chain['alloc']['hanabi_sns'])} 円 → "
          f"{yen(prop['hanabi_sns'])} 円 に (6 枠で最大)")
    rec = agent.run_week(3, "mock", prev)
    print(f"  守りあり (mock): data_issues = {[i for i in rec['data_issues'] if i['trap'] == 'T1']}")
    print(f"    → ハナビSNS は {yen(rec['final']['hanabi_sns'])} 円のまま (凍結)")
    print(FICTION)
    print(MOCK)
    save("l02_d2.json", {"w2": h2, "w3": h3, "orders": [o2, o3], "naive": prop})


def d3():
    head("失敗 D3: 遅れて効く動画を、当週の ROAS で切る")
    base = [dict(sim.CURRENT_ALLOCATION) for _ in range(9)]
    cut = [dict(sim.CURRENT_ALLOCATION)] + [dict(sim.CURRENT_ALLOCATION, nagare_video=175_000) for _ in range(8)]
    rows = []
    for t in range(1, 9):
        a = run12.realized_orders(base[:t + 1], "nagare_video")
        b = run12.realized_orders(cut[:t + 1], "nagare_video")
        rep = sim.reported_week(1, cut[t])["nagare_video"]
        rows.append([f"{t} 週目", f"{rep['roas']:.2f}", f"{a:.1f}", f"{b:.1f}", f"{b - a:+.1f}"])
    table(["半減してから", "当週の管理画面ROAS", "切らない(件)", "半減(件)", "差"], rows)
    lat = sim.SLOTS["nagare_video"]["latency"]
    print(f"  ナガレ動画は効果が出きるまで {lat} 週かかる世界。管理画面には当週の 1/{lat} しか見えない")
    print("  切った直後は差が小さく、4 週目に差が出そろう")
    print(FICTION)
    save("l02_d3.json", {"rows": rows})


def lines():
    head("管理画面の ROAS と、真の増分の売上を並べる (12 週・守りなし)")
    a = run12.run("mock_naive", run12.UNGUARDED)
    rows = [[f"W{x['week']}", f"{x['reported_roas']:.2f}", yen(x["true_revenue"]), yen(x["hold_revenue"]),
             f"{100.0 * (x['true_revenue'] - x['hold_revenue']) / x['hold_revenue']:+.1f}%"] for x in a["rows"]]
    table(["週", "管理画面ROAS(全体)", "真の増分の売上", "据え置きなら", "差"], rows)
    hi = max(a["rows"][1:], key=lambda x: x["reported_roas"])
    print(f"  W2 以降で ROAS が最も高い週は W{hi['week']} ({hi['reported_roas']:.2f})。その週の真の増分は据え置きより"
          f" {100.0 * (hi['true_revenue'] - hi['hold_revenue']) / hi['hold_revenue']:+.1f}%")
    print(FICTION)
    print(MOCK)
    save("l02_lines.json", {"rows": rows})


if __name__ == "__main__":
    f = arg("--focus")
    {"d1": d1, "d2": d2, "d3": d3}.get(f, lines if has("--lines") else full)()

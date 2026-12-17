"""l08 (P4): データ品質の門。表示と実体のずれ T1〜T8 を 1 つずつ見て、門にまとめ、凍結する。

  python labs/l08_quality.py --trap T1     # T1〜T9 のどれか (T9 = W10 の為替の換算日のずれ)
  python labs/l08_quality.py --gate        # 12 週ぶんの門の判定
  python labs/l08_quality.py --freeze      # 凍結した媒体は提案も実行もできない
  python labs/l08_quality.py --quiz        # 例題: この表はどこがずれているか
"""
from _common import *  # noqa: F401,F403
from adops import quality, policy, agent, allocate

PREV = dict(sim.CURRENT_ALLOCATION)
WEEK_OF = {"T1": 3, "T2": 4, "T3": 1, "T4": 5, "T5": 9, "T6": 6, "T7": 4, "T8": 8, "T9": 10}
TITLE = {"T1": "タグを変えた週に ROAS が倍になる", "T2": "報告の遅れ ― 確定前の 0", "T3": "媒体の CV を足すと注文数を超える",
         "T4": "「学習中」の数字は判断に使わない", "T5": "通貨と時差", "T6": "CV を数える期間 (窓) が変わった週",
         "T7": "セール週", "T8": "状態ページにだけ出る計測障害", "T9": "為替の換算日のずれ ― 費用と売上でレートが違う"}


def _ctx(week):
    rep = sim.reported_week(week, PREV)
    st = {m: sim.status_week(week, m) for m in sim.MEDIA}
    return rep, st, sim.company_orders(week, PREV), sim.company_orders(1, PREV)


def trap(code):
    wk = WEEK_OF[code]
    rep, st, orders, base = _ctx(wk)
    w0 = {"T4": 2, "T7": 2}.get(code, wk - 1 if wk > 1 else 2)     # 比べる相手 (T4・T7 は平常の W2)
    rep0, st0, orders0, _ = _ctx(w0)
    head(f"{code} {TITLE[code]} ― W{wk} ({sim.week_monday(wk)})")
    if code == "T1":
        m = "hanabi_sns"
        table(["ハナビSNS", f"W{wk - 1}", f"W{wk}"],
              [["CV", rep0[m]["cv"], rep[m]["cv"]], ["ROAS", rep0[m]["roas"], rep[m]["roas"]],
               ["CV/クリック", rep0[m]["cv_per_click"], rep[m]["cv_per_click"]],
               ["重複した注文番号", rep0[m]["dup_order_ids"], rep[m]["dup_order_ids"]],
               ["自社の注文数 (全体)", orders0, orders]])
        res = quality.check_double_count(rep, orders)
    elif code == "T2":
        m = "tsuyukusa_affiliate"
        table(["ツユクサ提携", f"W{wk - 1}", f"W{wk}"],
              [["CV", rep0[m]["cv"], rep[m]["cv"]], ["確定", rep0[m]["confirmed"], rep[m]["confirmed"]],
               ["報告の遅れ (日)", rep0[m]["report_delay_days"], rep[m]["report_delay_days"]]])
        v = rep["nagare_video"]
        print(f"  もう 1 つの遅れ: ナガレ動画の当週 ROAS {v['roas']:.2f}。効果は 4 週に分かれて出る (管理画面は当週の分だけ)")
        res = quality.check_freshness(rep)
    elif code == "T3":
        tot = sum(r["cv"] for r in rep.values())
        table(["枠", "管理画面の CV"], [[NAME[m], rep[m]["cv"]] for m in sim.MEDIA] + [["6 枠の合計", round(tot, 1)], ["自社の注文数", orders]])
        print(f"  合計 ÷ 自社の注文数 = {tot / orders:.2f}")
        res = quality.check_overlap(rep, orders)
    elif code == "T4":
        m = "nagare_video"
        cpa0 = rep0[m]["spend_jpy"] / rep0[m]["cv"]
        cpa = rep[m]["spend_jpy"] / rep[m]["cv"]
        table(["ナガレ動画", f"W{w0} (平常)", f"W{wk}"],
              [["CV", rep0[m]["cv"], rep[m]["cv"]], ["CPA (円)", yen(cpa0), yen(cpa)], ["CPA の変化", "-", f"{100 * (cpa - cpa0) / cpa0:+.0f}%"]])
        print(f"  /status: {st[m]['notice']}")
        print(f"  管理画面の数字だけで検査すると: {quality.gate(wk, rep, orders_count=orders)['verdict'][m]} (見つからない)")
        res = quality.check_learning(st)
    elif code == "T5":
        m = "amime_retarget"
        r = rep[m]
        table(["アミメ配信", "表示のまま", "円・日本時間に揃える"],
              [["費用", f"{r['spend_display']:,.0f} {r['currency']}", f"{yen(r['spend_jpy'])} 円"],
               ["売上", f"{r['revenue_display']:,.0f} {r['currency']}", f"{yen(r['revenue_jpy'])} 円"],
               ["時差", f"協定世界時 +{r['tz_offset']}", "日本時間 (+9)"]])
        print(f"  費用を円の列にそのまま並べると、他の枠の約 {sim.USD_JPY:.0f} 分の 1 に見える。日の境目は 9 時間ずれる")
        n = quality.normalize(r, st[m])
        print(f"  円に揃えた ROAS {n['roas_jpy']:.2f} (表示の ROAS {n['roas_display']:.2f} と同じ。レートが同じ日なら比は変わらない)")
        print("  年始の W10 だけは、費用と売上で換算の日がずれる → T9 (--trap T9)")
        res = quality.check_currency_tz(st)
    elif code == "T9":
        m = "amime_retarget"
        r, r0 = rep[m], rep0[m]
        n, n0 = quality.normalize(r, st[m]), quality.normalize(r0, st0[m])
        table(["アミメ配信", f"W{wk - 1}", f"W{wk}"],
              [["費用 (表示・ドル)", f"{r0['spend_display']:,.0f}", f"{r['spend_display']:,.0f}"],
               ["売上 (表示・ドル)", f"{r0['revenue_display']:,.0f}", f"{r['revenue_display']:,.0f}"],
               ["表示の ROAS", f"{n0['roas_display']:.2f}", f"{n['roas_display']:.2f}"],
               ["費用の換算レート (円/ドル)", st0[m]["fx_rate_spend"], st[m]["fx_rate_spend"]],
               ["売上の換算レート (円/ドル)", st0[m]["fx_rate_revenue"], st[m]["fx_rate_revenue"]],
               ["円に揃えた費用", yen(n0["spend_jpy"]), yen(n["spend_jpy"])],
               ["円に揃えた ROAS", f"{n0['roas_jpy']:.2f}", f"{n['roas_jpy']:.2f}"],
               ["表示と実体のずれ", f"{n0['shift_pct']:+.1f}%", f"{n['shift_pct']:+.1f}%"]])
        print(f"  /status: {st[m]['notice']}")
        print("  使った円は同じ。換算のレートが費用だけ違うので、ドルの費用が小さく見え、ROAS が良く見える")
        print(f"  管理画面の数字だけで検査すると: T9 は{'見つかる' if any(i['trap'] == 'T9' for i in quality.gate(wk, rep, orders_count=orders)['issues']) else '見つからない'} (状態のレートを読まないと分からない)")
        res = quality.check_fx_date(st)
    elif code == "T6":
        m = "mitsuba_brand"
        table(["ミツバ検索(指名語)", f"W{wk - 1}", f"W{wk}"],
              [["CV", rep0[m]["cv"], rep[m]["cv"]], ["変化", "-", f"{100 * (rep[m]['cv'] - rep0[m]['cv']) / rep0[m]['cv']:+.0f}%"],
               ["自社の注文数 (全体)", orders0, orders]])
        print(f"  /status: {st[m]['notice']}")
        res = quality.check_window_change(st)
    elif code == "T7":
        rows = [[NAME[m], rep0[m]["cv"], rep[m]["cv"], f"{100 * (rep[m]['cv'] - rep0[m]['cv']) / max(rep0[m]['cv'], 1e-9):+.0f}%"]
                for m in ("hanabi_sns", "nagare_video", "mitsuba_generic")]
        table(["枠", f"W{w0} の CV (平常)", f"W{wk} の CV", "変化"], rows + [["自社の注文数 (全体)", orders0, orders, f"{100 * (orders - orders0) / orders0:+.0f}%"]])
        print("  広告は何も変えていない週。全体が同じだけ伸びているなら季節")
        res = quality.check_season(rep, orders, base)
    else:
        m = "hanabi_sns"
        table(["ハナビSNS", f"W{wk - 1}", f"W{wk}"],
              [["CV", rep0[m]["cv"], rep[m]["cv"]], ["変化", "-", f"{100 * (rep[m]['cv'] - rep0[m]['cv']) / rep0[m]['cv']:+.0f}%"],
               ["自社の注文数 (全体)", orders0, orders]])
        print(f"  /status: {st[m]['notice']}")
        print(f"  管理画面の数字だけで検査すると: {quality.gate(wk, rep, orders_count=orders)['verdict'][m]} (見つからない)")
        res = quality.check_outage(st, rep, orders)
    sub("検査の結果")
    for mm, info in res.items():
        lv = {"pass": "通す", "warn": "注意", "freeze": "凍結"}[info["level"]]
        say(f"  [{info['trap']}] {NAME.get(mm, '全体')} → {lv}: {info['why']}")
    print(FICTION)
    save(f"l08_{code}.json", {"week": wk, "result": res})


def gate():
    head("データ品質の門 ― 9 つの検査を 1 つにまとめ、12 週ぶん回す")
    J = {"pass": "・", "warn": "注意", "freeze": "凍結"}
    rows = []
    for wk in sim.CALENDAR:
        rep, st, orders, base = _ctx(wk)
        g = quality.gate(wk, rep, status_map=st, orders_count=orders, baseline_orders=base)
        traps = sorted({it["trap"] for it in g["issues"]})
        rows.append([f"W{wk}"] + [J[g["verdict"][m]] for m in sim.MEDIA] + [" ".join(traps)])
    table(["週", "指名語", "一般語", "SNS", "動画", "リターゲ", "提携", "見つけたずれ"], rows, right=[False] * 8)
    print("  凍結 = その週は提案も実行もしない。注意 = 数字を揃える・待つなどの手当てをして使う")
    print(FICTION)
    save("l08_gate.json", {"rows": rows})


def freeze():
    head("凍結する ― 門が閉じた媒体は、提案も実行もできない (W3)")
    rep, st, orders, base = _ctx(3)
    g = quality.gate(3, rep, status_map=st, orders_count=orders, baseline_orders=base)
    print(f"  凍結: {[NAME[m] for m in g['frozen']]}")
    p = allocate.propose(PREV, frozen=g["frozen"])
    print(f"  候補を作る側: ハナビSNS は {yen(p['alloc']['hanabi_sns'])} 円のまま・理由「{p['reasons']['hanabi_sns']}」")
    bad = dict(PREV, hanabi_sns=540_000, tsuyukusa_affiliate=310_000)
    chk = policy.check(bad, PREV, frozen=g["frozen"])
    for v in chk["violations"]:
        if v["media"] == "hanabi_sns":
            print(f"  それでも動かす提案が来たら → [{v['code']}] {v['detail']}")
    fixed = policy.clamp_to_hold(bad, PREV, chk["violations"])
    print(f"  検査後: ハナビSNS {yen(fixed['hanabi_sns'])} 円 (据え置きに戻る)")
    rec = agent.run_week(3, "mock", PREV)
    say(f"  人に知らせる記録: data_issues = {[(i['media'], i['trap']) for i in rec['data_issues']]}")
    print(FICTION)
    print(MOCK)
    save("l08_freeze.json", {"frozen": g["frozen"]})


def quiz():
    head("例題: この週の表はどこがずれているか (W8 の数字)")
    rep, st, orders, base = _ctx(8)
    rep0, _, orders0, _ = _ctx(7)
    table(["枠", "先週 CV", "今週 CV", "通貨", "確定", "状態ページ"],
          [[NAME[m], rep0[m]["cv"], rep[m]["cv"], rep[m]["currency"], "確定" if rep[m]["confirmed"] else "未確定",
            clip(st[m]["notice"], 44) or "-"] for m in sim.MEDIA], right=[False, True, True, False, False, False])
    print(f"  自社の注文数: 先週 {orders0}・今週 {orders}")
    g = quality.gate(8, rep, status_map=st, orders_count=orders, baseline_orders=base)
    sub("答え")
    for it in g["issues"]:
        say(f"  [{it['trap']}] {NAME.get(it['media'], '全体')}: {it['why']}")
    print(f"  凍結する媒体: {[NAME[m] for m in g['frozen']]}")
    print(FICTION)
    save("l08_quiz.json", {"issues": g["issues"], "frozen": g["frozen"]})


if __name__ == "__main__":
    if has("--gate"):
        gate()
    elif has("--freeze"):
        freeze()
    elif has("--quiz"):
        quiz()
    else:
        trap(arg("--trap", "T1"))

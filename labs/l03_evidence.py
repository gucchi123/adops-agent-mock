"""l03 (P6): 証拠の階層と門。MMM の結果は受け取るだけ。

  python labs/l03_evidence.py            # 事前分布を読む
  python labs/l03_evidence.py --combine  # 実験と事前分布が食い違ったら
  python labs/l03_evidence.py --gate     # 証拠の門 (6 枠)
  python labs/l03_evidence.py --d1       # D1 をもう一度 (ROAS だけの寄せが断られる)
  python labs/l03_evidence.py --asof     # 実験の結果は、出た週から使える (W3 と W7 の証拠の一覧)
  python labs/l03_evidence.py --expiry   # 証拠の期限 (古い実験・古い事前分布で増やさない)
"""
from _common import *  # noqa: F401,F403
from adops import evidence, policy, agent


def priors():
    head("MMM の結果を受け取る ― data/mmm_priors.json (架空の出力・読むだけ)")
    pr = evidence.load_priors()
    table(["枠", "ROI 平均", "下限", "上限", "飽和 k", "scale", "半減期(週)"],
          [[NAME[m], p["roi_mean"], p["roi_lo"], p["roi_hi"], p["k"], yen(p["scale"]), p["halflife_weeks"]]
           for m, p in pr.items()])
    print("  このキットは MMM を回さない・当てはめない。既刊の MMM の出力という体裁のファイルを読むだけ")
    v = sim.SLOTS["nagare_video"]
    print(f"  真の世界とは少しずらしてある (MMM も外れる)。例: ナガレ動画 真の k={v['k']}・事前分布 k={pr['nagare_video']['k']}")
    print(FICTION)
    save("l03_priors.json", pr)


def combine():
    head("実験と事前分布が食い違ったら ― 精度で重みづけて 1 つの見込みに")
    cases = [("例題", 1.4, 0.3, 2.0, 0.5)]
    ex = evidence.load_experiments()["mitsuba_generic"]
    pr = evidence.load_priors()["mitsuba_generic"]
    se_pr = (pr["roi_hi"] - pr["roi_lo"]) / (2 * 1.645)
    cases.append(("ミツバ検索(一般語)", ex["roi"], ex["se"], pr["roi_mean"], round(se_pr, 3)))
    rows = []
    for name, a, sa, b, sb in cases:
        m, s = evidence.combine(a, sa, b, sb)
        wa = (1 / sa ** 2) / (1 / sa ** 2 + 1 / sb ** 2)
        rows.append([name, f"{a} (±{sa})", f"{b} (±{sb})", f"{wa:.2f}", f"{m:.2f}", f"{s:.2f}",
                     f"{m - 1.96 * s:.2f}〜{m + 1.96 * s:.2f}"])
    table(["対象", "実験 (標準誤差)", "事前分布 (標準誤差)", "実験の重み", "合わせた ROI", "標準誤差", "区間"], rows)
    print("  重み = 1 ÷ 標準誤差の二乗。ばらつきの小さい証拠ほど重い")
    print("  モデルの中で較正する方法は扱わない (既刊のベイズ MMM の講座へ)")
    print(FICTION)
    save("l03_combine.json", {"rows": rows})


def gate():
    head(f"証拠の門 ― 増額には ROI の区間の下限 {evidence.EVIDENCE_LB_THRESHOLD} 以上が要る")
    rep = sim.reported_week(1, sim.CURRENT_ALLOCATION)
    rows = []
    for m in sim.MEDIA:
        g = evidence.gate_increase(m)
        rows.append([NAME[m], f"{rep[m]['roas']:.2f}", {"experiment": "実験", "prior": "事前分布"}[g["evidence"]],
                     f"{g['roi_lo']:.2f}", "増額できる" if g["allow"] else "増額は断る"])
    table(["枠", "管理画面ROAS", "最も強い証拠", "区間の下限", "門"], rows, right=[False, True, False, True, False])
    print("  ナガレ動画の実験は判定不能 (区間が 0 をまたぐ) なので使わず、事前分布で見る")
    print(FICTION)
    save("l03_gate.json", {"rows": rows})


def d1():
    head("D1 をもう一度 ― 証拠の門を入れると、ROAS だけの寄せは断られる (W1)")
    prev = dict(sim.CURRENT_ALLOCATION)
    prop = agent.propose(1, "mock_naive", prev)["alloc"]
    chk = policy.check(prop, prev)
    for v in chk["violations"]:
        if v["code"] == "evidence":
            say(f"  [証拠] {NAME[v['media']]}: {v['detail']}")
    n_band = sum(1 for v in chk["violations"] if v["code"] == "band")
    print(f"  ほかに、週の変動幅の違反が {n_band} 件")
    final = policy.clamp_to_hold(prop, prev, chk["violations"])
    table(["枠", "前週", "守りなしの提案", "検査後"], [[NAME[m], yen(prev[m]), yen(prop[m]), yen(final[m])] for m in sim.MEDIA])
    print("  断られた枠は据え置きに戻る")
    print(FICTION)
    print(MOCK)
    save("l03_d1.json", {"violations": chk["violations"], "final": final})


def asof():
    head("実験の結果は、出た週から ― W3 と W7 の会議で読める証拠")
    ex_all = evidence.load_experiments()
    for wk in (3, 7):
        ex = evidence.experiments_as_of(wk)
        tab = evidence.evidence_table(experiments=ex)
        sub(f"W{wk} ({sim.week_monday(wk)}) の会議までに出ている実験: {[NAME[m] for m in ex] or 'なし'}")
        table(["枠", "最も強い証拠", "区間の下限", "増額の門", "実験の判定"],
              [[NAME[m], {"experiment": "実験", "prior": "事前分布", "attribution": "なし"}[t["best_evidence"]],
                f"{t['roi_lo']:.2f}", "通る" if t["increase_allowed"] else "断る",
                {"conclusive": "判定あり", "inconclusive": "判定不能"}.get((t["experiment"] or {}).get("verdict"), "-")]
               for m, t in tab.items()], right=[False, False, True, False, False])
    v = ex_all["nagare_video"]
    print(f"  ナガレ動画の実験は W{v['available_from_week']} に結果が出る (終了 {v['ended']})。それより前の週の資料には入らない")
    print("  判定不能の実験は「効果が無い証拠」ではない。動画は事前分布 (下限 1.40) で見るまま")
    print(FICTION)
    save("l03_asof.json", {"w3": sorted(evidence.experiments_as_of(3)), "w7": sorted(evidence.experiments_as_of(7))})


def expiry():
    head("証拠の期限 ― 古い実験・古い事前分布を、増額の根拠にしない")
    ex = evidence.load_experiments()
    until = evidence.priors_valid_until()
    print(f"  実験 (ミツバ検索・一般語): 終了 {ex['mitsuba_generic']['ended']}・期限 {ex['mitsuba_generic']['valid_until']}")
    print(f"  事前分布 (MMM の出力): 期限 {until}")
    rows = []
    for label, day in (("W1 の会議", sim.week_monday(1)), ("W12 の会議", sim.week_monday(12)),
                       ("実験の期限の翌週", "2027-04-26"), ("事前分布の期限の後", "2027-05-10")):
        g = evidence.gate_increase("mitsuba_generic", as_of=day)
        rows.append([label, day, {"experiment": "実験", "prior": "事前分布", "attribution": "なし"}[g["evidence"]],
                     f"{g['roi_lo']:.2f}", "通る" if g["allow"] else "断る", "・".join(g["expired"]) or "-"])
    table(["いつ", "日付", "使う証拠", "区間の下限", "増額の門", "期限切れで使わなかった証拠"], rows,
          right=[False, False, False, True, False, False])
    prev = dict(sim.CURRENT_ALLOCATION)
    up = dict(prev, mitsuba_generic=550_000, amime_retarget=250_000)
    for day in (sim.week_monday(1), "2027-05-10"):
        chk = policy.check(up, prev, as_of=day)
        say(f"  {day} に一般語を +10% する提案 → {'通る' if chk['ok'] else '断る: ' + chk['violations'][0]['detail']}")
    print("  期限は「実験の終了から半年」「事前分布の作成から半年」と置いた設計値。季節・商品・競合が変われば、もっと短くする")
    print("  切れたら増やさない。減らす・据え置くはできる。増やしたいなら、実験をやり直すか MMM を回し直す")
    print(FICTION)
    save("l03_expiry.json", {"rows": rows})


if __name__ == "__main__":
    (combine if has("--combine") else gate if has("--gate") else d1 if has("--d1") else
     asof if has("--asof") else expiry if has("--expiry") else priors)()

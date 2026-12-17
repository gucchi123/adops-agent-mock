"""l04 (P7): ジオ実験の設計。組分け・検出力・最小検出効果・止める費用・計画書。

  python labs/l04_geo_design.py --split   # 地域の組分け
  python labs/l04_geo_design.py --power   # 検出力をシミュレーションで
  python labs/l04_geo_design.py --mde     # 最小検出効果
  python labs/l04_geo_design.py --cost    # 止める費用
  python labs/l04_geo_design.py --plan    # 実験の計画書の下書き (文は mock、数字はコード)
"""
from _common import *  # noqa: F401,F403
from adops import geo, geo_design as gd

PRE = 56


def split():
    head("地域の組分け ― 過去 8 週の注文が似た地域を組にして、組の中でくじを引く")
    pan = geo.panel(days=PRE)
    sp = gd.split(pan, PRE, n_regions=24)
    rows = [[f"組{i + 1}", a, f"{sum(pan[a]) / 8:.0f}", b, f"{sum(pan[b]) / 8:.0f}"]
            for i, (a, b) in enumerate(sp["pairs"][:8])]
    table(["組", "処置", "週の注文", "対照", "週の注文"], rows, right=[False, False, True, False, True])
    print(f"  (12 組のうち 8 組を表示)  処置 {len(sp['treated'])} 地域・対照 {len(sp['control'])} 地域")
    print(f"  過去 8 週の注文の合計の比 (処置 ÷ 対照): {sp['pre_ratio']}")
    big = sorted(geo.REGIONS, key=lambda r: -sum(pan[r]))[:12]
    t = geo.total(pan, big, 0, PRE)
    c = geo.total(pan, [r for r in geo.REGIONS if r not in big][:12], 0, PRE)
    print(f"  悪い例: 大きい地域 12 を処置、小さい地域 12 を対照にすると比は {t / c:.2f} (最初から違う集団)")
    print(FICTION)
    save("l04_split.json", sp)


def power():
    head("検出力 ― 本当に効果があるとき、何割の確率で見つけられるか (作ったデータで 120 回ずつ)")
    rows = gd.power_table()
    table(["地域の数", "期間(週)", "効果 5%", "効果 10%", "効果 20%"],
          [[r["regions"], r["weeks"], f"{r['lift_5']:.0%}", f"{r['lift_10']:.0%}", f"{r['lift_20']:.0%}"] for r in rows])
    print("  読み方: 8 地域・2 週で、本当に 20% 増えていても、見つかるのは上の表の割合だけ")
    print("  8 割を目安にすると、通る組み合わせは少ない。増分は測りにくい")
    print(FICTION)
    save("l04_power.json", rows)


def mde():
    head("最小検出効果 ― その設計で、8 割の確率で見つけられる最小の効果")
    rows = []
    out = []
    for n, wk in ((8, 2), (24, 4), (24, 6), (46, 4), (46, 6), (46, 8)):
        m = gd.mde(wk, n)
        out.append({"regions": n, "weeks": wk, **m})
        rows.append([n, wk, f"{m['mde_pct']}%" if m["mde_pct"] else "40% でも届かない",
                     f"{m['power']:.0%}" if m["power"] else "-"])
    table(["地域の数", "期間(週)", "最小検出効果", "そのときの検出力"], rows)
    print("  W7 の実験 (8 地域・2 週) で「+18%」と出ても、この設計はその大きさを見分けられない")
    print(FICTION)
    save("l04_mde.json", out)


def cost():
    head("止める費用 ― 対照の地域で広告を止める間に、失う見込みの注文")
    rows = []
    out = []
    for m, wk, n in (("nagare_video", 2, 8), ("nagare_video", 6, 24), ("nagare_video", 6, 46), ("mitsuba_generic", 6, 24)):
        share = n / 2 / geo.N_REGIONS
        c = gd.holdout_cost(m, wk, share)
        out.append(c)
        rows.append([NAME[m], wk, n, f"{share:.0%}", c["lost_orders_expected"], yen(c["lost_revenue_expected"]), yen(c["saved_spend"])])
    table(["枠", "期間(週)", "地域", "止める割合", "失う注文", "失う売上(円)", "浮く広告費(円)"], rows,
          right=[False, True, True, True, True, True, True])
    print("  見込みは事前分布から (真の世界の値ではない)。大きく長い実験ほど測れるが、失うものも増える")
    print(FICTION)
    save("l04_cost.json", out)


def plan():
    head("実験の計画書 ― 文は AI の下書き (mock)、数字はコードが入れる")
    for media, lift, wk, n in (("nagare_video", 18, 2, 8), ("nagare_video", 15, 6, 46)):
        p = gd.plan(media, lift, wk, n)
        sub(f"{NAME[media]}: 仮説 +{lift}%・{wk} 週・{n} 地域")
        print(f"  仮説      : 対照の地域で止めると、注文が {lift}% 減る (＝広告は {lift}% 増やしている)")
        print(f"  組分け    : 過去 8 週の注文が似た地域の組でくじ引き ({n // 2} 組)")
        print(f"  観察の期間: 配信 {wk} 週 ＋ 遅れを見込んで後ろ 4 週 (事前分布の半減期 3 週)")
        print(f"  検出力    : {p['power']:.0%}  (コードの計算)")
        print(f"  費用      : 失う注文 {p['cost']['lost_orders_expected']} 件・売上 {yen(p['cost']['lost_revenue_expected'])} 円 (見込み)")
        print(f"  判定の基準: {p['verdict_rule']}")
        print(f"  止める条件: {p['stop_rule']}")
        print(f"  → {'実施してよい (検出力 8 割以上)' if p['ok_to_run'] else '実施しない: 検出力が 8 割に届かない。期間か地域を増やす'}")
    print(FICTION)
    print(MOCK)
    save("l04_plan.json", {"done": True})


if __name__ == "__main__":
    (split if has("--split") else mde if has("--mde") else cost if has("--cost") else plan if has("--plan") else power)()

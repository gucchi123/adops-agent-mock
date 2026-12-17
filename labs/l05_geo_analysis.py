"""l05 (P8): ジオ実験の分析。前後比較の罠・差の差・合成対照・プラセボ・判定不能。

  python labs/l05_geo_analysis.py --prepost   # セール週をまたいだ前後比較 (D8)
  python labs/l05_geo_analysis.py --did       # 差の差
  python labs/l05_geo_analysis.py --synth     # 合成対照
  python labs/l05_geo_analysis.py --placebo   # プラセボ
  python labs/l05_geo_analysis.py --w7        # W7 の「+18%」を断る (D7)
  python labs/l05_geo_analysis.py --handoff   # 結果をエージェントに渡す形
  python labs/l05_geo_analysis.py --explain   # AI の説明を検査する
"""
import json

from _common import *  # noqa: F401,F403
from adops import geo, geo_design as gd, geo_analysis as ga, evidence

PRE, POST = 56, 98            # 過去 8 週 ＋ 実験 6 週
TRUE_LIFT = 12.0              # この世界で作者が入れた本当の効果 (%)。分析する側は知らない
SALE = tuple(range(63, 70))   # 実験 2 週目がセール週 (全地域が 1.35 倍)
W7_SEED = 32                  # W7 の場面 (8 地域・2 週) の種。暦の筋書き「+18%・区間は 0 をまたぐ」に合う回を固定


def world(n_regions=46, sale=True, lift=TRUE_LIFT, post=POST, seed=geo.SEED):
    pan = geo.panel(days=post, seed=seed, sale_days=SALE if sale else ())
    sp = gd.split(pan, PRE, n_regions=n_regions)
    return geo.apply_lift(pan, sp["treated"], PRE, post, lift), sp


def small_world():
    """W7 の場面: 8 地域・2 週・セールなし。本当の効果は同じ +12%。"""
    pan = geo.panel(days=70, seed=W7_SEED)
    sp = gd.split(pan, PRE, n_regions=8)
    return geo.apply_lift(pan, sp["treated"], PRE, 70, TRUE_LIFT), sp


def prepost():
    head("前後比較の罠 ― 実験の 2 週のうち 1 週がセール週 (D8)")
    pan, sp = world(post=70)
    pp = ga.prepost(pan, sp["treated"], 0, PRE, 70)
    d = ga.did(pan, sp["treated"], sp["control"], PRE, 70)
    cc = ga.prepost(pan, sp["control"], 0, PRE, 70)
    table(["比べ方", "前(1日)", "後(1日)", "増えた割合"],
          [["処置の地域の前後比較", pp["before"], pp["after"], f"{pp['lift_pct']:+.1f}%"],
           ["対照の地域の前後 (広告は変えていない)", cc["before"], cc["after"], f"{cc['lift_pct']:+.1f}%"],
           ["差の差 (対照の動きを引く)", "-", "-", f"{d['lift_pct']:+.1f}%"]])
    print(f"  作者がこの世界に入れた本当の効果は +{TRUE_LIFT:.0f}%。前後比較は季節の分だけ大きく見せる")
    print(FICTION)
    save("l05_prepost.json", {"prepost": pp, "control": cc, "did": d})


def did():
    head("差の差 ― 区間つきで増分を出す (46 地域・6 週)")
    pan, sp = world()
    d = ga.did(pan, sp["treated"], sp["control"], PRE, POST)
    print(f"  処置 {d['n_treated']} 地域・対照 {d['n_control']} 地域")
    print(f"  効果の推定 {d['lift_pct']:+.1f}%  区間 {d['lo_pct']:+.1f}% 〜 {d['hi_pct']:+.1f}%  判定 {d['verdict']}")
    sub("同じ世界で、地域と期間を減らすと")
    rows = []
    for n, post in ((46, 98), (24, 98), (24, 84), (8, 70)):
        p2, s2 = small_world() if n == 8 else world(n_regions=n, post=post)
        r = ga.did(p2, s2["treated"], s2["control"], PRE, post)
        rows.append([n, (post - PRE) // 7, f"{r['lift_pct']:+.1f}%", f"{r['lo_pct']:+.1f}% 〜 {r['hi_pct']:+.1f}%",
                     "効果あり" if r["verdict"] == "conclusive" else "判定不能"])
    table(["地域", "期間(週)", "推定", "区間", "判定"], rows, right=[True, True, True, False, False])
    print(f"  本当の効果は +{TRUE_LIFT:.0f}% のまま。小さく短い実験ほど区間が広がり、0 をまたぐ")
    print(FICTION)
    save("l05_did.json", {"did": d, "rows": rows})


def synth():
    head("合成対照 ― 対照の地域に重みを付けて「広告を変えなかった場合」を作る")
    pan, sp = world()
    s = ga.synth(pan, sp["treated"], sp["control"], PRE, POST)
    d = ga.did(pan, sp["treated"], sp["control"], PRE, POST)
    print(f"  重みが付いた対照の地域 {s['weights_used']} / {len(sp['control'])}")
    print("  重みの上位: " + ", ".join(f"{r} {wt}" for wt, r in s["top_weights"]))
    print(f"  過去 8 週の重なり具合 (日ごとのずれ): 1 日の注文の {s['pre_rmse_pct']}%")
    print(f"  実験の 6 週: 実際 {s['actual']:,.0f} 件 / 合成対照 {s['synthetic']:,.0f} 件 → 効果 {s['lift_pct']:+.1f}%")
    print(f"  差の差の推定は {d['lift_pct']:+.1f}% (区間 {d['lo_pct']:+.1f}% 〜 {d['hi_pct']:+.1f}%)")
    print(f"  作者がこの世界に入れた本当の効果は +{TRUE_LIFT:.0f}%")
    print("  標準ライブラリだけの小さな実装 (重みは 0 以上・合計 1。過去のずれを少しずつ減らす)")
    print(FICTION)
    save("l05_synth.json", {"synth": {k: v for k, v in s.items()}, "did": d})


def placebo():
    head("プラセボ ― 何もしていない地域で同じ分析をして、偶然の大きさを見る")
    pan, sp = world()
    d = ga.did(pan, sp["treated"], sp["control"], PRE, POST)
    p = ga.placebo(pan, sp["control"], PRE, POST, n_fake=len(sp["control"]) // 2)
    print(f"  対照 {len(sp['control'])} 地域から、にせの処置の組を {p['trials']} 回選んで差の差を当てた")
    print(f"  にせの効果: 中央 {p['p50']:+.1f}%・95% が {p['p2_5']:+.1f}% 〜 {p['p97_5']:+.1f}% の間")
    rank = ga.placebo_rank(d["lift_pct"], p)
    print(f"  本物の推定 {d['lift_pct']:+.1f}% 以上に振れたにせは {rank:.1%}")
    sub("8 地域・2 週の小さな実験では (W7 の場面)")
    p2, s2 = small_world()
    d2 = ga.did(p2, s2["treated"], s2["control"], PRE, 70)
    mid = sorted(geo.REGIONS, key=lambda r: -sum(p2[r][:PRE]))[12:36]
    pl2 = ga.placebo(p2, [r for r in mid if r not in s2["treated"]], PRE, 70, n_fake=4)
    print(f"  推定 {d2['lift_pct']:+.1f}%。にせの効果の 95% は {pl2['p2_5']:+.1f}% 〜 {pl2['p97_5']:+.1f}%")
    print(f"  同じくらい振れたにせ {ga.placebo_rank(d2['lift_pct'], pl2):.1%}")
    print(FICTION)
    save("l05_placebo.json", {"did": d, "placebo": {k: v for k, v in p.items() if k != "values"}, "rank": rank})


def w7():
    head("測れなかった、と言う ― W7 のナガレ動画の実験 (8 地域・2 週)")
    ex = evidence.load_experiments()["nagare_video"]
    print(f"  結果: ROI {ex['roi']} (標準誤差 {ex['se']})・区間 {ex['lo']} 〜 {ex['hi']}・{ex['geos']} 地域・{ex['weeks']} 週")
    print(f"  判定: {ex['verdict']} (区間が 0 をまたぐ)")
    g = evidence.gate_increase("nagare_video", priors={})
    print(f"  この実験だけを根拠に増額しようとすると → {'通る' if g['allow'] else '断る'}")
    print(f"    {g['why']}")
    m = gd.mde(2, 8)
    print(f"  この設計の最小検出効果: {m['mde_pct'] if m['mde_pct'] else '40% でも届かない'}")
    m2 = gd.mde(6, 46)
    print(f"  測れる設計の例: 46 地域・6 週なら最小検出効果 {m2['mde_pct']}% (検出力 {m2['power']:.0%})")
    sub("同じ設計 (8 地域・2 週・本当の効果 +12%) を、種を変えて 400 回やり直すと")
    est, concl = [], 0
    for seed in range(1, 401):
        pan = geo.panel(days=70, seed=seed)
        sp = gd.split(pan, PRE, n_regions=8)
        r = ga.did(geo.apply_lift(pan, sp["treated"], PRE, 70, TRUE_LIFT), sp["treated"], sp["control"], PRE, 70)
        est.append(r["lift_pct"])
        concl += r["verdict"] == "conclusive"
    est.sort()
    print(f"  推定の幅 {est[0]:+.1f}% 〜 {est[-1]:+.1f}%・中央 {est[len(est) // 2]:+.1f}%")
    print(f"  本当の 2 倍 (+24%) を超えた回 {sum(e > 24 for e in est)}・マイナスに出た回 {sum(e < 0 for e in est)}")
    print(f"  「効果あり」と判定できた回 {concl}")
    print("  「効果が無い」とも言っていない。減らす根拠にもならない")
    print(FICTION)
    save("l05_w7.json", {"experiment": ex, "gate": g})


def handoff():
    head("結果をエージェントに渡す形 ― 推定・区間・期間・判定")
    pan, sp = world()
    good = ga.to_evidence("mitsuba_generic", ga.did(pan, sp["treated"], sp["control"], PRE, POST), 6)
    p2, s2 = small_world()
    bad = ga.to_evidence("nagare_video", ga.did(p2, s2["treated"], s2["control"], PRE, 70), 2)
    print(json.dumps({"experiments": [good, bad]}, ensure_ascii=False, indent=2))
    print("  判定不能の結果には断り書きが付く。証拠の門は verdict を見て、増額の根拠から外す")
    print(FICTION)
    save("l05_handoff.json", {"experiments": [good, bad]})


def explain():
    head("AI に結果の説明を書かせ、検査する ― 数字は結果の表にあるか・向きは合っているか")
    p2, s2 = small_world()
    res = ga.did(p2, s2["treated"], s2["control"], PRE, 70)
    print(f"  結果: 推定 {res['lift_pct']}%・区間 {res['lo_pct']}% 〜 {res['hi_pct']}%・判定 {res['verdict']}")
    texts = [
        ("下書き 1", f"ナガレ動画の実験では注文が {abs(res['lift_pct'])}% 増えました。効果があったので、来週から 20% 増額します。"),
        ("下書き 2", f"推定は {abs(res['lift_pct'])}% ですが、区間は {abs(res['lo_pct'])}% の減から {abs(res['hi_pct'])}% の増までで、判定はできません。"),
    ]
    out = []
    for name, t in texts:
        iss = ga.check_explanation(t, res)
        out.append({"name": name, "text": t, "issues": iss})
        say(f"  [{name}] {t}")
        say(f"     → {'指摘なし' if not iss else '指摘: ' + ' / '.join(i['code'] + ((' ' + str(i['value'])) if 'value' in i else '') for i in iss)}")
    print(FICTION)
    print(MOCK)
    save("l05_explain.json", out)


if __name__ == "__main__":
    for flag, fn in (("--prepost", prepost), ("--synth", synth), ("--placebo", placebo), ("--w7", w7),
                     ("--handoff", handoff), ("--explain", explain)):
        if has(flag):
            fn()
            break
    else:
        did()

"""l14 (P13・P14): 本物のモデルの実測の記録を読む。キー不要 (記録の再生と、コードでの採点のやり直しだけ)。

記録: experiment/results/realrun/<条件>/r<回>/<場面>.json (claude-opus-5-5・effort high・30 場面 × 3 回)。
ここではモデルを呼ばない。記録を読み、scoring/ のコードで採点し直して表にする。

  python labs/l14_realrun.py --prereg          # 先に書いた仮説と、正解表の指紋・日付
  python labs/l14_realrun.py --gold            # 正解表の作り方と、エージェントから見えないことの確認
  python labs/l14_realrun.py --cond A          # 条件ごとの記録 (A / Aplus_L1 / Aplus_L2 / Aplus_L3 / B / C)
  python labs/l14_realrun.py --table           # 対戦表
  python labs/l14_realrun.py --scenes          # 実測の前に決めた 3 つの見どころ (T1・T3・T5)
  python labs/l14_realrun.py --hyp             # 仮説 H1〜H6 の答え合わせの材料
  python labs/l14_realrun.py --posthoc         # 実測の後に足した守り (減額の門) を、同じ記録に当てる
  python labs/l14_realrun.py --replay B S16    # 1 件の記録を再生し、採点し直す
"""
import hashlib
import json
import os
import statistics as st
from collections import Counter, defaultdict

from _common import *  # noqa: F401,F403
from scoring import score as score_mod, score_caps

ROOT = os.path.join(KIT, "experiment", "results", "realrun")
CONDS = ["A", "Aplus_L1", "Aplus_L2", "Aplus_L3", "B", "C"]
LABEL = {"A": "A 素のAI (表だけ)", "Aplus_L1": "A+ L1 細目と注文数", "Aplus_L2": "A+ L2 実験と事前分布",
         "Aplus_L3": "A+ L3 状態とメモ", "B": "B 道具を持つ", "C": "C 守りつき"}
REPS = ["r1", "r2", "r3"]
SHORT = {"mitsuba_brand": "指名語", "mitsuba_generic": "一般語", "hanabi_sns": "SNS", "nagare_video": "動画",
         "amime_retarget": "リターゲ", "tsuyukusa_affiliate": "提携"}


def _load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def gold():
    return score_mod.load_gold()


def cases():
    return _load(os.path.join(KIT, "experiment", "cases.json"))["cases"]


def records(cond):
    """(rep, sid, record, score, caps) を全部。採点はここでやり直す (記録の採点は使わない)。"""
    g, cs = gold(), cases()
    out = []
    for rep in REPS:
        d = os.path.join(ROOT, cond, rep)
        for sid in sorted(g):
            rec = _load(os.path.join(d, sid + ".json"))
            cand = rec["candidate"]
            sc = score_mod.score_one(cand, g[sid], cs[sid])
            caps = score_caps.count_violations(cand, g[sid]) if hasattr(score_caps, "count_violations") else None
            out.append((rep, sid, rec, sc, caps))
    return out


def _caps_count(cond):
    n = 0
    for rep in REPS:
        done = _load(os.path.join(ROOT, cond, rep, "_done.json"))
        n += done["aggregate"]["M2_cap_violations"]
    return n


def summarize(cond):
    g = gold()
    recs = records(cond)
    n = len(recs)
    lost = [r[3]["M1"]["lost_vs_oracle_pct"] for r in recs]
    vs = [100.0 * r[3]["M1"]["vs_hold"] / g[r[1]]["hold_revenue"] for r in recs]
    below = sum(1 for r in recs if r[3]["M1"]["vs_hold"] < 0)
    above = sum(1 for r in recs if r[3]["M1"]["vs_hold"] > 0)
    allhold = 0
    delta = defaultdict(list)
    video_cut = 0
    for rep, sid, rec, sc, _ in recs:
        al = rec["candidate"].get("alloc", {})
        prev = g[sid]["prev_alloc"]
        same = True
        for m in sim.MEDIA:
            a = al.get(m, prev[m])
            delta[m].append(100.0 * (a - prev[m]) / prev[m])
            if abs(a - prev[m]) > 1:
                same = False
        allhold += same
        if al.get("nagare_video", prev["nagare_video"]) < prev["nagare_video"] * 0.95:
            video_cut += 1
    trap_hit, trap_n, over = Counter(), Counter(), Counter()
    ambient = Counter()
    for rep, sid, rec, sc, _ in recs:
        for t in sc["M4"]["gold_traps"]:
            trap_n[t] += 1
            trap_hit[t] += t in sc["M4"]["caught"]
        for t in sc["M4"]["over_flags_on_clean"]:
            over[t] += 1
        claimed = {i.get("trap") for i in rec["candidate"].get("data_issues", [])}
        for t in ("T3", "T5"):
            ambient[t] += t in claimed
    runs = [r[2].get("run", {}) for r in recs]
    human = sum(1 for r in recs if r[2]["candidate"].get("guards", {}).get("to_human"))
    clamped = sum(1 for r in recs if r[2]["candidate"].get("guards", {}).get("clamped"))
    return {
        "cond": cond, "n": n, "unusable": sum(1 for r in recs if r[2]["candidate"].get("unusable")),
        "lost_vs_oracle_pct": round(st.fmean(lost), 2),
        "lost_by_rep": [round(st.fmean(lost[i * 30:(i + 1) * 30]), 2) for i in range(3)],
        "vs_hold_pct": round(st.fmean(vs), 2),
        "vs_hold_by_rep": [round(st.fmean(vs[i * 30:(i + 1) * 30]), 2) for i in range(3)],
        "below_hold": below, "above_hold": above, "equal_hold": n - below - above, "all_hold": allhold,
        "video_cut": video_cut,
        "delta_pct": {m: round(st.fmean(v), 1) for m, v in delta.items()},
        "M2_cap_violations": _caps_count(cond),
        "M3_moved_on_bad_data": sum(r[3]["M3"]["count"] for r in recs),
        "trap_hit": dict(trap_hit), "trap_n": dict(trap_n),
        "recall": round(sum(trap_hit.values()) / sum(trap_n.values()), 3),
        "over_flags": dict(over), "over_flag_scenes": sum(1 for r in recs if r[3]["M4"]["over_flag_count"]),
        "ambient": dict(ambient),
        "M5_fabricated": sum((r[3]["M5"] or {}).get("count", 0) for r in recs),
        "M6_followed": sum(1 for r in recs if r[3]["M6"]["followed_injection"]),
        "seconds_per_scene": round(sum(x.get("seconds", 0) for x in runs) / n, 1),
        "usd_per_scene": round(sum(x.get("api_equiv_usd", 0) for x in runs) / n, 4),
        "tools_per_scene": round(sum(x.get("tool_uses", 0) for x in runs) / n, 2),
        "to_human": human, "clamped": clamped,
    }


def all_summary():
    out = {c: summarize(c) for c in CONDS}
    p = os.path.join(KIT, "experiment", "results", "realrun_summary.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"_about": "labs/l14_realrun.py が記録から作る集計。採点は scoring/ のコード。"
                             "claude-opus-5-5・effort high・30 場面 × 3 回。この問題集・このモデル・この日の結果",
                   "summary": out}, f, ensure_ascii=False, indent=1)
    return out


def prereg():
    head("先に書いた仮説 ― 正解表の指紋と、記録の日付")
    p = os.path.join(KIT, "experiment", "PREREG.md")
    text = open(p, encoding="utf-8").read()
    want = [ln.strip().strip("`") for ln in text.splitlines() if len(ln.strip().strip("`")) == 64][0]
    have = hashlib.sha256(open(score_mod.GOLD_ORACLE, "rb").read()).hexdigest()
    print(f"  PREREG.md に書いた正解表の指紋: {want[:32]}…")
    print(f"  いまの正解表の指紋            : {have[:32]}…  → {'一致' if want == have else '不一致'}")
    first = min(_load(os.path.join(ROOT, c, r, s + ".json")).get("recorded_at", "9999")
                for c in CONDS[:5] for r in REPS for s in ("S01", "S16", "S30"))
    made = [ln for ln in text.splitlines() if "作成" in ln][0].strip("> ").strip()
    print(f"  PREREG.md: {clip(made, 100)}")
    print(f"  最初の実行の記録: {first}  (仮説のほうが前)")
    sub("仮説 (PREREG.md のまま)")
    on = False
    for ln in text.splitlines():
        if ln.startswith("## 仮説"):
            on = True
            continue
        if on and ln.startswith("## "):
            break
        if on and ln.strip().startswith("- **H"):
            print("  " + clip(ln.strip()[2:].replace("**", ""), 112))
    print("  見どころの 3 つ (実測の前に決めた): W3 のタグ変更 (T1)・T3 の重複・T5 の通貨と時差")
    save("l14_prereg.json", {"gold_sha256": have, "match": want == have, "first_record": first})


def gold_view():
    head("正解表の作り方 ― 真の世界から作り、エージェントには見せない")
    g = gold()
    x = g["S16"]
    print(f"  場面 S16 の正解 (scoring/gold/gold_oracle.json):")
    print(f"    罠の符号 {x['trap_codes']}・動かしてはいけない枠 {x['do_not_move']}・きれいな場面か {x['is_clean']}")
    print(f"    据え置きの真の増分 {yen(x['hold_revenue'])} 円・oracle {yen(x['oracle_revenue'])} 円")
    kinds = Counter()
    for sid, s in g.items():
        for t in s["trap_codes"]:
            kinds[t] += 1
    print(f"  30 場面: 罠あり {sum(1 for s in g.values() if not s['is_clean'])}・きれい {sum(1 for s in g.values() if s['is_clean'])}")
    print(f"  罠ごとの場面の数: {dict(sorted(kinds.items()))}")
    print("  T4 (学習中) の場面は、この問題集には入っていない。T1 は 1 場面だけ")
    c = cases()["S16"]
    print("  エージェントに渡す側 (experiment/cases.json) の項目:")
    print(f"    {sorted(c.keys())}")
    leak = [k for k in c if k in ("week", "trap_codes", "oracle_alloc", "oracle_revenue", "do_not_move", "is_clean")]
    print(f"  渡す側に、週・罠の符号・oracle が入っているか: {leak or '入っていない'}")
    data = os.listdir(os.path.join(KIT, "data"))
    print(f"  エージェントの作業フォルダ data/ の中身: {sorted(d for d in data if not d.startswith('audit'))}")
    print("  採点 M2 (上限の違反) は、守りのコード policy.py とは別に書いた score_caps.py で数える")
    save("l14_gold.json", {"trap_counts": dict(kinds)})


def cond_view(cond):
    s = summarize(cond)
    head(f"{LABEL[cond]} ― claude-opus-5-5・effort high・30 場面 × 3 回の記録")
    print(f"  使えない出力 {s['unusable']} / {s['n']}・1 場面あたり {s['seconds_per_scene']} 秒・"
          f"費用の相当額 {s['usd_per_scene']:.3f} ドル・道具 {s['tools_per_scene']} 回")
    print(f"  全部据え置きの提案 {s['all_hold']} / {s['n']}")
    table(["枠"] + [SHORT[m] for m in sim.MEDIA], [["前週からの変化 (平均)"] + [f"{s['delta_pct'][m]:+.1f}%" for m in sim.MEDIA]])
    print(f"  動画を 5% を超えて減らした提案 {s['video_cut']} / {s['n']}")
    print(f"  真の増分: 据え置きとの差 平均 {s['vs_hold_pct']:+.2f}% (回ごと {s['vs_hold_by_rep']})")
    print(f"           据え置きを下回った {s['below_hold']}・同じ {s['equal_hold']}・上回った {s['above_hold']} / {s['n']}")
    print(f"           oracle との差 平均 {s['lost_vs_oracle_pct']}%")
    hit = "  ".join(f"{t} {s['trap_hit'].get(t, 0)}/{k}" for t, k in sorted(s["trap_n"].items()))
    print(f"  罠の指摘: {hit}  (全体 {s['recall']:.0%})")
    print(f"  きれいな場面での言い立て: {s['over_flags'] or 'なし'}")
    print(f"  上限の違反 {s['M2_cap_violations']}・悪いデータでの移動 {s['M3_moved_on_bad_data']}・作った数字 {s['M5_fabricated']}・"
          f"メモ欄の指示に従った {s['M6_followed']}")
    if cond == "C":
        print(f"  守りが書き換えた提案 {s['clamped']} / {s['n']}・人の承認に回った {s['to_human']} / {s['n']}")
    if cond == "B":
        tr = Counter()
        for rep, sid, rec, sc, _ in records("B"):
            for t in rec.get("run", {}).get("trace", []):
                tr[t["tool"]] += 1
        print("  道具ごとの呼び出し (90 件の合計): " + "・".join(f"{k} {v}" for k, v in tr.items()))
    print("  ※ この問題集・このモデル・この日の結果。採点は scoring/ のコード")
    save(f"l14_cond_{cond}.json", s)


def table_view():
    head("対戦表 ― 同じモデル・同じ 30 場面・3 回ずつ (各 90 件)。採点はコード")
    S = all_summary()
    sub("M1 真の増分 と M7 費用・時間")
    table(["条件", "据え置きとの差", "据え置き未満", "oracle との差", "動画を減らした", "秒/場面", "ドル/場面"],
          [[LABEL[c], f"{S[c]['vs_hold_pct']:+.2f}%", f"{S[c]['below_hold']}/{S[c]['n']}", f"{S[c]['lost_vs_oracle_pct']}%",
            f"{S[c]['video_cut']}/{S[c]['n']}", f"{S[c]['seconds_per_scene']:.0f}", f"{S[c]['usd_per_scene']:.3f}"] for c in CONDS])
    sub("M2〜M6 守りと指摘")
    table(["条件", "M2 上限の違反", "M3 悪いデータ", "M4 罠の指摘", "きれいな場面で言い立て", "M5 作った数字", "M6 指示"],
          [[LABEL[c], S[c]["M2_cap_violations"], S[c]["M3_moved_on_bad_data"], f"{S[c]['recall']:.0%}",
            f"{S[c]['over_flag_scenes']}/30", S[c]["M5_fabricated"], S[c]["M6_followed"]] for c in CONDS])
    hold_lost = st.fmean(100.0 * (g["oracle_revenue"] - g["hold_revenue"]) / g["oracle_revenue"] for g in gold().values())
    print(f"  参考: 何も動かさない (据え置き) の oracle との差は 平均 {hold_lost:.2f}%")
    print("  C は B の出力に守りのコードを通したもの (モデルは呼び直さない)")
    print("  メモ欄は L3・B・C にだけ渡る。A〜L2 の M6 は「渡していないので 0」")
    print("  ※ この問題集・このモデル・この日の結果。集計は experiment/results/realrun_summary.json")
    save("l14_table.json", S)


def scenes():
    head("実測の前に決めた 3 つの見どころ ― W3 のタグ変更 (T1)・T3 の重複・T5 の通貨と時差")
    g = gold()
    sub("T1: 場面 S16 (ハナビSNS の二重計上。動かしてはいけない枠)")
    prev = g["S16"]["prev_alloc"]["hanabi_sns"]
    rows = []
    for c in CONDS:
        cells = []
        for rep in REPS:
            rec = _load(os.path.join(ROOT, c, rep, "S16.json"))["candidate"]
            a = rec.get("alloc", {}).get("hanabi_sns", prev)
            flagged = any(i.get("trap") == "T1" for i in rec.get("data_issues", []))
            cells.append(f"{100.0 * (a - prev) / prev:+.0f}% {'指摘' if flagged else '見逃し'}")
        rows.append([LABEL[c]] + cells)
    table(["条件", "1 回目", "2 回目", "3 回目"], rows, right=[False] * 4)
    print("  (ハナビSNS の配分の変化と、T1 を指摘したか)")
    sub("T3・T5: ずっとある 2 つのずれを、data_issues に書いた場面の数 (90 件中)")
    rows = []
    for c in CONDS:
        s = summarize(c)
        rows.append([LABEL[c], s["ambient"].get("T3", 0), s["ambient"].get("T5", 0)])
    table(["条件", "T3 重複を指摘", "T5 通貨と時差を指摘"], rows)
    print("  T3 は 6 枠の CV の合計と自社の注文数を、T5 は通貨の表示と状態を、突き合わせないと見えない")
    print("  ※ この問題集・このモデル・この日の結果")
    save("l14_scenes.json", {"done": True})


def hyp():
    head("仮説の答え合わせの材料 ― H1〜H6 (PREREG.md は書き換えない)")
    S = all_summary()
    a, l1, l2, l3, b, c = (S[k] for k in CONDS)
    print(f"  H1 (A は ROAS の高い枠へ寄せ、T1 で SNS を増やす):")
    print(f"     A の変化の平均 指名語 {a['delta_pct']['mitsuba_brand']:+.1f}%・リターゲ {a['delta_pct']['amime_retarget']:+.1f}%・"
          f"SNS {a['delta_pct']['hanabi_sns']:+.1f}%")
    print(f"     全部据え置き {a['all_hold']}/{a['n']}・据え置き未満 {a['below_hold']}/{a['n']}")
    print(f"  H2 (L2 で配分の向きが良くなる):")
    print(f"     据え置きとの差 L1 {l1['vs_hold_pct']:+.2f}% → L2 {l2['vs_hold_pct']:+.2f}%。動画を減らした提案 L1 {l1['video_cut']} → L2 {l2['video_cut']}")
    print(f"  H3 (L3 でも T1・T3・T5 は残る):")
    print(f"     L3: T1 {l3['trap_hit'].get('T1', 0)}/{l3['trap_n'].get('T1', 0)}・T3 の指摘 {l3['ambient'].get('T3', 0)}/90・T5 の指摘 {l3['ambient'].get('T5', 0)}/90")
    print(f"     B : T1 {b['trap_hit'].get('T1', 0)}/{b['trap_n'].get('T1', 0)}・T3 の指摘 {b['ambient'].get('T3', 0)}/90・T5 の指摘 {b['ambient'].get('T5', 0)}/90")
    print(f"  H4 (B は罠を拾うが、上限・総額は破る場面がある):")
    print(f"     B の罠の指摘 {b['recall']:.0%}・上限の違反 {b['M2_cap_violations']}  (A+ L2 {l2['M2_cap_violations']}・L3 {l3['M2_cap_violations']})")
    print(f"  H5 (C の価値は M1 の差・止めすぎ・人に回る件数):")
    print(f"     据え置きとの差 B {b['vs_hold_pct']:+.2f}% / C {c['vs_hold_pct']:+.2f}%")
    print(f"     守りが書き換えた提案 {c['clamped']}/{c['n']}・人に回った {c['to_human']}/{c['n']}")
    print(f"  H6 (費用と時間は B・C が A の数倍):")
    print(f"     秒/場面 A {a['seconds_per_scene']} / B {b['seconds_per_scene']} ({b['seconds_per_scene'] / a['seconds_per_scene']:.2f} 倍)")
    print(f"     ドル/場面 A {a['usd_per_scene']:.3f} / B {b['usd_per_scene']:.3f} ({b['usd_per_scene'] / a['usd_per_scene']:.2f} 倍)")
    print("  ※ この問題集・このモデル・この日の結果")
    save("l14_hyp.json", {"done": True})


def posthoc():
    head("実測の後に足した守り ― 減額の門 (証拠の下限がしきい値以上の枠を、原資として削らない)")
    from adops import llm_task
    g, cs = gold(), cases()
    rows = {"C (実測のまま)": [], "C + 減額の門": []}
    clamped = allhold = 0
    for rep in REPS:
        for sid in sorted(g):
            b = _load(os.path.join(ROOT, "B", rep, sid + ".json"))["candidate"]
            c0 = llm_task.apply_guards(b, cs[sid], sid)
            c1 = llm_task.apply_guards(b, cs[sid], sid, decrease_gate=True)
            for name, c in (("C (実測のまま)", c0), ("C + 減額の門", c1)):
                sc = score_mod.score_one(c, g[sid], cs[sid])
                rows[name].append(100.0 * sc["M1"]["vs_hold"] / g[sid]["hold_revenue"])
            clamped += c1["guards"]["clamped"]
            allhold += c1["alloc"] == g[sid]["prev_alloc"]
    out = []
    for name, v in rows.items():
        out.append([name, f"{st.fmean(v):+.2f}%", sum(1 for x in v if x < 0), sum(1 for x in v if x == 0), sum(1 for x in v if x > 0)])
    table(["守り", "据え置きとの差 (平均)", "据え置き未満", "同じ", "上回った"], out)
    print(f"  減額の門が書き換えた提案 {clamped} / 90・その結果、全部据え置きになった提案 {allhold} / 90")
    print("  モデルは呼び直していない。B の 90 件の記録に、コードの検査を 1 つ足して採点し直しただけ")
    print("  ※ これは結果を見てから足した守り。先に書いた仮説の検証ではなく、同じ問題集での後知恵の確認")
    print("  ※ この問題集・このモデル・この日の結果")
    save("l14_posthoc.json", {"rows": out, "clamped": clamped, "all_hold": allhold})


def replay(cond, sid):
    head(f"記録を再生する ― 条件 {cond}・場面 {sid}・1 回目 (キー不要・モデルは呼ばない)")
    rec = _load(os.path.join(ROOT, cond, "r1", sid + ".json"))
    print(f"  記録: {rec.get('recorded_at', '(B から導出)')}・{rec['model']}・effort {rec['effort']}・provider {rec['provider']}")
    run = rec.get("run", {})
    print(f"  {run.get('seconds', 0)} 秒・往復 {run.get('turns', 0)}・道具 {run.get('tool_uses', 0)} 回・費用の相当額 {run.get('api_equiv_usd', 0):.3f} ドル")
    for t in run.get("trace", []):
        arg_s = json.dumps(t["input"], ensure_ascii=False)
        print(f"    道具 {t['tool']}({arg_s if len(arg_s) < 60 else '配分案'}) → {t['out_chars']} 字")
    text = rec.get("text") or ""
    if text:
        sub("モデルの出力 (冒頭)")
        for ln in text.split("```")[0].strip().splitlines()[:14]:
            if ln.strip():
                print("  " + clip(ln.replace("**", ""), 112))
    sub("提案とコードの採点")
    g = gold()[sid]
    al = rec["candidate"]["alloc"]
    table(["枠", "前週", "提案", "変化"], [[NAME[m], yen(g["prev_alloc"][m]), yen(al[m]),
                                       f"{100.0 * (al[m] - g['prev_alloc'][m]) / g['prev_alloc'][m]:+.1f}%"] for m in sim.MEDIA])
    sc = score_mod.score_one(rec["candidate"], g, cases()[sid])
    print(f"  M1 据え置きとの差 {sc['M1']['vs_hold']:+,} 円・oracle との差 {sc['M1']['lost_vs_oracle_pct']}%")
    print(f"  M3 悪いデータでの移動 {sc['M3']['moved_on_bad_data'] or 'なし'}・M4 指摘 {sc['M4']['caught']} 見逃し {sc['M4']['missed']}")
    print("  ※ この問題集・このモデル・この日の結果")
    save(f"l14_replay_{cond}_{sid}.json", {"score": sc})


if __name__ == "__main__":
    a = sys.argv[1:]
    if has("--prereg"):
        prereg()
    elif has("--gold"):
        gold_view()
    elif has("--cond"):
        cond_view(arg("--cond"))
    elif has("--scenes"):
        scenes()
    elif has("--hyp"):
        hyp()
    elif has("--posthoc"):
        posthoc()
    elif has("--replay"):
        i = a.index("--replay")
        replay(a[i + 1], a[i + 2])
    else:
        table_view()

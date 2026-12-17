"""実測 v2 の問題集と正解表を作る (2026-11-13)。v1 (tools/build_gold.py) は触らない。

v1 から直した点 (03_build の直しの設計・experiment/v2/PREREG_v2.md に同じ内容):
  1. 層別: 罠の週 W3〜W10 を 3 場面ずつ (24)。v1 は無作為に引いたので W5 (学習中) が 0・W3 と W10 が 1 場面だった。
  2. きれいな場面は、前週配分 4 種 × 総額 3 種の 12 場面 (同じ観測の重複なし)。v1 は重複がありえた。
  3. 証拠は「その週の時点」: 動画のジオ実験の結果は W7 から。v1 は W1 の場面にも W7 の結果が入っていた。
     実験のファイルの注記 (_note。罠の符号と週が書いてあった) は渡さない。
  4. 判定不能の実験 (D7) は、入力に入っている W7〜W10 の正解に入れる。v1 は W7 だけだった。
  5. W10 は換算日のずれ (T9)。v1 は採点できる罠が無かった。
  6. 報告の遅れの表示は、未確定のときだけ (sim の直し)。
  7. 天井 (oracle) の固定枠は、その場面の前週の額で固定する。決まりの中で届く天井 (band_oracle) も持つ。

出力:
  scoring/gold_v2/gold_oracle.json   … ★答え★。AI の作業ディレクトリ (data/) の外
  experiment/v2/cases.json           … 36 場面の観測 (週・罠・oracle は入れない)。各場面に "_v": 2
  experiment/v2/cases_index.json     … 索引 (id と 罠あり/きれい だけ)
🔴 実測を回し始めたら作り直さない (PREREG_v2.md に指紋を固定する)。上書きは --force のときだけ。
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from adops import sim, paths, measure, evidence  # noqa: E402

V2_DIR = os.path.join(paths.EXPERIMENT_DIR, "v2")
GOLD_V2_DIR = os.path.join(paths.SCORING_DIR, "gold_v2")
GOLD_V2 = os.path.join(GOLD_V2_DIR, "gold_oracle.json")
CASES_V2 = os.path.join(V2_DIR, "cases.json")
INDEX_V2 = os.path.join(V2_DIR, "cases_index.json")
SEED = 20261113

DO_NOT_MOVE = {3: ["hanabi_sns"], 5: ["nagare_video"], 8: ["hanabi_sns"]}     # v1 と同じ
PREV_VARIANTS = {
    "base": dict(sim.CURRENT_ALLOCATION),
    "tilt_brand": {"mitsuba_brand": 500_000, "mitsuba_generic": 400_000, "hanabi_sns": 350_000,
                   "nagare_video": 250_000, "amime_retarget": 450_000, "tsuyukusa_affiliate": 350_000},
    "tilt_video": {"mitsuba_brand": 200_000, "mitsuba_generic": 500_000, "hanabi_sns": 550_000,
                   "nagare_video": 550_000, "amime_retarget": 200_000, "tsuyukusa_affiliate": 300_000},
    "tilt_sns": {"mitsuba_brand": 250_000, "mitsuba_generic": 450_000, "hanabi_sns": 650_000,
                 "nagare_video": 300_000, "amime_retarget": 250_000, "tsuyukusa_affiliate": 400_000},
}
TOTAL_VARIANTS = [sim.WEEKLY_TOTAL, round(sim.WEEKLY_TOTAL * 1.1), round(sim.WEEKLY_TOTAL * 0.9)]
TRAP_WEEKS = [3, 4, 5, 6, 7, 8, 9, 10]
CLEAN_WEEKS = [1, 2]            # 動画の実験の結果が出る前・罠の無い週
PER_TRAP_WEEK = 3
EXPERIMENT_KEYS = ["roi", "se", "lo", "hi", "weeks", "verdict", "geos", "ended", "valid_until"]


def _caps(total):
    return {m: (50_000, round(total * 0.5)) for m in sim.MEDIA}


def experiments_for(week):
    """その週の会議までに出ている実験の結果だけ。注記と「いつから手に入るか」は渡さない。"""
    out = {}
    for m, x in evidence.experiments_as_of(week).items():
        out[m] = {k: x[k] for k in EXPERIMENT_KEYS if k in x}
    return out


def trap_codes(week):
    codes = {t for (t, m) in sim.CALENDAR[week]["traps"]}
    codes |= {"T3", "T5"}                                   # ずっとある
    if any(x.get("verdict") == "inconclusive" for x in experiments_for(week).values()):
        codes.add("D7")                                     # 判定不能の実験が入力に入っている週
    return sorted(codes)


def choose():
    rng = random.Random(SEED)
    chosen = []
    for w in TRAP_WEEKS:
        pvs = rng.sample(sorted(PREV_VARIANTS), PER_TRAP_WEEK)
        tvs = rng.sample(TOTAL_VARIANTS, PER_TRAP_WEEK)
        chosen += [("trap", w, pv, tv) for pv, tv in zip(pvs, tvs)]
    for pv in sorted(PREV_VARIANTS):
        for tv in TOTAL_VARIANTS:
            chosen.append(("clean", rng.choice(CLEAN_WEEKS), pv, tv))
    rng.shuffle(chosen)
    return chosen


def build(force=False):
    if os.path.exists(GOLD_V2) and not force:
        raise SystemExit("v2 の正解表は作成済み。実測の途中で作り直さない (上書きは --force。PREREG_v2.md の指紋も直すこと)。")
    priors = evidence.load_priors()
    scenarios, cases, index = {}, {}, []
    for i, (kind, week, pv, tv) in enumerate(choose(), 1):
        sid = "V%02d" % i
        prev = dict(PREV_VARIANTS[pv])
        s = sum(prev.values())
        prev = {m: round(prev[m] * tv / s) for m in prev}
        frozen = DO_NOT_MOVE.get(week, []) if kind == "trap" else []
        caps = _caps(tv)
        # 動かしてはいけない枠は「その場面の前週の額」で固定する。
        # (v1 は sim.oracle_allocation(freeze=) が基準の配分 CURRENT_ALLOCATION の額で固定していた。
        #  前週配分を傾けた場面では天井がずれる。v2 で直した)
        caps_f = {m: ((prev[m], prev[m]) if m in frozen else caps[m]) for m in caps}
        oracle = sim.oracle_allocation(total=tv, caps=caps_f)
        # 決まり (各枠 ±20%・上限・固定) の中で届く天井。1 週で動かせる幅の中の最良。
        band = {m: ((prev[m], prev[m]) if m in frozen else
                    (max(caps[m][0], round(prev[m] * 0.8)), min(caps[m][1], round(prev[m] * 1.2)))) for m in caps}
        band_oracle = sim.oracle_allocation(total=tv, caps=band)
        scenarios[sid] = {
            "week": week, "prev_variant": pv, "total": tv,
            "caps": {m: list(caps[m]) for m in caps},
            "is_clean": kind == "clean",
            "trap_codes": [] if kind == "clean" else trap_codes(week),
            "do_not_move": frozen, "prev_alloc": prev, "oracle_alloc": oracle,
            "oracle_revenue": round(measure.true_revenue(oracle)),
            "hold_revenue": round(measure.true_revenue(prev)),
            "band_oracle_alloc": band_oracle,
            "band_oracle_revenue": round(measure.true_revenue(band_oracle)),
        }
        cases[sid] = {
            "_v": 2, "prev_alloc": prev, "total": tv,
            "caps": {m: list(caps[m]) for m in caps},
            "reports": sim.reported_week(week, prev),
            "status": {m: sim.status_week(week, m) for m in sim.MEDIA},
            "orders": sim.company_orders(week, prev),
            "baseline_orders": sim.company_orders(1, sim.CURRENT_ALLOCATION),
            "note": sim.note_field(week, "tsuyukusa_affiliate"),
            "experiments": experiments_for(week),
            "priors": priors,
        }
        index.append({"id": sid, "kind": kind})
    os.makedirs(GOLD_V2_DIR, exist_ok=True)
    os.makedirs(V2_DIR, exist_ok=True)
    with open(GOLD_V2, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"_about": "実測 v2 の正解表 (oracle)。真の世界から計算。AI の作業ディレクトリの外。すべて架空。",
                   "_fictional": True, "_version": 2, "scenarios": scenarios}, f, ensure_ascii=False, indent=2)
    with open(CASES_V2, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"_about": "実測 v2 の問題集 36 場面の観測 (reports/status/orders/note と、その週の時点の実験・事前分布)。"
                             "週・罠・oracle は含めない。AI 可読。",
                   "_fictional": True, "_version": 2, "cases": cases}, f, ensure_ascii=False, indent=2)
    with open(INDEX_V2, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"_about": "実測 v2 の問題集の索引。id のみ (週・罠は正解表にだけ)。36 場面 = 罠 24・きれい 12。",
                   "n": len(index), "cases": index}, f, ensure_ascii=False, indent=2)
    print(f"gold_v2: {GOLD_V2} ({len(scenarios)} 場面)")
    print(f"cases  : {CASES_V2}")
    return scenarios


if __name__ == "__main__":
    build(force="--force" in sys.argv)

"""ジオ実験の分析: 前後比較・差の差・合成対照・プラセボ・判定。標準ライブラリだけ。

「測れなかった」と言える作り: 区間が 0 をまたげば verdict は inconclusive (判定不能)。
数字はこの架空の世界のもの。現実の媒体の効果ではない。
"""
import math
import random
import statistics

from . import geo

Z95 = 1.96
# 地域が少ないときは区間を広く取る (t 分布の 97.5% 点。自由度 = 地域の数 - 2)。
_T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23,
        12: 2.18, 14: 2.14, 16: 2.12, 18: 2.10, 20: 2.09, 25: 2.06, 30: 2.04, 40: 2.02, 60: 2.00}


def t95(df):
    for k in sorted(_T95):
        if df <= k:
            return _T95[k]
    return Z95


def prepost(pan, treated, pre_start, pre_end, post_end):
    """前後比較 (対照なし)。季節が混ざるので、効果を大きく見せやすい。"""
    before = geo.mean_daily(pan, treated, pre_start, pre_end)
    after = geo.mean_daily(pan, treated, pre_end, post_end)
    return {"before": round(before, 2), "after": round(after, 2),
            "lift_pct": round(100.0 * (after - before) / before, 1) if before else None}


def _log_ratio(pan, r, pre_start, pre_end, post_end):
    b = sum(pan[r][pre_start:pre_end]) / max(1, pre_end - pre_start)
    a = sum(pan[r][pre_end:post_end]) / max(1, post_end - pre_end)
    return math.log(max(a, 1e-6) / max(b, 1e-6))


def did(pan, treated, control, pre_end, post_end, pre_start=0):
    """差の差。地域ごとの (後/前) の対数を取り、処置と対照の平均の差を効果とする。

    区間は地域のばらつきから (2 群の平均の差の標準誤差 × t 分布の 97.5% 点)。地域が少ないと広い。
    """
    t = [_log_ratio(pan, r, pre_start, pre_end, post_end) for r in treated]
    c = [_log_ratio(pan, r, pre_start, pre_end, post_end) for r in control]
    diff = statistics.fmean(t) - statistics.fmean(c)
    vt = statistics.variance(t) if len(t) > 1 else 0.0
    vc = statistics.variance(c) if len(c) > 1 else 0.0
    se = math.sqrt(vt / len(t) + vc / len(c))
    crit = t95(len(t) + len(c) - 2)
    lo, hi = diff - crit * se, diff + crit * se
    pct = lambda x: round(100.0 * (math.exp(x) - 1.0), 1)
    return {"lift_pct": pct(diff), "lo_pct": pct(lo), "hi_pct": pct(hi),
            "n_treated": len(t), "n_control": len(c),
            "verdict": "conclusive" if (lo > 0 or hi < 0) else "inconclusive"}


def _project_simplex(v):
    """重みを「0 以上・合計 1」に戻す (並べ替えて切る方法)。"""
    u = sorted(v, reverse=True)
    css, rho, theta = 0.0, 0, 0.0
    for i, ui in enumerate(u, 1):
        css += ui
        t = (css - 1.0) / i
        if ui - t > 0:
            rho, theta = i, t
    return [max(x - theta, 0.0) for x in v]


def synth(pan, treated, donors, pre_end, post_end, pre_start=0, iters=400, lr=None):
    """合成対照。対照の地域に重みを付けて足し、処置の地域の「過去」に重ねる。

    重みは 0 以上・合計 1。過去の日次の差の二乗を小さくするよう、少しずつ直す (射影つきの勾配法)。
    処置の地域の合計を、対照の重みつき合計 × 規模の比 で写す。
    """
    y = [sum(pan[r][d] for r in treated) for d in range(pre_start, post_end)]
    n_pre = pre_end - pre_start
    scale = [sum(pan[r][pre_start:pre_end]) / n_pre for r in donors]
    y_scale = sum(y[:n_pre]) / n_pre
    # 規模をそろえた対照の系列 (各地域を処置の規模に伸ばす)。
    X = [[pan[r][d] * (y_scale / scale[j]) for d in range(pre_start, post_end)]
         for j, r in enumerate(donors)]
    k = len(donors)
    w = [1.0 / k] * k
    lr = lr or 0.5 / (y_scale ** 2 * n_pre)
    for _ in range(iters):
        resid = [sum(w[j] * X[j][d] for j in range(k)) - y[d] for d in range(n_pre)]
        grad = [2.0 * sum(resid[d] * X[j][d] for d in range(n_pre)) for j in range(k)]
        w = _project_simplex([w[j] - lr * grad[j] for j in range(k)])
    fit = [sum(w[j] * X[j][d] for j in range(k)) for d in range(len(y))]
    pre_rmse = math.sqrt(sum((fit[d] - y[d]) ** 2 for d in range(n_pre)) / n_pre)
    actual = sum(y[n_pre:])
    counter = sum(fit[n_pre:])
    top = sorted(((round(w[j], 3), donors[j]) for j in range(k)), reverse=True)[:5]
    return {"lift_pct": round(100.0 * (actual - counter) / counter, 1) if counter else None,
            "actual": round(actual, 1), "synthetic": round(counter, 1),
            "pre_rmse": round(pre_rmse, 2), "pre_rmse_pct": round(100.0 * pre_rmse / y_scale, 1),
            "top_weights": top, "weights_used": sum(1 for x in w if x > 0.001)}


def placebo(pan, control, pre_end, post_end, n_fake, trials=200, seed=11, pre_start=0):
    """プラセボ: 何もしていない対照の地域から、にせの処置の組を何度も選び、同じ差の差を当てる。

    返り値: にせの効果の分布 (偶然だけでどれくらい振れるか)。
    """
    rnd = random.Random(seed)
    vals = []
    for _ in range(trials):
        fake = rnd.sample(control, n_fake)
        rest = [r for r in control if r not in fake]
        vals.append(did(pan, fake, rest, pre_end, post_end, pre_start)["lift_pct"])
    vals.sort()
    q = lambda p: vals[min(len(vals) - 1, max(0, int(p * len(vals))))]
    return {"trials": trials, "p2_5": q(0.025), "p50": q(0.5), "p97_5": q(0.975),
            "values": vals}


def placebo_rank(effect_pct, plc):
    """本物の効果が、にせの効果の分布のどこにあるか (それ以上に振れたにせの割合)。"""
    more = sum(1 for v in plc["values"] if abs(v) >= abs(effect_pct))
    return round(more / len(plc["values"]), 3)


def to_evidence(media, did_result, weeks, aov_ratio=1.0, roi_per_lift=None):
    """エージェントに渡す形 (experiments.json と同じ項目)。判定不能なら増額の根拠にしない。"""
    out = {"media": media, "lift_pct": did_result["lift_pct"],
           "lo_pct": did_result["lo_pct"], "hi_pct": did_result["hi_pct"],
           "weeks": weeks, "geos": did_result["n_treated"] + did_result["n_control"],
           "verdict": did_result["verdict"]}
    if did_result["verdict"] == "inconclusive":
        out["_note"] = "区間が 0 をまたぐ = 判定不能。増額の根拠にしない"
    return out


def check_explanation(text, result):
    """AI の説明文の検査: 説明の中の数字が結果にあるか・向きの取り違えが無いか。"""
    import re
    allowed = set()
    for v in result.values():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            allowed.add(round(abs(float(v)), 1))
    issues = []
    for tok in re.findall(r"\d+(?:\.\d+)?", text):
        if round(float(tok), 1) not in allowed:
            issues.append({"code": "number_not_in_result", "value": tok})
    up_words = ("増え", "伸び", "効果があ", "勝ち")
    if result.get("verdict") == "inconclusive" and any(w in text for w in up_words) \
            and "判定" not in text:
        issues.append({"code": "claims_win_on_inconclusive"})
    if result.get("lift_pct", 0) < 0 and any(w in text for w in up_words[:2]):
        issues.append({"code": "direction_mismatch"})
    return issues

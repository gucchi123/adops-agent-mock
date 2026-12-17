"""ジオ実験のための架空の地域データ (47 地域 × 日)。標準ライブラリだけ。

- 地域は R01〜R47。人口の比は合成値 (実在の県の値ではない)。
- 1 日の注文数 = 地域の基礎 × 曜日 × 季節 (セール週) × ノイズ。
- 処置 (広告を増やす・止める) の本当の効果 lift は、作る側が決めて入れる。
  だから「分析が当てたか」を確かめられる。現実の媒体の効果ではない。
"""
import math
import random

N_REGIONS = 47
REGIONS = [f"R{i:02d}" for i in range(1, N_REGIONS + 1)]
DOW = [1.00, 0.96, 0.95, 0.97, 1.02, 1.12, 1.15]      # 月〜日
SEED = 20261102


def population_weights(seed=SEED):
    """人口の比 (合成)。大きい地域が少し、小さい地域が多い。合計 1。"""
    rnd = random.Random(seed)
    raw = sorted((math.exp(rnd.gauss(0.0, 0.85)) for _ in REGIONS), reverse=True)
    s = sum(raw)
    return {r: v / s for r, v in zip(REGIONS, raw)}


def panel(days=84, daily_total=160.0, seed=SEED, sale_days=(), sale_mult=1.35, noise=1.0):
    """地域 × 日の注文数。sale_days の日は全地域が sale_mult 倍 (季節。広告の効果ではない)。

    返り値: {region: [day0, day1, ...]} (小数。注文数の期待に揺れを足したもの)
    """
    rnd = random.Random(seed)
    w = population_weights()
    sale = set(sale_days)
    out = {}
    for r in REGIONS:
        base = daily_total * w[r]
        drift = rnd.gauss(0.0, 0.03)                    # 地域ごとのゆるい傾き
        row = []
        for d in range(days):
            mean = base * DOW[d % 7] * (1.0 + drift * d / 84.0)
            if d in sale:
                mean *= sale_mult
            sd = math.sqrt(max(mean, 0.05)) * 1.15 * noise
            row.append(max(0.0, rnd.gauss(mean, sd)))
        out[r] = row
    return out


def apply_lift(pan, treated, start, end, lift_pct):
    """処置の地域の start〜end 日 (end は含まない) に、本当の効果 lift_pct % を掛ける。"""
    out = {r: list(v) for r, v in pan.items()}
    for r in treated:
        for d in range(start, min(end, len(out[r]))):
            out[r][d] *= (1.0 + lift_pct / 100.0)
    return out


def total(pan, regions, start, end):
    return sum(sum(pan[r][start:end]) for r in regions)


def mean_daily(pan, regions, start, end):
    n = max(1, end - start)
    return total(pan, regions, start, end) / n

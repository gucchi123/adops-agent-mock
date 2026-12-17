"""起動前の自己検査。外部へ何も送らず、キットの不変条件を確かめる。

  python -m adops selfcheck   /   python tools/selfcheck.py

確かめること:
  1. bind は 127.0.0.1 のみ・ポートは 8830/8831 のみ。
  2. 正解表 (gold) は AI の作業ディレクトリ (data/) の外。
  3. MMM を当てはめるコードが無い (事前分布は入力のみ)。
  4. エージェントは媒体へ書き込めない。
  5. 事前分布・問題集・注文 DB が読める。品質の門が W3 のタグ二重計上を凍結する。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def main():
    from adops import net_guard, paths, evidence, executor, sim, quality, orders
    ok = True

    def check(label, cond):
        nonlocal ok
        ok = ok and bool(cond)
        print(("OK  " if cond else "NG  ") + label)

    # 1. bind・ポート。
    try:
        net_guard.assert_loopback("0.0.0.0"); loopback_ok = False
    except net_guard.NonLoopbackBindError:
        loopback_ok = True
    try:
        net_guard.assert_allowed_port(8080); port_ok = False
    except net_guard.DisallowedPortError:
        port_ok = True
    check("非 loopback を拒否", loopback_ok)
    check("許可外ポートを拒否 (8830/8831 のみ)", port_ok and net_guard.ALLOWED_PORTS == {8830, 8831})

    # 2. gold は data/ の外。
    gold = os.path.abspath(paths.GOLD_DIR)
    data = os.path.abspath(paths.DATA_DIR)
    check("正解表 (gold) が作業ディレクトリ data/ の外", not gold.startswith(data + os.sep))

    # 3. MMM 当てはめが無い。
    forbidden = ["sklearn", "statsmodels", "LinearRegression", ".fit(", "curve_fit"]
    hits = []
    for d in ("adops",):
        for r, _dirs, files in os.walk(os.path.join(paths.KIT_ROOT, d)):
            if "__pycache__" in r:
                continue
            for fn in files:
                if fn.endswith(".py"):
                    src = open(os.path.join(r, fn), encoding="utf-8").read()
                    hits += [(fn, t) for t in forbidden if t in src]
    check("MMM 当てはめ・最適化器のコードが無い", not hits)

    # 4. エージェントは書けない。
    check("エージェントは媒体へ書き込めない", executor.agent_cannot_write())

    # 5. 入力が読める・品質の門が W3 を凍結。
    try:
        evidence.load_priors(); priors_ok = True
    except Exception:
        priors_ok = False
    check("MMM 事前分布 (入力) が読める", priors_ok)
    alloc = dict(sim.CURRENT_ALLOCATION)
    g = quality.gate(3, sim.reported_week(3, alloc),
                     status_map={m: sim.status_week(3, m) for m in sim.MEDIA},
                     orders_count=orders.weekly_orders(3, alloc))
    check("品質の門が W3 のタグ二重計上 (T1) を凍結", "hanabi_sns" in g["frozen"])

    print("\n==== selfcheck: " + ("PASS" if ok else "FAIL") + " ====")
    print("注意: シミュレーターの数字は架空で、現実の媒体の効果ではない。mock は性能の証拠ではない。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

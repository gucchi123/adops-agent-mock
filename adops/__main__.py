"""adops の CLI。

  python -m adops console       # 運用コンソール 8830 を起動
  python -m adops platform      # 模擬広告媒体 API 8831 を起動
  python -m adops build         # data/ (orders.sqlite 等) を作る
  python -m adops selfcheck     # 起動前の自己検査 (bind・ポート・no-MMM 等)
  python -m adops week N [prov]  # N 週の提案の通しを表示 (prov=mock/mock_naive)
  python -m adops scorecard N [prov]
  python -m adops journey       # Step 0〜6 の模擬の数字
"""
import json
import sys


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    cmd = argv[0] if argv else "selfcheck"

    if cmd == "console":
        from . import console
        console.main()
        return 0
    if cmd == "platform":
        from . import platforms
        platforms.main()
        return 0
    if cmd == "build":
        from . import orders
        p = orders.build_db()
        print(f"built: {p}")
        return 0
    if cmd == "selfcheck":
        sys.path.insert(0, __import__("os").path.dirname(
            __import__("os").path.dirname(__import__("os").path.abspath(__file__))))
        from tools import selfcheck
        return selfcheck.main()
    if cmd == "week":
        from . import agent
        week = int(argv[1]) if len(argv) > 1 else 3
        prov = argv[2] if len(argv) > 2 else "mock"
        print(json.dumps(agent.run_week(week, provider=prov), ensure_ascii=False, indent=2))
        return 0
    if cmd == "scorecard":
        from . import agent, measure
        week = int(argv[1]) if len(argv) > 1 else 3
        prov = argv[2] if len(argv) > 2 else "mock"
        rec = agent.run_week(week, provider=prov)
        print(json.dumps(measure.scorecard(rec["final"], week), ensure_ascii=False, indent=2))
        return 0
    if cmd == "journey":
        from . import journey
        print(json.dumps(journey.table(), ensure_ascii=False, indent=2))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())

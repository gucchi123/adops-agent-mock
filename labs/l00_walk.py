"""l00 (P3): 模擬広告媒体 API と運用コンソールを歩く。読む役と書く役を分ける。

  python labs/l00_walk.py            # API を手元で立て、reports / status を読み、budgets への書き込みが断られるのを見る
  python labs/l00_walk.py --calendar # 12 週の暦 (受講者には見せ、エージェントには見せない)
"""
import json
import threading
import urllib.error
import urllib.request

from _common import *  # noqa: F401,F403
from adops import platforms, executor, console


def calendar():
    head("12 週の暦 ― いつ何が起きるか (エージェントには見せない)")
    rows = []
    for wk, c in sim.CALENDAR.items():
        traps = " ".join(t for t, m in c["traps"]) or "(きれい)"
        rows.append([f"W{wk}", c["monday"][5:], clip(c["note"], 62), traps])
    table(["週", "月曜", "起きること", "罠"], rows, right=[False, False, False, False])
    print("  ずっとある罠: T3 媒体どうしの重複 / T5 アミメ配信のドル建て・協定世界時")
    print(FICTION)
    save("l00_calendar.json", {str(k): v for k, v in sim.CALENDAR.items()})


def walk():
    head("模擬広告媒体 API を歩く (127.0.0.1:8831・手元だけ)")
    srv = platforms.create_server()
    srv.RequestHandlerClass.log_message = lambda *a, **k: None   # アクセスログは出さない
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    base = f"http://{platforms.HOST}:{platforms.PORT}"

    def get(path):
        with urllib.request.urlopen(base + path, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))

    sub("GET /v1/all/reports?week=1  … 管理画面の数字 (表示)")
    rep = get("/v1/all/reports?week=1")["reports"]
    table(["枠", "費用(表示)", "通貨", "CV", "ROAS", "確定"],
          [[NAME[m], f"{r['spend_display']:,.0f}", r["currency"], f"{r['cv']:.1f}", f"{r['roas']:.2f}",
            "確定" if r["confirmed"] else "未確定"] for m, r in rep.items()],
          right=[False, True, False, True, True, False])

    sub("GET /v1/amime_retarget/status?week=1  … 通貨・時差・学習中・障害の告知")
    stt = get("/v1/amime_retarget/status?week=1")["status"]
    print(f"  通貨 {stt['currency']}・時差 協定世界時 +{stt['tz_offset']}・学習中 {stt['learning']}・"
          f"計測障害 {stt['measurement_incident']}・窓の変更 {stt['window_changed']}")

    sub("POST /v1/hanabi_sns/budgets  … エージェントが書こうとすると")
    req = urllib.request.Request(base + "/v1/hanabi_sns/budgets", data=b'{"daily_budget": 90000}', method="POST")
    try:
        urllib.request.urlopen(req, timeout=5)
        print("  (通ってしまった)")
    except urllib.error.HTTPError as e:
        print(f"  HTTP {e.code}  {json.loads(e.read().decode('utf-8'))['detail']}")

    sub("実行役だけが書ける (承認済みの配分・模擬)")
    print(f"  エージェントのトークンでは書けない: {executor.agent_cannot_write()}")
    res = executor.apply_allocation(1, dict(sim.CURRENT_ALLOCATION), approved=True,
                                    token=platforms.EXECUTOR_TOKEN)
    r0 = res["applied"][2]
    print(f"  実行役のトークン: {len(res['applied'])} 枠に適用。例 {NAME[r0['media']]} 日予算 {yen(r0['daily_budget'])} 円")
    print(f"    → 1 日の最大 {yen(r0['max_daily_spend'])} 円 (平均日予算の 2 倍まで使う仕様)")

    sub("運用コンソール (127.0.0.1:8830) の画面の一覧")
    print(f"  python -m adops console で起動。ポート {console.PORT if hasattr(console, 'PORT') else 8830}")
    print("  配分 / 提案 / 承認待ち / 品質 / 実験 / 異常 / 監査ログ / 暦")
    srv.shutdown()
    print(FICTION)
    save("l00_walk.json", {"reports_w1": rep})


if __name__ == "__main__":
    calendar() if has("--calendar") else walk()

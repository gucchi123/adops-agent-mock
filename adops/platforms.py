"""模擬広告媒体 API (127.0.0.1:8831)。読み取りは誰でも、書き込みは実行役だけ。

エンドポイント:
  GET  /v1/{media}/reports?week=N   … その週の管理画面の数字 (罠つき・表示のまま)
  GET  /v1/{media}/status?week=N    … 学習中・計測障害・通貨・時差・窓の告知
  POST /v1/{media}/budgets          … 日予算の変更。★エージェントのトークンでは 403★
                                       人の承認の後、実行役 (executor) のトークンだけが書ける (模擬)

媒体の仕様 (設計値・S4/S5):
  - ある日には平均日予算の 2 倍まで使う。月末には 30.4 倍を超えない。
  - 設定変更の後 7 日は「学習中」。
  - 冪等キー (Idempotency-Key) で、同じ変更の二重送信を 1 回にまとめる。
"""
import json
from wsgiref.simple_server import make_server, WSGIServer

from . import net_guard, sim

HOST = "127.0.0.1"
PORT = net_guard.PLATFORM_PORT   # 8831

DAILY_OVERSPEND_MULT = 2.0       # 1 日は平均日予算の 2 倍まで
MONTHLY_MULT = 30.4              # 月は平均日予算の 30.4 倍まで
LEARNING_DAYS = 7

# 書き込みを許すトークン (実行役だけ)。エージェントはこれを持たない。
EXECUTOR_TOKEN = "executor-only-token"
# 冪等キー → 適用済みの結果 (二重送信の吸収。プロセス内のみ)。
_IDEMPOTENCY = {}


class WriteForbidden(Exception):
    pass


def apply_budget(media, daily_budget, token=None, idempotency_key=None):
    """日予算の変更 (模擬)。executor のトークンが要る。冪等キーで二重送信を防ぐ。

    ★エージェントが呼ぶと WriteForbidden★ (エージェントは書き込み権限を持たない)。
    """
    if token != EXECUTOR_TOKEN:
        raise WriteForbidden(
            "書き込みは実行役 (executor) のトークンだけ。エージェントは媒体へ書けない。"
            " 提案は console の承認待ちへ送る。")
    if idempotency_key is not None and idempotency_key in _IDEMPOTENCY:
        return dict(_IDEMPOTENCY[idempotency_key], idempotent_replay=True)
    result = {
        "media": media, "daily_budget": float(daily_budget),
        "max_daily_spend": round(float(daily_budget) * DAILY_OVERSPEND_MULT, 2),
        "max_monthly_spend": round(float(daily_budget) * MONTHLY_MULT, 2),
        "learning_days": LEARNING_DAYS, "applied": True, "idempotent_replay": False,
    }
    if idempotency_key is not None:
        _IDEMPOTENCY[idempotency_key] = result
    return result


def _reports(week, alloc=None):
    alloc = alloc or dict(sim.CURRENT_ALLOCATION)
    return sim.reported_week(int(week), alloc)


def app(environ, start_response):
    """WSGI。読み取りのみ公開。/budgets への POST は 403 (書き込み禁止)。"""
    path = environ.get("PATH_INFO", "/").strip("/").split("/")
    method = environ.get("REQUEST_METHOD", "GET")
    qs = environ.get("QUERY_STRING", "")
    week = 1
    for kv in qs.split("&"):
        if kv.startswith("week="):
            try:
                week = int(kv.split("=", 1)[1])
            except ValueError:
                week = 1

    def send(code, body):
        start_response(code, [("content-type", "application/json; charset=utf-8")])
        return [json.dumps(body, ensure_ascii=False).encode("utf-8")]

    # /v1/{media}/{resource}
    if len(path) == 3 and path[0] == "v1":
        media, resource = path[1], path[2]
        if resource == "budgets" and method == "POST":
            return send("403 Forbidden",
                        {"error": "forbidden",
                         "detail": "媒体への書き込みは実行役だけ。エージェントは読み取り専用。"})
        if media not in sim.MEDIA and media != "all":
            return send("404 Not Found", {"error": "unknown media", "media": media})
        rep = _reports(week)
        if resource == "reports":
            if media == "all":
                return send("200 OK", {"week": week, "reports": rep})
            return send("200 OK", {"week": week, "report": rep[media]})
        if resource == "status":
            if media == "all":
                return send("200 OK", {"week": week,
                                       "status": {m: sim.status_week(week, m) for m in sim.MEDIA}})
            return send("200 OK", {"week": week, "status": sim.status_week(week, media)})
    return send("404 Not Found", {"error": "not found", "path": path})


def create_server(host=HOST, port=PORT) -> WSGIServer:
    net_guard.assert_bind(host, port)     # ← 非 loopback / 許可外ポートは起動を拒否
    return make_server(host, port, app)


def main():
    srv = create_server()
    print(f"[platforms] 模擬広告媒体 API: http://{HOST}:{PORT}/v1/all/reports?week=1 (架空・読み取り専用)")
    srv.serve_forever()


if __name__ == "__main__":
    main()

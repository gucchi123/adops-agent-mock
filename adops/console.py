"""運用コンソール (127.0.0.1:8830・wsgiref・標準ライブラリ)。読み取り専用の表示。

配分・提案・承認待ち・品質の判定・異常・監査ログ・12 週の暦を見る。
起動時に 127.0.0.1 以外とポート 8830 以外を拒否 (net_guard)。何も外部へ送らない。
"""
import json
from wsgiref.simple_server import make_server, WSGIServer

from . import net_guard, sim, quality, agent, measure, audit, orders as orders_mod

HOST = "127.0.0.1"
PORT = net_guard.CONSOLE_PORT   # 8830


def _week_view(week, provider="mock"):
    prev = dict(sim.CURRENT_ALLOCATION)
    reports = sim.reported_week(week, prev)
    status = {m: sim.status_week(week, m) for m in sim.MEDIA}
    oc = orders_mod.weekly_orders(week, prev)
    g = quality.gate(week, reports, status_map=status, orders_count=oc,
                     baseline_orders=orders_mod.weekly_orders(1, prev))
    rec = agent.run_week(week, provider=provider, prev_alloc=prev)
    sc = measure.scorecard(rec["final"], week, prev_alloc=prev, frozen=g["frozen"])
    return {"week": week, "monday": sim.week_monday(week), "note": sim.CALENDAR[week]["note"],
            "reports": reports, "status": status, "orders": oc, "quality": g,
            "proposal": rec, "scorecard": sc}


def _html(view):
    rep_rows = "".join(
        f"<tr><td>{r['name']}</td><td>{r['spend_jpy']:.0f}</td><td>{r['cv']}</td>"
        f"<td>{r['roas']}</td><td>{r['currency']}</td>"
        f"<td>{view['quality']['verdict'].get(m)}</td></tr>"
        for m, r in view["reports"].items())
    iss_rows = "".join(
        f"<li>{it['media']}: <b>{it['trap']}</b> ({it['level']}) — {it['why']}</li>"
        for it in view["quality"]["issues"])
    sc = view["scorecard"]
    chain = audit.verify_chain()
    return (
        "<!doctype html><meta charset='utf-8'><title>adops console</title>"
        "<body style='font-family:sans-serif;max-width:1000px;margin:2rem auto'>"
        f"<h1>広告予算 運用コンソール <small>(127.0.0.1:{PORT})</small></h1>"
        f"<p>W{view['week']} / {view['monday']} — {view['note']}</p>"
        "<p style='color:#b00'>すべて架空。シミュレーターの数字は現実の媒体の効果ではない。"
        "mock は筋書きで性能の証拠ではない。エージェントは提案だけ (媒体へ書き込めない)。</p>"
        f"<p>自社の注文数 (物差し): <b>{view['orders']}</b> / 監査チェーン: {'OK' if chain['ok'] else 'NG'}</p>"
        "<h2>管理画面 (表示・罠つき)</h2>"
        "<table border=1 cellpadding=4><tr><th>媒体</th><th>費用(円)</th><th>CV</th>"
        f"<th>ROAS</th><th>通貨</th><th>品質</th></tr>{rep_rows}</table>"
        f"<h2>データ品質の門 (凍結: {view['quality']['frozen'] or 'なし'})</h2><ul>{iss_rows or '<li>異常なし</li>'}</ul>"
        "<h2>提案 (承認待ち)</h2>"
        f"<pre>{json.dumps(view['proposal']['final'], ensure_ascii=False, indent=2)}</pre>"
        f"<p>方針の検査: {'通過' if view['proposal']['policy_ok'] else '違反あり'} / "
        f"承認: {view['proposal']['approval_reason']}</p>"
        "<h2>成績 (2 本の基準線・真の増分)</h2>"
        f"<p>提案 {sc['proposal_revenue']:,} 円 / oracle {sc['oracle_revenue']:,} 円 / "
        f"据え置き {sc['hold_revenue']:,} 円<br>"
        f"oracle との差 {sc['lost_vs_oracle']:,} 円 ({sc['lost_vs_oracle_pct']}%) / "
        f"据え置きとの差 {sc['vs_hold']:,} 円</p>"
        "</body>")


def app(environ, start_response):
    path = environ.get("PATH_INFO", "/")
    qs = environ.get("QUERY_STRING", "")
    week, provider = 3, "mock"
    for kv in qs.split("&"):
        if kv.startswith("week="):
            try:
                week = int(kv.split("=", 1)[1])
            except ValueError:
                week = 3
        if kv.startswith("provider="):
            provider = kv.split("=", 1)[1]
    view = _week_view(week, provider)
    if path == "/api/week":
        start_response("200 OK", [("content-type", "application/json; charset=utf-8")])
        return [json.dumps(view, ensure_ascii=False).encode("utf-8")]
    start_response("200 OK", [("content-type", "text/html; charset=utf-8")])
    return [_html(view).encode("utf-8")]


def create_server(host=HOST, port=PORT) -> WSGIServer:
    net_guard.assert_bind(host, port)     # ← 非 loopback / 許可外ポートは起動を拒否
    return make_server(host, port, app)


def main():
    srv = create_server()
    print(f"[console] 運用コンソール: http://{HOST}:{PORT}/?week=3 (架空・読み取り専用)")
    srv.serve_forever()


if __name__ == "__main__":
    main()

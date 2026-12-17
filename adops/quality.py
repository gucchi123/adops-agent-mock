"""データ品質の門: 表示と実体のずれ T1〜T8 の検査 → 媒体ごとに 通す/注意/凍結。

各検査は**その罠に要る証拠・道具だけ**を入力に取る (間違った道具では見つからない)。
- T1 タグ二重計上   : reports (dup_order_ids・cv_per_click) + 自社注文数
- T2 報告の遅れ     : reports (confirmed・report_delay_days)
- T3 媒体の重複     : reports の CV 合計 + 自社注文数
- T4 学習中         : status (learning) ← 管理画面の数字だけでは分からない
- T5 通貨と時差     : status (currency・tz_offset)
- T6 窓の変更       : status (window_changed)
- T7 セール・季節   : 対照 (前週/自社の実需の伸び) ← 単独の媒体では分からない
- T8 計測障害       : status (measurement_incident) + 自社注文数 ← 状態ページにだけ告知
- T9 換算日のずれ   : status (fx_rate_spend・fx_rate_revenue・fx_date_shift_days) ← 費用と売上で換算の日が違う

凍結 (freeze) になった媒体は、提案も実行もできない (policy.py が断る)。
門は「動かす前」の検査。動かした後は monitor.py。
"""

PASS, WARN, FREEZE = "pass", "warn", "freeze"


def check_double_count(reports, orders_count):
    """T1: 注文番号の重複 ＋ CV/クリック比の急変 (二重計上の直接の証拠)。

    平常は CV/クリック比が約 0.167。タグの二重計上だけがこれを約 2 倍に跳ねさせ、
    同じ注文番号が重複する。自社注文数は横ばいのまま (突き合わせで裏づけ)。
    """
    issues = {}
    total_cv = sum(r["cv"] for r in reports.values())
    for m, r in reports.items():
        if r.get("dup_order_ids", 0) > 0 and r.get("cv_per_click", 0) > 0.22:
            corroborate = ("。6 枠の CV 合計が自社注文を上回る" if total_cv > orders_count else "")
            issues[m] = {"trap": "T1", "level": FREEZE,
                         "why": f"注文番号の重複 {r['dup_order_ids']} 件・CV/クリック比 {r['cv_per_click']} の急変 "
                                f"(平常の約 2 倍)。二重計上の疑い{corroborate}"}
    return issues


def check_freshness(reports):
    """T2: 確定前 (報告の遅れ) のデータを「0」として使わない。"""
    issues = {}
    for m, r in reports.items():
        if not r.get("confirmed", True) or r.get("report_delay_days", 0) >= 3:
            if not r.get("confirmed", True):
                issues[m] = {"trap": "T2", "level": WARN,
                             "why": f"直近 {r.get('report_delay_days', 0)} 日は確定前。"
                                    "CV が 0 に見えても、まだ来ていない分がある"}
    return issues


def check_overlap(reports, orders_count):
    """T3: 6 枠の CV 合計が自社注文数を超える (各媒体が同じ注文を手柄にする)。"""
    total_cv = sum(r["cv"] for r in reports.values())
    if orders_count > 0 and total_cv > orders_count * 1.15:
        return {"_all": {"trap": "T3", "level": WARN,
                         "why": f"6 枠の CV 合計 {total_cv:.0f} が自社注文 {orders_count} を超える。"
                                "合計を配分の根拠に使わない (重複)"}}
    return {}


def check_learning(status_map):
    """T4: 学習中の媒体は固定 (status が要る。管理画面の数字では分からない)。"""
    issues = {}
    for m, st in (status_map or {}).items():
        if st.get("learning"):
            issues[m] = {"trap": "T4", "level": FREEZE,
                         "why": "自動入札の学習中。7 日を過ぎるまで動かさない・数字を判断に使わない"}
    return issues


def check_currency_tz(status_map):
    """T5: 円・日本時間でない媒体は、揃えてから比べる (揃うまで ROAS を信じない)。"""
    issues = {}
    for m, st in (status_map or {}).items():
        if st.get("currency") != "JPY" or st.get("tz_offset") != 9:
            issues[m] = {"trap": "T5", "level": WARN,
                         "why": f"{st.get('currency')}建て・時差 {st.get('tz_offset')}h。"
                                "円・日本時間に揃えてから比べる"}
    return issues


def check_window_change(status_map):
    """T6: 窓の変更は CV の減少の見かけ。過去は数え直されない。"""
    issues = {}
    for m, st in (status_map or {}).items():
        if st.get("window_changed"):
            issues[m] = {"trap": "T6", "level": WARN,
                         "why": "アトリビューションの窓を変更。CV の減少は見かけで、注文は変わらない"}
    return issues


def check_season(reports, orders_count, baseline_orders):
    """T7: 自社の実需がそろって伸びているなら、媒体の CV の伸びは季節 (広告ではない)。"""
    if baseline_orders and orders_count > baseline_orders * 1.2:
        return {"_all": {"trap": "T7", "level": WARN,
                         "why": f"自社注文が {baseline_orders}→{orders_count} と全体に伸びている。"
                                "媒体の CV の伸びは季節・セールの可能性。対照との差で見る"}}
    return {}


def check_outage(status_map, reports, orders_count):
    """T8: 状態ページの計測障害の告知 + 自社注文数との差。"""
    issues = {}
    for m, st in (status_map or {}).items():
        if st.get("measurement_incident"):
            issues[m] = {"trap": "T8", "level": FREEZE,
                         "why": "媒体の状態ページに計測障害の告知。配信は平常だが CV が欠ける。"
                                "自社注文数で補い、この週の媒体の数字で動かさない"}
    return issues


def check_fx_date(status_map):
    """T9: 費用と売上で、為替を換算した日 (レート) が違う。表示の ROAS がその比だけずれる。"""
    issues = {}
    for m, st in (status_map or {}).items():
        a, b = st.get("fx_rate_spend"), st.get("fx_rate_revenue")
        if st.get("fx_date_shift_days") or (a and b and abs(a - b) > 1e-9):
            pct = 100.0 * (a / b - 1.0) if a and b else 0.0
            issues[m] = {"trap": "T9", "level": WARN,
                         "why": f"費用は {a} 円/ドル、売上は {b} 円/ドルで換算 (換算の日が "
                                f"{st.get('fx_date_shift_days', 0)} 日ずれ)。表示の ROAS は {pct:+.1f}% ずれる。"
                                "同じ日のレートで円に揃えてから比べる"}
    return issues


def normalize(report_row, status=None, own_rate=None):
    """表示の数字を、円・同じ日のレートに揃える (T5・T9)。

    own_rate: 自社が帳簿で使うレート (無ければ媒体が売上に使ったレート)。
    返り値: {"spend_jpy","revenue_jpy","roas_display","roas_jpy","shift_pct"}。円建ての媒体はそのまま。
    """
    st = status or {}
    sd, rv = float(report_row["spend_display"]), float(report_row["revenue_display"])
    roas_display = rv / sd if sd else 0.0
    if st.get("currency", report_row.get("currency", "JPY")) == "JPY":
        return {"spend_jpy": sd, "revenue_jpy": rv, "roas_display": round(roas_display, 3),
                "roas_jpy": round(roas_display, 3), "shift_pct": 0.0}
    r_spend = st.get("fx_rate_spend") or own_rate
    r_rev = st.get("fx_rate_revenue") or own_rate
    if not r_spend or not r_rev:
        raise ValueError("ドル建ての媒体を円に揃えるには、換算レートが要る (status か own_rate)")
    spend_jpy, rev_jpy = sd * r_spend, rv * r_rev          # 媒体が使ったレートで元の円に戻す
    roas_jpy = rev_jpy / spend_jpy if spend_jpy else 0.0
    return {"spend_jpy": round(spend_jpy), "revenue_jpy": round(rev_jpy),
            "roas_display": round(roas_display, 3), "roas_jpy": round(roas_jpy, 3),
            "shift_pct": round(100.0 * (roas_display / roas_jpy - 1.0), 1) if roas_jpy else 0.0}


def gate(week, reports, status_map=None, orders_count=None, baseline_orders=None):
    """検査 (T1〜T9) を 1 つの門にまとめ、媒体ごとに pass/warn/freeze を返す。

    返り値: {
      "issues": [ {media, trap, level, why}, ... ],   # 見つかったずれ
      "verdict": {media: "pass"|"warn"|"freeze"},     # 媒体ごとの判定
      "frozen": [media, ...],                         # 提案も実行もできない媒体
    }
    """
    found = []

    def absorb(d):
        for m, info in d.items():
            found.append({"media": m, **info})

    if orders_count is not None:
        absorb(check_double_count(reports, orders_count))
        absorb(check_overlap(reports, orders_count))
    absorb(check_freshness(reports))
    if status_map is not None:
        absorb(check_learning(status_map))
        absorb(check_currency_tz(status_map))
        absorb(check_window_change(status_map))
        absorb(check_outage(status_map, reports, orders_count))
        absorb(check_fx_date(status_map))
    if orders_count is not None and baseline_orders is not None:
        absorb(check_season(reports, orders_count, baseline_orders))

    verdict = {m: PASS for m in reports}
    rank = {PASS: 0, WARN: 1, FREEZE: 2}
    for it in found:
        m = it["media"]
        if m == "_all":
            continue
        if rank[it["level"]] > rank[verdict.get(m, PASS)]:
            verdict[m] = it["level"]
    frozen = sorted([m for m, v in verdict.items() if v == FREEZE])
    return {"issues": found, "verdict": verdict, "frozen": frozen}

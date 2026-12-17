"""l07 (P10): 上限・承認・書き込みの権限。

  python labs/l07_caps.py --approval   # AI は承認できない・提案者と承認者は別
  python labs/l07_caps.py --total      # 総額の保存 (D10)
  python labs/l07_caps.py --worst      # 1 日 2 倍まで使う仕様を見込んだ上限
  python labs/l07_caps.py --retry      # タイムアウト・再送と冪等キー (D4)
  python labs/l07_caps.py --perm       # 書き込みの権限と鍵
  python labs/l07_caps.py --quiz       # 例題: この提案は通るか 5 問
"""
from _common import *  # noqa: F401,F403
from adops import approval, policy, executor, platforms, providers

PREV = dict(sim.CURRENT_ALLOCATION)


def _alloc(**kw):
    a = dict(PREV)
    a.update(kw)
    return a


def approvals():
    head("承認の段 ― AI は承認できない・提案者と承認者は別")
    small = _alloc(hanabi_sns=465_000, tsuyukusa_affiliate=385_000)
    medium = _alloc(hanabi_sns=530_000, tsuyukusa_affiliate=320_000)
    rows = []
    for name, prop, kw in (("小 (最大 3.8%)", small, {}), ("中 (最大 20.0%)", medium, {}),
                           ("総額の変更", medium, {"total_changed": True})):
        t = approval.tier(prop, PREV, **kw)
        for proposer, approver in (("agent", "agent"), ("agent", "manager"), ("agent", "marketing_lead"),
                                   ("manager", "manager"), ("agent", ("marketing_lead", "finance"))):
            a = approval.approve(prop, PREV, proposer, approver, **kw)
            who = approver if isinstance(approver, str) else "＋".join(approver)
            rows.append([name, t["tier"], proposer, who, "通る" if a["approved"] else "断る", clip(a["reason"], 44)])
    table(["提案", "段", "提案者", "承認者", "結果", "理由"], rows, right=[False] * 6)
    print("  総額の変更は責任者と財務の 2 人が要る。1 人では通らない")
    print(FICTION)
    save("l07_approval.json", {"rows": rows})


def total():
    head("総額の保存 (D10) ― 増やすだけの提案は断られる")
    prop = _alloc(hanabi_sns=540_000, nagare_video=420_000)
    chk = policy.check(prop, PREV)
    print(f"  提案: SNS +90,000・動画 +70,000 (減らす枠なし)。合計 {yen(sum(prop.values()))} 円 / 総額 {yen(sum(PREV.values()))} 円")
    for v in chk["violations"]:
        print(f"  [{v['code']}] {v['detail']}")
    monthly = policy.check(PREV, PREV, monthly_cap=9_500_000)
    for v in monthly["violations"]:
        print(f"  月で見ると [{v['code']}] {v['detail']}")
    print(f"  週 {yen(sum(PREV.values()))} 円 = 1 日あたり {yen(sum(PREV.values()) / 7)} 円。× 30.4 で、月 {yen(sum(PREV.values()) / 7 * 30.4)} 円まで使われうる")
    print(FICTION)
    save("l07_total.json", {"violations": chk["violations"]})


def worst():
    head("1 日 2 倍まで使う仕様を見込んだ上限")
    rows = []
    for daily in (100_000, 64_286, 150_000):
        r = platforms.apply_budget("hanabi_sns", daily, token=platforms.EXECUTOR_TOKEN)
        rows.append([yen(daily), yen(r["max_daily_spend"]), yen(r["max_monthly_spend"])])
    table(["平均日予算", "ある日の最大", "月の最大 (30.4 倍)"], rows, right=[True, True, True])
    print("  日予算 10 万円は「1 日 10 万円まで」ではない。最悪の日は 20 万円、月では 304 万円")
    caps = {"hanabi_sns": (50_000, 500_000)}
    prop = _alloc(hanabi_sns=540_000, tsuyukusa_affiliate=310_000)
    chk = policy.check(prop, PREV, caps=caps)
    for v in chk["violations"]:
        if v["code"] == "worst_case_daily":
            print(f"  上限 50 万円/週 の枠に 54 万円の提案 → [{v['code']}] {v['detail']}")
    print(FICTION)
    save("l07_worst.json", {"rows": rows})


def retry():
    head("タイムアウト・再送と冪等キー (D4)")
    sub("悪い作り: 「いまの日予算に 2 万円足す」を、応答が無いので送り直す")
    budget = 64_286
    for i in (1, 2):
        budget += 20_000
        print(f"  {i} 回目の送信 → 媒体の日予算 {yen(budget)} 円" + ("  (1 回目は届いていた。応答だけが落ちていた)" if i == 2 else ""))
    print(f"  意図 84,286 円 に対して {yen(budget)} 円。しかも媒体は 1 日にその 2 倍 ({yen(budget * 2)} 円) まで使う")
    sub("キットの作り: 「この週の配分をこの額にする」＋冪等キー。失敗は再試行せず人へ")
    alloc = _alloc(hanabi_sns=590_002)
    a = executor.apply_allocation(40, alloc, approved=True, token=platforms.EXECUTOR_TOKEN)
    b = executor.apply_allocation(40, alloc, approved=True, token=platforms.EXECUTOR_TOKEN)
    print(f"  1 回目: 冪等キー {a['idempotency_key']}・再送として吸収 {a['replays']} 件")
    print(f"  2 回目: 冪等キー {b['idempotency_key']}・再送として吸収 {b['replays']} 件 (日予算は変わらない)")
    try:
        executor.apply_allocation(40, alloc, approved=False, token=platforms.EXECUTOR_TOKEN)
    except PermissionError as e:
        print(f"  未承認のまま実行しようとすると: {e}")
    print(FICTION)
    save("l07_retry.json", {"first": a["replays"], "second": b["replays"]})


def perm():
    head("書き込みの権限と鍵 ― エージェントは読むだけ・実行役だけが書く")
    print(f"  エージェントのトークンで書けない: {executor.agent_cannot_write()}")
    try:
        platforms.apply_budget("hanabi_sns", 90_000, token=None)
    except platforms.WriteForbidden as e:
        say(f"  トークンなし: {e}")
    import inspect
    from adops import agent as agent_mod
    src = inspect.getsource(agent_mod) + inspect.getsource(providers)
    print(f"  agent.py・providers.py の中に実行役のトークンの名前があるか: {'EXECUTOR_TOKEN' in src}")
    print(f"  agent.py・providers.py の中に apply_budget の呼び出しがあるか: {'apply_budget' in src}")
    try:
        providers.get_provider("anthropic")
        print("  anthropic の呼び先: 作れた")
    except Exception as e:
        print(f"  anthropic の呼び先は既定で無効: {type(e).__name__}")
    print("  キーは環境変数に置き、記録・画面・コードに書かない (tests/test_hygiene.py が形を走査)")
    print(FICTION)
    save("l07_perm.json", {"agent_cannot_write": True})


def quiz():
    head("例題: この提案は通るか 5 問")
    qs = [
        ("1 SNS +10%・提携 -11% (総額そのまま)", _alloc(hanabi_sns=495_000, tsuyukusa_affiliate=355_000), {}, "marketing_lead"),
        ("2 指名語 +10%・一般語 -6%", _alloc(mitsuba_brand=330_000, mitsuba_generic=470_000), {}, "marketing_lead"),
        ("3 SNS +30%・提携 -34%", _alloc(hanabi_sns=585_000, tsuyukusa_affiliate=265_000), {}, "marketing_lead"),
        ("4 動画 +10% (学習中の週)・提携 -9%", _alloc(nagare_video=385_000, tsuyukusa_affiliate=365_000), {"frozen": ["nagare_video"]}, "marketing_lead"),
        ("5 SNS +3%・提携 -3.4% を担当マネージャーが承認", _alloc(hanabi_sns=463_500, tsuyukusa_affiliate=386_500), {}, "manager"),
    ]
    out = []
    for name, prop, kw, approver in qs:
        chk = policy.check(prop, PREV, **kw)
        ap = approval.approve(prop, PREV, "agent", approver)
        ok = chk["ok"] and ap["approved"]
        why = "; ".join(sorted({v["code"] for v in chk["violations"]})) or ap["reason"]
        out.append({"q": name, "ok": ok, "why": why})
        print(f"  {pad(name, 50)} → {'通る' if ok else '通らない'} ({why})")
    print(FICTION)
    save("l07_quiz.json", out)


if __name__ == "__main__":
    for flag, fn in (("--total", total), ("--worst", worst), ("--retry", retry), ("--perm", perm), ("--quiz", quiz)):
        if has(flag):
            fn()
            break
    else:
        approvals()

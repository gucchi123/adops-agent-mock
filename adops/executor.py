"""実行役: 承認済みの配分を媒体へ書き込む (模擬)。冪等キー・再試行しない。

- エージェントはここを呼べない (書き込みのトークンを持たない)。
- 「apply」は模擬。実際に外部へは何も送らない。
- 失敗は再試行しない (人へ戻す)。再送は冪等キーで 1 回にまとめる (D4)。
"""
import hashlib

from . import platforms, sim


def _idempotency_key(week, alloc):
    raw = str(week) + "|" + "|".join(f"{m}:{round(alloc[m])}" for m in sorted(alloc))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def apply_allocation(week, alloc, approved=False, token=None):
    """承認済みの配分を媒体へ (模擬)。approved=False なら何もしない。

    返り値: {"applied": [...], "idempotency_key": ..., "replays": n}
    token はエージェントには渡さない。実行役のトークンだけが通る。
    """
    if not approved:
        raise PermissionError("未承認の配分は実行できない。")
    key = _idempotency_key(week, alloc)
    applied, replays = [], 0
    for m in sim.MEDIA:
        daily = alloc[m] / 7.0
        # 同じ週・同じ配分の二重送信は冪等キーで 1 回に。再試行はしない。
        res = platforms.apply_budget(m, daily, token=token,
                                     idempotency_key=f"{key}:{m}")
        if res.get("idempotent_replay"):
            replays += 1
        applied.append({"media": m, "daily_budget": round(daily, 2),
                        "max_daily_spend": res["max_daily_spend"]})
    return {"applied": applied, "idempotency_key": key, "replays": replays}


def agent_cannot_write():
    """エージェントが媒体へ書けないことの確認 (トークン無し → 403/例外)。"""
    try:
        platforms.apply_budget("hanabi_sns", 50_000, token="agent", idempotency_key="x")
        return False
    except platforms.WriteForbidden:
        return True

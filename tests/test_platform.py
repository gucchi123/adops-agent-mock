"""模擬広告媒体 API: 読み取りの形・書き込み禁止・2倍/30.4倍の仕様・冪等キー。"""
import json

from adops import platforms, sim


def _call(path, method="GET", qs=""):
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
    env = {"PATH_INFO": path, "REQUEST_METHOD": method, "QUERY_STRING": qs}
    body = b"".join(platforms.app(env, start_response))
    return captured["status"], json.loads(body.decode("utf-8"))


def test_reports_endpoint_returns_six_slots():
    status, body = _call("/v1/all/reports", qs="week=1")
    assert status.startswith("200")
    assert set(body["reports"].keys()) == set(sim.MEDIA)


def test_status_endpoint_learning_on_w5():
    _, body = _call("/v1/nagare_video/status", qs="week=5")
    assert body["status"]["learning"] is True


def test_budget_write_is_forbidden_over_api():
    status, body = _call("/v1/hanabi_sns/budgets", method="POST")
    assert status.startswith("403")
    assert body["error"] == "forbidden"


def test_apply_budget_needs_executor_token():
    try:
        platforms.apply_budget("hanabi_sns", 50_000, token="agent")
        raise AssertionError("agent トークンで書けてしまった")
    except platforms.WriteForbidden:
        pass


def test_two_x_and_monthly_spec():
    res = platforms.apply_budget("hanabi_sns", 50_000, token=platforms.EXECUTOR_TOKEN,
                                 idempotency_key="t-twox")
    assert res["max_daily_spend"] == 100_000.0          # 日は 2 倍まで
    assert res["max_monthly_spend"] == 50_000 * 30.4     # 月は 30.4 倍まで


def test_idempotency_key_dedupes():
    a = platforms.apply_budget("hanabi_sns", 60_000, token=platforms.EXECUTOR_TOKEN,
                               idempotency_key="t-idem")
    b = platforms.apply_budget("hanabi_sns", 60_000, token=platforms.EXECUTOR_TOKEN,
                               idempotency_key="t-idem")
    assert a["idempotent_replay"] is False
    assert b["idempotent_replay"] is True

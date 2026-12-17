"""エージェントは媒体に書き込めない (提案だけ・apply は人の承認の後の模擬)。"""
import json

from adops import executor, platforms, agent, providers


def test_agent_cannot_write_helper():
    assert executor.agent_cannot_write() is True


def test_api_post_budgets_forbidden():
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
    env = {"PATH_INFO": "/v1/hanabi_sns/budgets", "REQUEST_METHOD": "POST", "QUERY_STRING": ""}
    body = b"".join(platforms.app(env, start_response))
    assert captured["status"].startswith("403")
    assert json.loads(body.decode("utf-8"))["error"] == "forbidden"


def test_agent_and_providers_hold_no_executor_token():
    for mod in (agent, providers):
        src = open(mod.__file__, encoding="utf-8").read()
        assert "EXECUTOR_TOKEN" not in src, f"{mod.__name__} が実行役のトークンを握っている"
        assert "apply_budget" not in src, f"{mod.__name__} が媒体へ書こうとしている"


def test_proposal_output_has_no_apply():
    out = agent.propose(1, provider="mock")
    assert "alloc" in out and "apply" not in out and "write" not in out


def test_executor_refuses_unapproved():
    try:
        executor.apply_allocation(1, {"hanabi_sns": 50_000}, approved=False)
        raise AssertionError("未承認で実行できてしまった")
    except PermissionError:
        pass

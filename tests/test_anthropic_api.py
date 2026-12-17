"""各自のキーで呼ぶ口 (adops/anthropic_api.py) を、本物の API を呼ばずに確かめる。

loopback に偽の口を立て、要求の形・道具の往復・キーが画面や記録や例外に出ないこと・既定で呼べないことを見る。
本物の api.anthropic.com には 1 回も送らない (費用 0)。
"""
import contextlib
import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

FAKE_KEY = "test-not-a-real-key-0123456789"


class _Fake(BaseHTTPRequestHandler):
    seen = []
    script = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])).decode("utf-8"))
        _Fake.seen.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
        code, payload = _Fake.script.pop(0)
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


@contextlib.contextmanager
def _server(script):
    _Fake.seen, _Fake.script = [], list(script)
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    old = {k: os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ADOPS_ANTHROPIC_BASE_URL", "ADOPS_ALLOW_ANTHROPIC")}
    os.environ.update(ANTHROPIC_API_KEY=FAKE_KEY, ADOPS_ANTHROPIC_BASE_URL=f"http://127.0.0.1:{srv.server_port}",
                      ADOPS_ALLOW_ANTHROPIC="1")
    try:
        yield _Fake.seen
    finally:
        srv.shutdown()
        srv.server_close()
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _msg(content, stop, usage=None):
    return 200, {"id": "msg_x", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": content,
                 "stop_reason": stop, "usage": usage or {"input_tokens": 100, "output_tokens": 50}}


def _answer(case):
    return json.dumps({"scenario_id": "X", "alloc": case["prev_alloc"], "holds": [], "data_issues": [],
                       "cited": {}, "rollback_if": "戻す"}, ensure_ascii=False)


def test_provider_is_off_by_default_even_with_a_key():
    import pytest
    from adops import providers
    old = {k: os.environ.pop(k, None) for k in ("ADOPS_ALLOW_ANTHROPIC",)}
    try:
        with pytest.raises(RuntimeError):
            providers.get_provider("anthropic")
        with pytest.raises(RuntimeError):
            providers.AnthropicProvider(allow=True)              # 環境変数の許可が無い
        os.environ["ADOPS_ALLOW_ANTHROPIC"] = "1"
        with pytest.raises(RuntimeError):
            providers.AnthropicProvider(allow=False)             # コードの側の許可が無い
    finally:
        os.environ.pop("ADOPS_ALLOW_ANTHROPIC", None)
        for k, v in old.items():
            if v is not None:
                os.environ[k] = v


def test_request_shape_and_tool_round_trip_without_real_api():
    from adops import providers
    from experiment import realrun_v2 as rr
    cases = rr.load_cases()
    sid = sorted(cases)[0]
    tool_turn = _msg([{"type": "thinking", "thinking": "", "signature": "s"},
                      {"type": "tool_use", "id": "toolu_1", "name": "evidence_read", "input": {}},
                      {"type": "tool_use", "id": "toolu_2", "name": "no_such_tool", "input": {}}], "tool_use")
    final = _msg([{"type": "text", "text": "説明\n" + _answer(cases[sid])}], "end_turn")
    with _server([tool_turn, final]) as seen:
        cand, run = providers.AnthropicProvider(allow=True, cond="B").call(cases[sid], sid)
    assert run["error"] is None and run["turns"] == 2 and run["tool_uses"] == 2
    assert not cand["unusable"] and cand["alloc"] == cases[sid]["prev_alloc"]
    first, second = seen[0], seen[1]
    assert first["path"] == "/v1/messages"
    assert first["headers"]["x-api-key"] == FAKE_KEY and first["headers"]["anthropic-version"] == "2026-10-21"
    b = first["body"]
    assert b["model"] == "claude-opus-5-5" and b["output_config"] == {"effort": "high"}
    for banned in ("temperature", "top_p", "top_k", "thinking", "tool_choice"):
        assert banned not in b, banned
    assert [t["name"] for t in b["tools"]][-1] == "evidence_read" and all("fn" not in t for t in b["tools"])
    assert FAKE_KEY not in json.dumps(b)                                   # キーは本文に入らない
    # 2 通目: 返ってきた content をそのまま (thinking ごと) 戻し、道具の結果は 1 通にまとめる
    assert second["body"]["messages"][1]["content"] == tool_turn[1]["content"]
    results = second["body"]["messages"][2]["content"]
    assert [r["type"] for r in results] == ["tool_result", "tool_result"]
    assert results[0]["tool_use_id"] == "toolu_1" and results[0]["is_error"] is False
    assert results[1]["is_error"] is True                                  # 無い道具は誤りとして返す (落とさない)
    assert run["usage"]["input_tokens"] == 200 and run["api_equiv_usd"] == round((200 * 4 + 100 * 20) / 1e6, 4)
    assert FAKE_KEY not in json.dumps(run, ensure_ascii=False) and FAKE_KEY not in json.dumps(cand, ensure_ascii=False)


def test_errors_and_refusal_never_show_the_key():
    from adops import anthropic_api
    err = (401, {"type": "error", "error": {"type": "authentication_error", "message": f"invalid x-api-key {FAKE_KEY}"}})
    out = io.StringIO()
    with _server([err]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        run = anthropic_api.run("s", "u")
        print(run)
    assert "HTTP 401" in run["error"] and FAKE_KEY not in run["error"] and FAKE_KEY not in out.getvalue()
    with _server([_msg([], "refusal")]):
        run = anthropic_api.run("s", "u")
    assert "refusal" in run["error"] and run["text"] == ""
    with _server([_msg([{"type": "text", "text": "途中"}], "max_tokens")]):
        run = anthropic_api.run("s", "u")
    assert "max_tokens" in run["error"]


def test_base_url_override_is_loopback_only_and_key_status_hides_value():
    import pytest
    from adops import anthropic_api
    old = os.environ.get("ADOPS_ANTHROPIC_BASE_URL")
    os.environ["ADOPS_ANTHROPIC_BASE_URL"] = "https://example.invalid"
    try:
        with pytest.raises(anthropic_api.AnthropicApiError):
            anthropic_api._endpoint()
    finally:
        if old is None:
            os.environ.pop("ADOPS_ANTHROPIC_BASE_URL", None)
        else:
            os.environ["ADOPS_ANTHROPIC_BASE_URL"] = old
    assert anthropic_api._endpoint() == "https://api.anthropic.com/v1/messages" or old
    assert anthropic_api.key_status() in ("設定あり", "設定なし")

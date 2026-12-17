"""各自のキーで Claude API (Messages API) を直接呼ぶ口。標準ライブラリ (urllib) だけ。

- 既定では決して呼ばない。呼ぶのは、受講者が次の 3 つを自分で揃えたときだけ (費用が発生する):
    1. 環境変数 ANTHROPIC_API_KEY (各自のキー)
    2. 環境変数 ADOPS_ALLOW_ANTHROPIC=1
    3. コードの側で allow=True (ラボ l12 の --send)
- 🔴 キーは環境変数から読むだけ。画面・ログ・記録・例外の文に出さない。引数でも受け取らない。
- 送るのは、場面の観測 (管理画面の表など・すべて架空) と指示文だけ。送り先は api.anthropic.com だけ
  (テスト用に loopback の偽の口へ向けることはできる。ほかのホストは断る)。
- 道具 (読み取りだけ) は、モデルが tool_use を返したら手元の関数で実行し、tool_result を返す往復を回す。
- このキットは外部パッケージを入れない方針なので SDK ではなく HTTP を直接書いている。
  自分の製品に入れるときは、公式の SDK (pip install anthropic) を使うほうが、再試行・型・ストリーミングで有利。

モデル claude-opus-5-5 の決まり (2026-11 時点):
- thinking は常に入る (止める指定は 400)。深さは output_config.effort で決める。既定は medium なので、実測と揃えて high を明示する。
- temperature / top_p / top_k は送らない (400)。道具の強制 (tool_choice any/tool) も送らない。
- stop_reason が refusal のときは content を読まずにエラーにする (別のモデルへの自動の切り替えは使わない。
  実測は「どのモデルが答えたか」を固定したいので)。
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

API_HOST = "api.anthropic.com"
API_URL = f"https://{API_HOST}/v1/messages"
API_VERSION = "2026-10-21"
DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "high"
MAX_TOKENS = 16000              # ストリーミングなしで時間切れにならない範囲
MAX_TURNS_TOOLS = 15
TIMEOUT_SEC = 600
# 費用の目安 (ドル / 100 万トークン。2026-10-06 時点の公開価格。変わるので、請求は Console で確かめる)
PRICE_PER_MTOK = {"claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20}}
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class AnthropicApiError(RuntimeError):
    """API の失敗。文にキー・ヘッダーは入れない (種類・HTTP の番号・API が返した短い説明だけ)。"""


def key_status():
    """キーが設定されているかだけを返す (値は返さない・表示しない)。"""
    return "設定あり" if os.environ.get("ANTHROPIC_API_KEY") else "設定なし"


def _endpoint():
    """送り先。既定は api.anthropic.com。ADOPS_ANTHROPIC_BASE_URL は loopback (テストの偽の口) だけ許す。"""
    base = os.environ.get("ADOPS_ANTHROPIC_BASE_URL")
    if not base:
        return API_URL
    u = urllib.parse.urlparse(base)
    if u.hostname not in _LOOPBACK:
        raise AnthropicApiError("ADOPS_ANTHROPIC_BASE_URL は loopback だけ (テスト用)。ほかの送り先は断る")
    return base.rstrip("/") + "/v1/messages"


def build_body(system, messages, tools=None, model=DEFAULT_MODEL, effort=DEFAULT_EFFORT, max_tokens=MAX_TOKENS):
    """送る JSON。キーは入らない (キーはヘッダーにだけ載せる)。--dry はこれを見せる。"""
    body = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages,
            "output_config": {"effort": effort}}
    if tools:
        body["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]}
                         for t in tools]
    return body


def _post(body):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise AnthropicApiError("環境変数 ANTHROPIC_API_KEY が無い (各自のキーを自分の端末で設定する)")
    req = urllib.request.Request(_endpoint(), data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
                                 headers={"x-api-key": key, "anthropic-version": API_VERSION,
                                          "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode("utf-8", "replace")).get("error", {})
        except ValueError:
            err = {}
        kind = {400: "要求の形が違う", 401: "キーが通らない", 403: "権限が無い", 404: "モデルか口が無い",
                429: "回数か残高の上限", 529: "混雑"}.get(e.code, "サーバー側の失敗" if e.code >= 500 else "失敗")
        msg = str(err.get("message", ""))[:200].replace(key, "<key>")
        raise AnthropicApiError(f"HTTP {e.code} ({kind}) {err.get('type', '')}: {msg}") from None
    except urllib.error.URLError as e:
        raise AnthropicApiError(f"つながらない: {type(e.reason).__name__}") from None


def usd_of(model, usage):
    p = PRICE_PER_MTOK.get(model)
    if not p:
        return None
    return round((usage.get("input_tokens", 0) * p["input"] + usage.get("output_tokens", 0) * p["output"]
                  + usage.get("cache_read_input_tokens", 0) * p["cache_read"]) / 1e6, 4)


def run(system, user, tools=None, model=DEFAULT_MODEL, effort=DEFAULT_EFFORT, max_turns=None):
    """1 問を解かせる。戻りの形は agent_sdk.run と同じ (text・trace・turns・usage・api_equiv_usd・seconds・error)。

    tools: [{"name","description","input_schema","fn": callable(args)->(text, is_error)}] または None。
    """
    fns = {t["name"]: t["fn"] for t in (tools or [])}
    max_turns = max_turns or (MAX_TURNS_TOOLS if tools else 1)
    messages = [{"role": "user", "content": user}]
    trace, usage, text, turns, err, stop = [], {}, "", 0, None, None
    t0 = time.time()
    try:
        while turns < max_turns:
            turns += 1
            res = _post(build_body(system, messages, tools, model, effort))
            for k, v in (res.get("usage") or {}).items():
                if isinstance(v, int):
                    usage[k] = usage.get(k, 0) + v
            stop = res.get("stop_reason")
            if stop == "refusal":                                  # content を読まない
                err = "モデルが断った (refusal)"
                break
            content = res.get("content") or []
            texts = [b.get("text", "") for b in content if b.get("type") == "text"]
            text = texts[-1] if texts else text
            if stop != "tool_use":
                if stop == "max_tokens":
                    err = "出力が上限で切れた (max_tokens)"
                break
            messages.append({"role": "assistant", "content": content})     # thinking も含めてそのまま返す
            results = []
            for b in content:
                if b.get("type") != "tool_use":
                    continue
                fn = fns.get(b.get("name"))
                if fn is None:
                    out, bad = json.dumps({"error": "その道具は無い"}, ensure_ascii=False), True
                else:
                    out, bad = fn(b.get("input") or {})
                trace.append({"tool": b.get("name"), "input": b.get("input"), "is_error": bad, "out_chars": len(out)})
                results.append({"type": "tool_result", "tool_use_id": b["id"], "content": out, "is_error": bool(bad)})
            messages.append({"role": "user", "content": results})          # 結果は 1 通にまとめて返す
        else:
            err = f"往復が上限 ({max_turns}) に達した"
    except AnthropicApiError as e:
        err = str(e)
    return {"text": text, "trace": trace, "tool_uses": len(trace), "turns": turns,
            "api_equiv_usd": usd_of(model, usage), "seconds": round(time.time() - t0, 1),
            "usage": {k: usage.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                "cache_creation_input_tokens") if k in usage},
            "error": err, "terminal": stop, "session_id": None}

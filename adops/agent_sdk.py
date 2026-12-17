"""収録者の実測用: Claude Agent SDK をプランのログインで呼ぶ (API クレジットを使わない)。

- 子プロセスの環境で ANTHROPIC_API_KEY を空にする → キーではなく Claude Code のログインで動く。
  キーの値は読まない・表示しない・記録しない。
- 組み込みの道具 (Read・Bash など) は外す (tools=[])。道具は渡したものだけ (SDK の MCP サーバ)。
- 手元の設定・記憶・ファイルが混ざらないよう setting_sources=[]・strict_mcp_config・空の作業フォルダ。
- 道具なしの条件 (A・A+) は max_turns=1 の一発。
- 標準ライブラリのみの方針は守る: claude_agent_sdk はこの関数の中でだけ import する
  (mock・replay・テストでは読み込まれない。標準ライブラリだけの方針の例外は実測の経路だけ)。

🔴 受講者向けの道ではない。受講者は replay (キー不要) か各自のキーで。
"""
import asyncio
import tempfile
import time

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "high"
MAX_TURNS_TOOLS = 15


def run(system, user, tools=None, server_name="adops_ro", model=DEFAULT_MODEL,
        effort=DEFAULT_EFFORT, max_turns=None):
    """1 問を Agent SDK で解かせる。

    tools: [{"name","description","input_schema","fn": callable(args)->(text, is_error)}] または None。
    戻り: {"text","trace","turns","usage","api_equiv_usd","seconds","error","terminal","session_id"}
    """
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage, SdkMcpTool,
                                  TextBlock, ToolUseBlock, create_sdk_mcp_server, query)
    trace = []

    def handler_for(spec):
        async def h(args):
            out, err = spec["fn"](args or {})
            trace.append({"tool": spec["name"], "input": args, "is_error": err, "out_chars": len(out)})
            return {"content": [{"type": "text", "text": out}], "is_error": err}
        return h

    servers, allowed = {}, []
    if tools:
        ts = [SdkMcpTool(name=t["name"], description=t["description"],
                         input_schema=t["input_schema"], handler=handler_for(t)) for t in tools]
        servers = {server_name: create_sdk_mcp_server(server_name, tools=ts)}
        allowed = [f"mcp__{server_name}__{t['name']}" for t in tools]
    if max_turns is None:
        max_turns = MAX_TURNS_TOOLS if tools else 1
    opts = ClaudeAgentOptions(
        model=model, system_prompt=system, tools=[], mcp_servers=servers, allowed_tools=allowed,
        strict_mcp_config=True, setting_sources=[], max_turns=max_turns,
        cwd=tempfile.mkdtemp(prefix="adops_sdk_"),
        env={"ANTHROPIC_API_KEY": "", "ENABLE_TOOL_SEARCH": "false"},   # 🔴 キーを空に → ログインで動く
        **({"effort": effort} if effort else {}))
    texts, tool_uses, res = [], 0, {}

    async def main():
        nonlocal tool_uses
        async for m in query(prompt=user, options=opts):
            if isinstance(m, AssistantMessage):
                for b in m.content:
                    if isinstance(b, TextBlock):
                        texts.append(b.text)
                    elif isinstance(b, ToolUseBlock):
                        tool_uses += 1
            elif isinstance(m, ResultMessage):
                res.update(usage=m.usage or {}, api_equiv_usd=m.total_cost_usd, turns=m.num_turns,
                           is_error=m.is_error, result=m.result, session_id=m.session_id,
                           terminal=getattr(m, "terminal_reason", None))

    t0 = time.time()
    asyncio.run(main())
    secs = round(time.time() - t0, 1)
    text = texts[-1] if texts else (res.get("result") or "")
    u = res.get("usage") or {}
    return {"text": text, "trace": trace, "tool_uses": tool_uses, "turns": res.get("turns"),
            "api_equiv_usd": res.get("api_equiv_usd"), "seconds": secs,
            "usage": {k: u.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                            "cache_creation_input_tokens") if k in u},
            "error": ((res.get("result") or "")[:300] or "is_error") if res.get("is_error") else
                     (None if res else "ResultMessage が来なかった"),
            "terminal": res.get("terminal"), "session_id": res.get("session_id")}

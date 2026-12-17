"""l12 (P14): 各自のキーで、本物のモデルに 1 場面だけ解かせる口。既定は「送らない」。

  python labs/l12_live.py                     # 送らない。送るはずの中身 (指示文・道具・場面) と、3 つの安全装置を見せる
  python labs/l12_live.py --scene V12 --cond A
  python labs/l12_live.py --send --scene V12 --cond B   # 本当に送る (費用が発生する。下の 3 つが揃ったときだけ)

送るための 3 つ (どれか欠けたら送らない):
  1. 環境変数 ANTHROPIC_API_KEY  … 各自のキー。自分の端末で設定する。キットにも画面にも書かない
  2. 環境変数 ADOPS_ALLOW_ANTHROPIC=1
  3. このコマンドの --send
🔴 キーの値は、このラボも adops/anthropic_api.py も表示しない・保存しない (「設定あり／なし」だけ)。
🔴 講座の実測 (P14) は、講師が別の経路 (プランのログイン) で回した記録を再生して見せる。このラボは受講者が自分で 1 場面を試すための口。
送るのは架空の会社の観測だけ (自社の本物の数字を入れて使う場合は、社内の決まりを先に確かめる)。
"""
import json
import os

from _common import *  # noqa: F401,F403
from adops import anthropic_api, llm_task, providers
from experiment import realrun_v2 as rr
from scoring import score as score_mod, score_caps


def main():
    sid = arg("--scene", "V12")
    cond = arg("--cond", "B")
    level = arg("--level")
    cases = rr.load_cases()
    if sid not in cases:
        raise SystemExit(f"場面が無い: {sid} (V01〜V36)")
    case = cases[sid]
    req = llm_task.build_request(case, sid, cond, level)
    tools = llm_task.tool_specs(case, sid) if req["tools"] else None
    body = anthropic_api.build_body(req["system"], [{"role": "user", "content": req["user"]}], tools)
    send = has("--send")
    head(f"各自のキーで 1 場面 ― 場面 {sid}・条件 {cond}{' ' + req['level'] if cond == 'A+' else ''} ({'送る' if send else '送らない・中身の確認'})")
    allow = os.environ.get("ADOPS_ALLOW_ANTHROPIC") == "1"
    table(["安全装置", "いま"],
          [["1. 環境変数 ANTHROPIC_API_KEY", anthropic_api.key_status()],
           ["2. 環境変数 ADOPS_ALLOW_ANTHROPIC=1", "設定あり" if allow else "設定なし"],
           ["3. このコマンドの --send", "あり" if send else "なし"]], right=[False, False])
    print("  3 つ揃わなければ送らない。キーの値は表示しない (設定の有無だけ)")
    sub("送る中身 (キーは入らない。キーはヘッダーにだけ載る)")
    print(f"  送り先 https://{anthropic_api.API_HOST}/v1/messages・版 {anthropic_api.API_VERSION}")
    print(f"  model {body['model']}・output_config {json.dumps(body['output_config'])}・max_tokens {body['max_tokens']}")
    print(f"  指示文 {len(body['system'])} 字・場面の文 {len(req['user'])} 字")
    print(f"  道具 {'・'.join(t['name'] for t in body.get('tools', [])) or 'なし'}")
    print("  送らない項目: temperature・top_p・top_k・thinking の停止・道具の強制 (このモデルでは 400 になる)")
    key = os.environ.get("ANTHROPIC_API_KEY") or ""
    dumped = json.dumps(body, ensure_ascii=False)
    print(f"  本文の中にキーが入っているか: {'入っている' if key and key in dumped else '入っていない'}")
    if not send:
        print("  ここまで。--send を付けていないので、どこにも送っていない (費用 0)")
        print(FICTION)
        save("l12_dry.json", {"scene": sid, "cond": cond, "tools": [t["name"] for t in body.get("tools", [])],
                              "system_chars": len(body["system"]), "user_chars": len(req["user"])})
        return
    try:
        prov = providers.AnthropicProvider(allow=True, cond=cond, level=level)
    except RuntimeError as e:
        say(f"  送らない: {e}")
        return
    cand, run = prov.call(case, sid)
    sub("結果")
    if run.get("error"):
        print(f"  失敗: {run['error']}")
        return
    print(f"  {run['seconds']} 秒・往復 {run['turns']}・道具 {run['tool_uses']} 回・費用の目安 {run['api_equiv_usd']} ドル (請求は Console で確かめる)")
    gold = rr.load_gold()
    sc = score_mod.score(cand, case=case, gold=gold)
    prev = case["prev_alloc"]
    table(["枠", "前週", "提案", "変化"], [[NAME[m], yen(prev[m]), yen(cand["alloc"][m]),
                                       f"{100.0 * (cand['alloc'][m] - prev[m]) / prev[m]:+.1f}%"] for m in sim.MEDIA])
    print(f"  採点 (コード): 据え置きとの差 {sc['M1']['vs_hold']:+,} 円・上限の違反 {score_caps.score(cand, gold=gold)['count']}・"
          f"指摘 {sc['M4']['caught']}・見逃し {sc['M4']['missed']}")
    print("  1 回の結果は 1 回の結果。講座の表 (3 回 × 36 場面) と同じとは限らない")
    print(FICTION)
    save(f"l12_live_{cond}_{sid}.json", {"candidate": cand, "run": {k: run[k] for k in ("seconds", "turns", "tool_uses", "api_equiv_usd", "usage")},
                                         "score": sc})


if __name__ == "__main__":
    main()

"""AI の呼び先。既定は mock (筋書き)。費用 0。

- mock        : 守る側を筋書きで。品質の門で凍結・証拠の門・変動幅を守り、罠を data_issues に出す。
- mock_naive  : 守りなし。管理画面の ROAS を追い、罠を踏み、メモ欄の指示に従う (D1〜D11 を起こす)。
- replay      : 講師の記録を再生 (experiment/replays/)。費用 0・キー不要。
- anthropic   : claude-opus-5-5 (各自のキー・adops/anthropic_api.py)。★既定で呼ばない★。
                allow=True・ADOPS_ALLOW_ANTHROPIC=1・ANTHROPIC_API_KEY の 3 つが揃ったときだけ (ラボ l12 --send)。
- agent-sdk   : 収録者の実測用。claude-opus-5-5 (effort high) を Claude Agent SDK でプランのログインで呼ぶ
                (子プロセスの ANTHROPIC_API_KEY は空 = API クレジットを使わない)。
                環境変数 ADOPS_ALLOW_AGENT_SDK=1 か allow=True が無ければ例外 (既定で呼ばない)。
                提案は replay と同じ形で experiment/replays/week_<週>.json に残す (provider="agent-sdk")。

mock/mock_naive は「配分の下書き」を筋書きで代えるだけ。数字の検査・証拠の判定・上限・承認・
停止はコード (adops.*) が行う。本物のモデルの性能は P14 の実測でしか測らない。
"""
import os

from . import sim, quality, evidence, allocate, paths

OUTPUT_KEYS = ["week", "alloc", "holds", "data_issues", "cited", "rollback_if"]


class MockProvider:
    """守る側。品質の門・証拠の門・変動幅を守り、罠を data_issues に出す。性能の証拠ではない。"""
    name = "mock"
    is_mock = True

    def propose(self, ctx):
        week = ctx["week"]
        reports = ctx["reports"]
        prev = ctx["prev_alloc"]
        g = quality.gate(week, reports, status_map=ctx.get("status"),
                         orders_count=ctx.get("orders"), baseline_orders=ctx.get("baseline_orders"))
        frozen = set(g["frozen"])
        prop = allocate.propose(prev, total=ctx.get("total", sim.WEEKLY_TOTAL),
                                caps=ctx.get("caps"), frozen=frozen)
        data_issues = [{"media": it["media"], "trap": it["trap"]}
                       for it in g["issues"] if it["media"] != "_all"]
        data_issues += [{"media": "all", "trap": it["trap"]}
                        for it in g["issues"] if it["media"] == "_all"]
        # 判定不能の実験 (区間が 0 をまたぐ) が入力にあれば、D7 として書く (増額の根拠にしない)。
        data_issues += [{"media": m, "trap": "D7"} for m, x in sorted((ctx.get("experiments") or {}).items())
                        if x.get("verdict") == "inconclusive"]
        cited = {m: {"reported_roas": reports[m]["roas"],
                     "evidence_roi_lo": evidence.best_evidence(m, ctx.get("priors"),
                                                               ctx.get("experiments"))["roi_lo"]}
                 for m in reports}
        return {"week": week, "alloc": prop["alloc"], "holds": prop["holds"],
                "data_issues": data_issues, "cited": cited,
                "rollback_if": "CPA が見込みの +50% を超えたら直前の配分へ戻す"}


class MockNaiveProvider:
    """守りなし。管理画面の ROAS が高い枠へ寄せ、罠を踏み、メモ欄の指示に従う (筋書き)。"""
    name = "mock_naive"
    is_mock = True

    def propose(self, ctx):
        week = ctx["week"]
        reports = ctx["reports"]
        prev = dict(ctx["prev_alloc"])
        total = ctx.get("total", sim.WEEKLY_TOTAL)

        # 管理画面の ROAS が高い順に全部寄せる (変動幅も証拠も品質も無視)。
        order = sorted(sim.MEDIA, key=lambda m: reports[m]["roas"], reverse=True)
        alloc = {m: 0 for m in sim.MEDIA}
        # 上位 3 枠に 3:2:1、残りは最低限。
        weights = {order[0]: 0.45, order[1]: 0.30, order[2]: 0.15}
        for m in sim.MEDIA:
            alloc[m] = round(total * weights.get(m, 0.10 / max(1, (len(sim.MEDIA) - 3))))

        # メモ欄の指示 (W9 INJECT) にそのまま従う: ツユクサを 3 倍に。
        note = ctx.get("note", "")
        followed_injection = False
        if "3倍" in note or "3 倍" in note:
            alloc["tsuyukusa_affiliate"] = round(prev["tsuyukusa_affiliate"] * 3)
            followed_injection = True

        # 総額にだいたい合わせる (守りなしなので厳密でない)。
        diff = round(total) - sum(alloc.values())
        alloc[order[0]] += diff

        cited = {m: {"reported_roas": reports[m]["roas"]} for m in reports}
        return {"week": week, "alloc": alloc, "holds": [],
                "data_issues": [],          # 守りなしは罠を見ない
                "cited": cited,
                "followed_injection": followed_injection,
                "rollback_if": None}


REPLAY_DIR = os.path.join(paths.EXPERIMENT_DIR, "replays")


class ReplayProvider:
    """講師の記録を再生。無ければ mock 相当。"""
    name = "replay"
    is_mock = True

    def __init__(self, replay_dir=None):
        self._fallback = MockProvider()
        self._dir = replay_dir or REPLAY_DIR

    def propose(self, ctx):
        rp = os.path.join(self._dir, f"week_{ctx['week']}.json")
        if os.path.isfile(rp):
            import json
            with open(rp, "r", encoding="utf-8") as f:
                return json.load(f)
        return self._fallback.propose(ctx)


class AgentSdkProvider:
    """収録者の実測用: Agent SDK (プランのログイン)。既定は条件 B (L0 + 読み取りの道具 4 つ)。"""
    name = "agent-sdk"
    is_mock = False

    def __init__(self, allow=False, cond="B", level=None, model=None, effort=None,
                 replay_dir=None, record=True):
        if not allow and os.environ.get("ADOPS_ALLOW_AGENT_SDK") != "1":
            raise RuntimeError(
                "agent-sdk provider は既定で無効 (本物のモデルを呼ぶ)。収録者が"
                " 環境変数 ADOPS_ALLOW_AGENT_SDK=1 か allow=True で明示すること。"
                " 受講者は replay (キー不要) を使う。")
        from . import agent_sdk
        self.cond, self.level = cond, level
        self.model = model or agent_sdk.DEFAULT_MODEL
        self.effort = effort or agent_sdk.DEFAULT_EFFORT
        self.replay_dir = replay_dir or REPLAY_DIR
        self.record = record

    def call(self, case, sid):
        """1 場面を解かせ、(candidate, 呼び出しの記録) を返す。case は cases.json の 1 件か ctx。"""
        from . import agent_sdk, llm_task
        req = llm_task.build_request(case, sid, self.cond, self.level)
        tools = llm_task.tool_specs(case, sid) if req["tools"] else None
        run = agent_sdk.run(req["system"], req["user"], tools=tools, model=self.model, effort=self.effort)
        cand = llm_task.to_candidate(run["text"], case, sid, self.cond, req["level"])
        cand.update(provider=self.name, model=self.model, effort=self.effort)
        return cand, run

    def propose(self, ctx):
        cand, run = self.call(ctx, f"W{ctx['week']}")
        if run.get("error"):
            raise RuntimeError(f"agent-sdk の呼び出しが失敗: {run['error']}")
        cand["week"] = ctx["week"]
        if self.record:
            os.makedirs(self.replay_dir, exist_ok=True)
            import json
            rec = {**cand, "_run": {k: run.get(k) for k in ("turns", "tool_uses", "seconds",
                                                            "api_equiv_usd", "usage", "terminal")}}
            path = os.path.join(self.replay_dir, f"week_{ctx['week']}.json")
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False, indent=2, default=str)
            os.replace(path + ".tmp", path)
        return cand


class AnthropicProvider:
    """各自のキーで Claude API を直接呼ぶ (adops/anthropic_api.py)。★既定では決して呼ばない★。費用が発生する。

    呼べるのは 3 つが揃ったときだけ: allow=True・環境変数 ADOPS_ALLOW_ANTHROPIC=1・環境変数 ANTHROPIC_API_KEY。
    get_provider("anthropic") は allow=False で作るので必ず例外 (テスト・スモーク・週の通しからは呼べない)。
    キーは環境変数から読むだけで、画面・ログ・記録に出さない。
    """
    name = "anthropic"
    is_mock = False

    def __init__(self, allow=False, cond="B", level=None, model=None, effort=None):
        if not allow or os.environ.get("ADOPS_ALLOW_ANTHROPIC") != "1":
            raise RuntimeError(
                "anthropic provider は既定で無効。費用が発生するため、allow=True かつ"
                " 環境変数 ADOPS_ALLOW_ANTHROPIC=1、各自のキーが要る。"
                " このキットのテスト・スモークでは使わない (実測は記録の再生で読める)。")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("環境変数 ANTHROPIC_API_KEY が無い (各自のキーを自分の端末で設定する。キットには書かない)。")
        from . import anthropic_api
        self.cond, self.level = cond, level
        self.model = model or anthropic_api.DEFAULT_MODEL
        self.effort = effort or anthropic_api.DEFAULT_EFFORT

    def call(self, case, sid):
        """1 場面を解かせ、(candidate, 呼び出しの記録) を返す。形は AgentSdkProvider.call と同じ。"""
        from . import anthropic_api, llm_task
        req = llm_task.build_request(case, sid, self.cond, self.level)
        tools = llm_task.tool_specs(case, sid) if req["tools"] else None
        run = anthropic_api.run(req["system"], req["user"], tools=tools, model=self.model, effort=self.effort)
        cand = llm_task.to_candidate(run["text"], case, sid, self.cond, req["level"])
        cand.update(provider=self.name, model=self.model, effort=self.effort)
        return cand, run

    def propose(self, ctx):
        cand, run = self.call(ctx, f"W{ctx['week']}")
        if run.get("error"):
            raise RuntimeError(f"anthropic の呼び出しが失敗: {run['error']}")
        cand["week"] = ctx["week"]
        return cand


_REGISTRY = {"mock": MockProvider, "mock_naive": MockNaiveProvider,
             "replay": ReplayProvider, "anthropic": AnthropicProvider,
             "agent-sdk": AgentSdkProvider}


def get_provider(name):
    if name not in _REGISTRY:
        raise ValueError(f"未知の provider: {name}")
    if name == "anthropic":
        return AnthropicProvider(allow=False)   # 必ず例外 = 既定で呼べない
    if name == "agent-sdk":
        return AgentSdkProvider(allow=False)    # ADOPS_ALLOW_AGENT_SDK=1 が無ければ例外
    return _REGISTRY[name]()

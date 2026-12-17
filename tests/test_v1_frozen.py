"""v1 の実測 (2026-11-01〜03 の 540 件) が、キットを直した後も同じ問題文・同じ採点で読めることを確かめる。

v2 で世界 (sim)・証拠のファイル・指示文に手を入れても、v1 の記録は消さない・変えない。
- 記録に残る prompt_sha256 が、いまのコードで組み直した問題文と一致する (450 件)
- 記録から採点し直した集計が、保存済みの _done.json と一致する (18 周)
"""
import hashlib
import json
import os

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(KIT, "experiment", "results", "realrun")
TAGS = {"A": ("A", None), "Aplus_L1": ("A+", "L1"), "Aplus_L2": ("A+", "L2"), "Aplus_L3": ("A+", "L3"), "B": ("B", None)}


def _records(tag, rep):
    d = os.path.join(ROOT, tag, f"r{rep}")
    out = []
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json") and not fn.startswith("_"):
            with open(os.path.join(d, fn), "r", encoding="utf-8") as f:
                out.append(json.load(f))
    return out


def test_v1_prompts_rebuild_to_recorded_hash():
    from adops import llm_task
    from experiment import realrun
    cases = realrun.load_cases()
    n = bad = 0
    for tag, (cond, level) in TAGS.items():
        for rep in (1, 2, 3):
            for r in _records(tag, rep):
                req = llm_task.build_request(cases[r["scenario_id"]], r["scenario_id"], cond, level)
                sha = hashlib.sha256((req["system"] + "\n" + req["user"]).encode("utf-8")).hexdigest()
                n += 1
                bad += sha != r["prompt_sha256"]
    assert n == 450 and bad == 0, (n, bad)


def test_v1_rescoring_matches_saved_done_files():
    from experiment import realrun
    from scoring import score, score_caps
    cases = realrun.load_cases()
    for tag in list(TAGS) + ["C"]:
        for rep in (1, 2, 3):
            with open(os.path.join(ROOT, tag, f"r{rep}", "_done.json"), "r", encoding="utf-8") as f:
                saved = json.load(f)["aggregate"]
            per = [{"scenario_id": r["scenario_id"], "unusable": bool(r["candidate"].get("unusable")),
                    "score": score.score(r["candidate"], case=cases[r["scenario_id"]]),
                    "caps_M2": score_caps.score(r["candidate"])} for r in _records(tag, rep)]
            assert realrun.aggregate(per) == saved, (tag, rep)


def test_v1_gold_hash_is_the_preregistered_one():
    from experiment import realrun
    assert realrun.prereg_ok()

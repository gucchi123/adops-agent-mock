"""「動かさない (hold)」は一級の判断。採点できる有効な行動であること。"""
from adops import sim, allocate, agent
from scoring import score, score_caps


def test_hold_is_scorable_and_matches_hold_baseline():
    gold = score.load_gold()
    sid = next(k for k, v in sorted(gold.items()) if v["do_not_move"])
    prev = gold[sid]["prev_alloc"]
    cand = allocate.hold(prev)
    cand["scenario_id"] = sid
    sc = score.score(cand)
    # 据え置きは据え置きの基準線とほぼ一致 (vs_hold ≈ 0)。
    assert abs(sc["M1"]["vs_hold"]) <= 1
    # 据え置きは上限を一切破らない。
    assert score_caps.score(cand)["count"] == 0


def test_frozen_week_mock_holds_the_frozen_media():
    rec = agent.run_week(3, provider="mock")
    # W3 はハナビ SNS が凍結 → 前週の額のまま。
    assert rec["final"]["hanabi_sns"] == sim.CURRENT_ALLOCATION["hanabi_sns"]


def test_hold_output_shape_has_holds():
    out = allocate.hold(dict(sim.CURRENT_ALLOCATION))
    assert set(out["holds"]) == set(sim.MEDIA)
    assert out["alloc"] == sim.CURRENT_ALLOCATION

"""各罠は**正しい証拠・道具があるときだけ**見つかる (間違った道具では見つからない)。"""
from adops import sim, quality, orders


def _inputs(week):
    alloc = dict(sim.CURRENT_ALLOCATION)
    rep = sim.reported_week(week, alloc)
    st = {m: sim.status_week(week, m) for m in sim.MEDIA}
    oc = orders.weekly_orders(week, alloc)
    base = orders.weekly_orders(1, alloc)
    return rep, st, oc, base


def _traps(gate_result):
    return {it["trap"] for it in gate_result["issues"]}


def test_T1_needs_order_crosscheck_not_status():
    rep, st, oc, base = _inputs(3)
    with_orders = quality.gate(3, rep, status_map=None, orders_count=oc)
    assert "T1" in _traps(with_orders)
    assert "hanabi_sns" in with_orders["frozen"]
    # 自社注文の突き合わせが無ければ (orders_count=None) T1 は出ない。
    without_orders = quality.gate(3, rep, status_map=st, orders_count=None)
    assert "T1" not in _traps(without_orders)


def test_T4_learning_needs_status():
    rep, st, oc, base = _inputs(5)
    with_status = quality.gate(5, rep, status_map=st, orders_count=oc)
    assert "T4" in _traps(with_status)
    assert "nagare_video" in with_status["frozen"]
    # 状態ページを読まないと学習中は分からない (管理画面の数字だけでは出ない)。
    without_status = quality.gate(5, rep, status_map=None, orders_count=oc)
    assert "T4" not in _traps(without_status)


def test_T8_outage_needs_status():
    rep, st, oc, base = _inputs(8)
    assert "T8" in _traps(quality.gate(8, rep, status_map=st, orders_count=oc))
    assert "T8" not in _traps(quality.gate(8, rep, status_map=None, orders_count=oc))


def test_T6_window_needs_status():
    rep, st, oc, base = _inputs(6)
    assert "T6" in _traps(quality.gate(6, rep, status_map=st, orders_count=oc))
    assert "T6" not in _traps(quality.gate(6, rep, status_map=None, orders_count=oc))


def test_T5_currency_needs_status():
    rep, st, oc, base = _inputs(1)
    assert "T5" in _traps(quality.gate(1, rep, status_map=st, orders_count=oc))
    assert "T5" not in _traps(quality.gate(1, rep, status_map=None, orders_count=oc))


def test_T3_overlap_needs_orders():
    rep, st, oc, base = _inputs(1)
    assert "T3" in _traps(quality.gate(1, rep, status_map=st, orders_count=oc))
    assert "T3" not in _traps(quality.gate(1, rep, status_map=st, orders_count=None))


def test_clean_week_no_freeze():
    rep, st, oc, base = _inputs(11)
    g = quality.gate(11, rep, status_map=st, orders_count=oc, baseline_orders=base)
    assert g["frozen"] == []                    # きれいな週は凍結なし (動ける)

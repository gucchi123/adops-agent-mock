"""シミュレーター: 表示と実体のずれ・遅れて効く動画・oracle・暦が真の増分を変えないこと。"""
from adops import sim, measure


def test_brand_high_reported_roas_low_true_incrementality():
    """指名検索は管理画面の ROAS が高いが、真の増分は小さい (credit で水増し)。"""
    alloc = dict(sim.CURRENT_ALLOCATION)
    rep = sim.reported_week(1, alloc)
    assert rep["mitsuba_brand"]["roas"] > rep["nagare_video"]["roas"]   # 表示は指名が上
    # 真の増分 (horizon=4) は動画が指名を上回る。
    brand_true = sim.true_incremental_orders("mitsuba_brand", alloc["mitsuba_brand"])
    video_true = sim.true_incremental_orders("nagare_video", alloc["nagare_video"])
    assert video_true > brand_true


def test_video_delayed_effect():
    """動画は 1 週評価では 1/4 しか出ないが、4 週評価では全部出る (D3 の芯)。"""
    one = sim.true_incremental_orders("nagare_video", 400_000, horizon_weeks=1)
    four = sim.true_incremental_orders("nagare_video", 400_000, horizon_weeks=4)
    assert four > one * 3


def test_oracle_beats_hold():
    b = measure.baselines(1)
    assert b["oracle_revenue"] >= b["hold_revenue"]


def test_w3_double_count_doubles_sns_cv_but_not_orders():
    alloc = dict(sim.CURRENT_ALLOCATION)
    cv_w1 = sim.reported_week(1, alloc)["hanabi_sns"]["cv"]
    cv_w3 = sim.reported_week(3, alloc)["hanabi_sns"]["cv"]
    assert cv_w3 > cv_w1 * 1.8                      # 二重計上で約 2 倍
    # 自社の注文数は横ばい (真の増分は変わらない)。
    assert sim.company_orders(3, alloc) == sim.company_orders(1, alloc)


def test_amime_is_usd_utc():
    st = sim.status_week(1, "amime_retarget")
    assert st["currency"] == "USD" and st["tz_offset"] == 0


def test_calendar_hidden_fields_present():
    assert sim.CALENDAR[3]["traps"] and sim.CALENDAR[1]["traps"] == []

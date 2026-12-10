"""The prediction model (desk/forecast.py): the replay library's curves, the taper, blending, and determinism."""
import math

import pytest

from desk.forecast import (Book, Forecaster, Library, Staff, build_staff, synthetic_fill, _q)

POOL = {"bet_pct": 0.04, "window_cap": 0.16, "daily_stop": 0.15, "brake_drawdown": 0.25, "brake_factor": 0.5, "max_bet": 0}


@pytest.fixture(scope="module")
def fc():
    return Forecaster.load()


def tiny_library():
    caps = [5, 10, 20, 40]
    # one coin, two days, one window a day: fills flatten past $20 and the last dollars lose
    curve = [[5, 0.1], [10, 0.2], [18, 0.3], [20, 0.1]]
    return Library({"caps": caps, "coins": {"SOL": [[86400 + 900, 1, curve], [2 * 86400 + 900, 1, curve], [2 * 86400, 0]]}})


def test_curve_is_straight_between_sizes_and_flat_past_the_last():
    lib = tiny_library()
    assert lib.at(lib_curve := [[5, 0.1], [10, 0.2], [18, 0.3], [20, 0.1]], 2.5) == pytest.approx((2.5, 0.05))
    assert lib.at(lib_curve, 15) == pytest.approx((14, 0.25))
    assert lib.at(lib_curve, 1000) == (20, 0.1)
    assert lib.tape_edge["SOL"] == pytest.approx(0.02)  # the $10 column: 0.2 on 10


def test_blending_leans_on_real_bets_as_they_pile_up():
    lib = tiny_library()
    few = build_staff(lib, ["maker_sol"], {"maker_sol": 3}, {"maker_sol": {"bets": 30, "spent": 300, "pnl": -30}})[0]
    many = build_staff(lib, ["maker_sol"], {"maker_sol": 3}, {"maker_sol": {"bets": 3000, "spent": 30000, "pnl": -3000}})[0]
    assert few.edge > 0.005 and many.edge < -0.05  # 30 real bets barely move the tape's +2c; 3,000 at -10c win
    assert few.edge_sd > many.edge_sd > 0
    assert build_staff(lib, ["nobody"], {}, {}) == []


def test_synthetic_bets_fill_less_and_earn_less_as_they_grow():
    small, big = synthetic_fill("hourly_btc", 10), synthetic_fill("hourly_btc", 5000)
    assert small[0] / 10 > big[0] / 5000 and small[1] > big[1]


def real_like_book(equity=750.0, others=0.0):
    lib = Forecaster.load().lib
    staff = [Staff(key=k, level=3, edge=lib.tape_edge[c], edge_sd=0.005, tape_edge=lib.tape_edge[c])
             for k, c in [("maker_sol", "SOL"), ("maker_xrp", "XRP"), ("maker_doge", "DOGE"), ("maker_eth", "ETH")]]
    return Book(name="t", equity=equity, settings=dict(POOL), staff=staff, others=others)


def test_growth_tapers_as_the_pool_grows(fc):
    eng = fc.engine(real_like_book(), [300, 3000, 30000, 300000], samples=1)
    pct = [r["pct_day"] for r in eng]
    assert pct[0] > pct[1] > pct[2] > pct[3]
    assert eng[0]["pct_day"] > 0.01  # a small pool earns a few % a day on the tape
    # friends' money in the same markets: the same pool earns less a day
    shared = fc.engine(real_like_book(others=30000), [3000], samples=1)[0]
    assert shared["profit_day"] < eng[1]["profit_day"]


def test_futures_are_repeatable_and_ordered(fc):
    b = real_like_book()
    a1, a2 = fc.paths(b, n=6, days=10, seed=5), fc.paths(b, n=6, days=10, seed=5)
    assert a1["lines"] == a2["lines"]
    out = fc.run(b, n=12, deposits=(0, 500))
    last = out["fan"][-1]
    assert last["p10"] <= last["p50"] <= last["p90"]
    assert out["what_if"][1]["deposit"] == 500
    assert out["check"] is None  # no season history in a test book
    assert out["tested_pool"] == pytest.approx(60 / (0.04 * 2), rel=0.01)


def test_quantile():
    assert _q([1, 2, 3, 4, 5], 0.5) == 3 and _q([], 0.5) == 0 and math.isclose(_q([0, 10], 0.25), 2.5)


def test_training_bets_count_half():
    lib = tiny_library()
    rec = {"maker_sol": {"bets": 300, "spent": 3000, "pnl": 0}}
    alone = build_staff(lib, ["maker_sol"], {}, rec)[0]
    paper = build_staff(lib, ["maker_sol"], {}, rec, {"maker_sol": {"bets": 600, "spent": 6000, "pnl": 300}})[0]
    # tape +2c x300, real 0c x300, paper +5c x600 at half weight (=300): (6 + 0 + 15) / 900 = 2.33c
    assert alone.edge == pytest.approx(0.01) and paper.edge == pytest.approx(0.0233, abs=1e-4)
    assert paper.edge_sd < alone.edge_sd and paper.paper_bets == 600


def test_prediction_log_keeps_one_line_a_day():
    from desk.forecast import prediction_log
    fan = [{"day": d, "p10": 1, "p25": 2, "p50": 3, "p75": 4, "p90": 5} for d in range(0, 31)]
    a = prediction_log(None, {"at": "2026-11-17T11:20:00", "start": 750, "fan": fan})
    b = prediction_log({"log": a}, {"at": "2026-11-17T12:00:00", "start": 760, "fan": fan})
    c = prediction_log({"log": b}, {"at": "2026-11-18T11:20:00", "start": 800, "fan": fan})
    assert len(b) == 1 and b[0]["start"] == 760 and len(c) == 2 and c[1]["d30"] == [1, 3, 5]


def test_caps_sit_where_bigger_bids_stop_paying():
    lib = tiny_library()  # profit 0.3 at $20, 0.1 at $40: the best bid is $20
    fc = Forecaster(lib)
    s = Staff(key="maker_sol", level=3, edge=lib.tape_edge["SOL"], edge_sd=0.0, tape_edge=lib.tape_edge["SOL"])
    book = Book(name="t", equity=500, settings=dict(POOL), staff=[s], tested=5.0)
    cap = fc.caps(book)["maker_sol"]
    assert 15 <= cap <= 25


def test_hazel_uses_her_replay_library_when_there_is_one():
    """11-19: Hazel's hourly ladder is replayed from Kalshi's trades (BTCD); the assumed limits are only a fallback."""
    lib = tiny_library()
    assumed = build_staff(lib, ["hourly_btc"], {"hourly_btc": 2}, {})[0]
    assert assumed.tape_edge is None and assumed.edge == pytest.approx(0.006)
    curve = [[5, 0.05], [10, 0.1], [20, 0.15], [40, 0.1]]
    lib = Library({"caps": [5, 10, 20, 40], "coins": {
        "SOL": [[86400 + 900, 1, [[5, 0.1], [10, 0.2], [18, 0.3], [20, 0.1]]]],
        "BTCD": [[86400 + 3600, 1, curve], [5 * 86400 + 3600, 1, curve]]}})
    assert lib.all_days == [1]  # futures are drawn on the coins' days, not the hourly tape's
    h = build_staff(lib, ["hourly_btc"], {"hourly_btc": 2}, {"hourly_btc": {"bets": 5, "spent": 50, "pnl": 0.5,
                                                                         "home_bets": 5, "home_days": 3}})[0]
    assert h.tape_edge == pytest.approx(0.01) and h.keep == 1.0
    assert "hourly_btc" in Forecaster(lib).caps(Book("x", 1000, POOL, [h], tested=5))


def test_a_slump_today_starts_every_future_with_the_brake_on():
    """11-19: the office 38% under its high has its bets halved live; the model's futures must start that way too."""
    lib = tiny_library()
    staff = build_staff(lib, ["maker_sol"], {"maker_sol": 1}, {})
    fresh = Book("x", 100, POOL, staff)  # $4 bets, where the tiny library's curve still pays per dollar
    slump = Book("x", 100, POOL, staff, peak=160)
    fc = Forecaster(lib)
    a = fc.paths(fresh, n=20, days=3, seed=1)["lines"]
    b = fc.paths(slump, n=20, days=3, seed=1)["lines"]
    gain = lambda lines: sum(l[-1] - l[0] for l in lines)
    assert 0 < gain(b) < gain(a)  # the same futures, half-size bets while under the high


def test_a_long_bench_leaves_the_futures_but_a_short_one_stays():
    """12-06: benched staff stay pool members but don't bet; a bench past a month is left out of the model."""
    from datetime import datetime, timedelta, timezone

    from desk import hr
    from desk.forecast import book_from
    from desk.paper.ledger import Ledger

    led = Ledger(":memory:")
    led.set_status("live", {"pool": {"equity": 1000.0, "members": ["maker_sol", "maker_doge", "hourly_btc"]}})
    soon = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    for key, status, until in (("maker_sol", "active", None), ("maker_doge", "suspended", "9999-12-31T00:00:00+00:00"),
                               ("hourly_btc", "suspended", soon)):
        led.upsert_employee(hr.EmployeeRecord(key=key, level=3, status=status, suspended_until=until).to_row())
    book = book_from(led, [led], tiny_library(), "real")
    assert sorted(s.key for s in book.staff) == ["hourly_btc", "maker_sol"]


def test_hazels_record_keeps_only_the_bets_her_guard_allows():
    """12-10: a bet placed while bitcoin was sliding 3% leaves her record, a calm one stays; no prices: unchanged."""
    from datetime import datetime, timedelta, timezone

    from desk.forecast import guarded_hazel
    from desk.kalshi.models import Side
    from desk.paper.ledger import Ledger

    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    calm, wild = now - timedelta(days=2), now - timedelta(days=1)
    px = {}
    for i in range(-400, 1):
        px[int((calm + timedelta(minutes=i)).timestamp())] = 100.0 * (1.0001 if i % 2 else 1.0)  # ~0.08%/h
        px[int((wild + timedelta(minutes=i)).timestamp())] = 100.0 * (1 - 0.03 * max(0, i + 240) / 240)  # -3% in 4 h
    led = Ledger(":memory:")
    for ticker, at, pnl in (("KXBTCD-A-T1", calm, 0.4), ("KXBTCD-B-T1", wild, -9.6)):
        led.record_fill("hourly_btc", ticker, Side.YES, 10, 0.96, 0.0, ts=at.isoformat())
        led.record_settlement("hourly_btc", ticker, 1.0, pnl, ts=(at + timedelta(minutes=20)).isoformat())
    record = {"hourly_btc": {"bets": 2, "spent": 19.2, "pnl": -9.2, "first": calm.isoformat(), "home_bets": 2,
                             "home_days": 3.0}}
    out = guarded_hazel(record, [led], prices=lambda a, b: px)["hourly_btc"]
    assert (out["bets"], round(out["pnl"], 2), out["guarded_from"]) == (1, 0.4, 2)

    def broken(a, b):
        raise RuntimeError("down")

    assert guarded_hazel(record, [led], prices=broken) is record

"""Skill-or-luck confidence and the slippage cushion."""

import pytest

from desk.paper.accuracy import Bet
from desk.paper.evidence import evidence, evidence_from_sums


def bets(outcomes, price=0.5, fee=0.0, count=10, strategy="s"):
    return [Bet(strategy, f"T{i}", "yes", price, fee, count, None, o) for i, o in enumerate(outcomes)]


def test_few_bets_is_too_early_even_if_all_won():
    e = evidence(bets([1.0] * 10), "s")
    assert e.verdict_key == "too_early"
    assert e.bets == 10


def test_coin_flips_look_like_luck():
    e = evidence(bets([1.0, 0.0] * 50), "s")  # won exactly half at 50c: zero edge
    assert e.confidence == pytest.approx(0.5)
    assert e.verdict_key == "luck"


def test_consistent_edge_is_strong_evidence():
    # 60% win rate at 50c over 300 bets: +10c a contract
    e = evidence(bets(([1.0] * 3 + [0.0] * 2) * 60), "s")
    assert e.edge == pytest.approx(0.10)
    assert e.confidence > 0.99 and e.confidence_1c > 0.99
    assert e.verdict_key == "strong"
    assert e.pnl == pytest.approx(300 * 10 * 0.10)
    assert e.pnl_1c == pytest.approx(e.pnl - 0.01 * 3000)


def test_thin_edge_is_flagged_fragile():
    # Favorites at 95c that win 96% of the time over many bets: +1c edge, very consistent
    e = evidence(bets(([1.0] * 24 + [0.0]) * 400, price=0.95), "s")
    assert e.edge == pytest.approx(0.01)
    assert e.confidence > 0.95
    assert e.confidence_1c < 0.8
    assert e.verdict_key == "fragile"


def test_reliable_loser():
    e = evidence(bets(([1.0] * 2 + [0.0] * 3) * 60), "s")
    assert e.verdict_key == "losing"


def test_bets_needed_estimate():
    # +2c a contract, and luck alone could move that by 4c: (1.645 x 4 / 2)^2 = 10.8 times as many bets
    e = evidence_from_sums("s", bets=100, moments=50, contracts=300, pnl=6, seen=0.0, fair=(0.04 * 300) ** 2)
    assert e.se == pytest.approx(0.04)
    assert e.bets_needed == pytest.approx(100 * (1.645 * 2) ** 2, rel=0.01)


def test_ledger_evidence_report_matches_bets():
    from desk.kalshi.models import Side
    from desk.paper.accuracy import evidence_report
    from desk.paper.ledger import Ledger

    led = Ledger(":memory:")
    for i in range(40):
        t = f"T{i}"
        led.record_fill("s", t, Side.YES, 10, 0.5, 0.0)
        led.record_settlement("s", t, 1.0 if i % 5 < 3 else 0.0, 0)
    (e,) = evidence_report(led, ["s"])
    assert e.bets == 40 and e.edge == pytest.approx(0.10)


def bet(moment, outcome, count=10.0, price=0.96, strike=0):
    return Bet("s", f"KXBTCD-{moment}-T{strike}", "yes", price, 0.0, count, None, outcome)


def test_big_losses_outweigh_many_small_wins():
    # 2026-12-26, Hourly Hazel: hundreds of small wins, a few big losses. Down overall, so never "skill"
    small = [bet(f"A{i}", 1.0, count=5) for i in range(400)]
    big = [bet(f"B{i}", 0.0 if i < 5 else 1.0, count=250) for i in range(60)]
    e = evidence(small + big, "s")
    assert e.pnl < 0 and e.confidence < 0.5


def test_bets_closing_together_are_one_piece_of_evidence():
    alone = [bet(f"M{i}", 0.0 if i % 40 == 0 else 1.0) for i in range(400)]
    # the same bets and results, but ten strikes an hour that win and lose together
    hours = [bet(f"M{i}", 0.0 if i % 40 == 0 else 1.0, strike=j) for i in range(40) for j in range(10)]
    a, h = evidence(alone, "s"), evidence(hours, "s")
    assert a.edge == pytest.approx(h.edge) and (a.moments, h.moments) == (400, 40)
    assert h.se > 2.5 * a.se and h.confidence < a.confidence


def test_no_losses_yet_is_not_certainty():
    e = evidence([bet(f"M{i}", 1.0, price=0.975) for i in range(60)], "s")
    assert 0.5 < e.confidence < 0.95 and e.verdict_key != "strong"

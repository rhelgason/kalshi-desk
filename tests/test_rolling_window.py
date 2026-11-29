"""11-29: Training's rolling window keeps every balance exact; value snapshots thin in tiers."""
from datetime import datetime, timedelta, timezone

from desk.kalshi.models import Side
from desk.paper.ledger import Ledger


def ago(days, hours=0):
    return (datetime.now(timezone.utc) - timedelta(days=days, hours=hours)).isoformat()


def balances(led):
    accts = led.load_accounts(100.0, ["a", "b"])
    return {k: (round(v.cash, 6), {t: (p.yes, p.no) for t, p in v.positions.items()}) for k, v in accts.items()}


def test_roll_window_keeps_balances(tmp_path):
    led = Ledger(str(tmp_path / "t.db"))
    led.ensure_account("a", 100.0)
    led.ensure_account("b", 100.0)
    # old, finished: a wins one, loses one; b holds both sides (netted) then settles
    led.record_fill("a", "OLD1", Side.YES, 10, 0.95, 0.01, ts=ago(40))
    led.record_settlement("a", "OLD1", 1.0, 0.49, ts=ago(40, -1))
    led.record_fill("a", "OLD2", Side.NO, 5, 0.9, 0.0, ts=ago(39))
    led.record_settlement("a", "OLD2", 1.0, -4.5, ts=ago(39, -1))
    led.record_fill("b", "OLD3", Side.YES, 4, 0.6, 0.02, ts=ago(38))
    led.record_fill("b", "OLD3", Side.NO, 3, 0.45, 0.0, ts=ago(38))
    led.record_settlement("b", "OLD3", 0.0, -1.0, ts=ago(37))
    led.record_transfer("b", 25.0, "bonus", ts=ago(36))
    # bet long ago on a market that finished recently: stays
    led.record_fill("a", "SLOW", Side.YES, 2, 0.97, 0.0, ts=ago(35))
    led.record_settlement("a", "SLOW", 1.0, 0.06, ts=ago(2))
    # still open
    led.record_fill("b", "OPEN", Side.NO, 7, 0.93, 0.0, ts=ago(1))
    led.record_equity("a", 100, 100, ts=ago(45))
    led.record_equity("a", 100, 100, ts=ago(1))
    before = balances(led)
    folded = led.roll_window(30)
    assert set(folded) == {"a", "b"}
    assert balances(led) == before
    assert {r["ticker"] for r in led._rows("SELECT ticker FROM fills")} == {"SLOW", "OPEN"}
    assert len(led._rows("SELECT id FROM transfers")) == 0
    assert len(led._rows("SELECT id FROM equity")) == 1
    assert led.roll_window(30) == {}  # nothing more to fold
    assert balances(led) == before


def test_equity_tiers(tmp_path):
    led = Ledger(str(tmp_path / "t.db"))
    now = datetime.now(timezone.utc)
    for h in range(0, 24 * 400, 1):  # an hourly row for 400 days, 3 rows an hour for the last 5 days
        t = now - timedelta(hours=h)
        led.record_equity("a", 1, 1, ts=t.isoformat())
        if h < 24 * 5:
            led.record_equity("a", 1, 1, ts=(t - timedelta(minutes=20)).isoformat())
            led.record_equity("a", 1, 1, ts=(t - timedelta(minutes=40)).isoformat())
    led.prune_logs(force=True)
    ts = [datetime.fromisoformat(r["ts"]) for r in led._rows("SELECT ts FROM equity ORDER BY ts")]
    age = lambda t: (now - t).total_seconds() / 86400
    recent = [t for t in ts if age(t) < 2.9]
    assert len(recent) >= 3 * 24 * 2.8  # every snapshot for 3 days
    mid = [t for t in ts if 4 < age(t) < 29]
    assert 24 * 24 <= len(mid) <= 25 * 24 + 2  # hourly to a month
    month6 = [t for t in ts if 32 < age(t) < 178]
    assert 140 <= len(month6) <= 150  # daily to 6 months
    old = [t for t in ts if age(t) > 185]
    assert 28 <= len(old) <= 33  # weekly after (~215 days), plus the season's first

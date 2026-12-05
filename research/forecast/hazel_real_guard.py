"""
12-05: Hourly Hazel's REAL bets, split by what bitcoin was doing when each was placed (companion to hazel_guard.py,
which tests the same guards on Kalshi's trade tape). The question: would a guard have skipped the real bets that lost?

Every family book's settled Hazel bets (fills joined to settlements per ticker), each tagged at its first fill with
bitcoin's moves and volatility from Coinbase 1-minute closes (fetched here for the span), the strike and minutes left
read from the ticker (KXBTCD-26DEC0402-T50999.99: closes 02:00 New York time, strike 50,999.99). For each guard: the
real bets it keeps and the ones it skips, dollars, profit and profit per $1, and the same for the owner's book alone.

Run where DATABASE_URL reaches the database (the server, or a machine with .env):
    python research/forecast/hazel_real_guard.py [DAYS]  > /home/desk/hazel_real_guard.txt
"""
import json, math, os, sys, time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, os.path.dirname(__file__))
from desk import forecast as F  # noqa: E402
from desk.paper.ledger import Ledger  # noqa: E402
import hazel_guard as H  # noqa: E402

NY = ZoneInfo("America/New_York")
MON = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}


def parse(ticker):
    _, ev, k = ticker.split("-")
    yy, mon, dd, hh = int(ev[:2]), MON[ev[2:5]], int(ev[5:7]), int(ev[7:9])
    close = datetime(2000 + yy, mon, dd, hh, tzinfo=NY).timestamp()
    return int(close), float(k[1:])


class Minutes:
    """Coinbase 1-minute closes; get(s) = the close of the last minute that has finished by s."""

    def __init__(self, t0, t1):
        self.px, c, t = {}, httpx.Client(timeout=30), t0 - t0 % 60
        while t < t1:
            for _ in range(5):
                r = c.get("https://api.exchange.coinbase.com/products/BTC-USD/candles",
                          params={"granularity": 60, "start": t, "end": min(t + 300 * 60, t1)})
                if r.status_code == 200:
                    break
                time.sleep(2)
            for row in r.json():
                self.px[int(row[0])] = float(row[4])
            t += 300 * 60
            time.sleep(0.15)

    def get(self, s):
        m = s - s % 60 - 60
        for back in range(0, 600, 60):  # a quiet minute has no candle: take the one before
            if m - back in self.px:
                return self.px[m - back]
        return None


def bets(led, since):
    return led._rows(
        "SELECT f.ticker, f.first, f.spent, f.cnt, f.avgp, s.pnl FROM settlements s JOIN (SELECT ticker, MIN(ts) AS first,"
        " SUM(count * price + fee) AS spent, SUM(count) AS cnt, SUM(count * price) / SUM(count) AS avgp FROM fills"
        " WHERE strategy = 'hourly_btc' AND ts >= ? GROUP BY ticker) f ON f.ticker = s.ticker"
        " WHERE s.strategy = 'hourly_btc' AND s.ts >= ?", (since, since))


def main(days):
    url = os.environ["DATABASE_URL"]
    schemas = F.family_schemas(url)
    since = datetime.fromtimestamp(time.time() - days * 86400, timezone.utc).isoformat()
    rows = []
    for s in schemas:
        for r in bets(Ledger(url, s, shared=True), since):
            close, strike = parse(r["ticker"])
            at = int(datetime.fromisoformat(str(r["first"]).replace("Z", "+00:00")).timestamp())
            rows.append(dict(book=s, ticker=r["ticker"], close=close, strike=strike, at=at, spent=float(r["spent"]),
                             pnl=float(r["pnl"]), price=float(r["avgp"])))
    if not rows:
        print("no settled Hazel bets"); return
    print(f"{len(rows)} settled real Hazel bets in {len(schemas)} books since {since[:10]}", flush=True)
    v = Minutes(min(r["at"] for r in rows) - 2 * 86400, max(r["at"] for r in rows) + 60)
    feat = H.Feat(v)
    looks = []
    for r in rows:
        f = feat.at(r["at"])
        sd4, spot = f["v4h"], f["spot"]
        side = "yes" if spot and spot >= r["strike"] else "no"  # a 92c+ favourite is the side the coin is on
        odds = z = None
        if sd4 and spot:
            sd = sd4 * math.sqrt(max(r["close"] - r["at"] - 60, 0) + 60 * (61 * 121) / 6 / 3600)
            fy = H.Phi(math.log(spot / r["strike"]) / max(sd, 1e-9))
            odds = fy if side == "yes" else 1 - fy
            z = abs(math.log(spot / r["strike"])) / (sd4 * math.sqrt(max(r["close"] - r["at"], 60)))
        looks.append({**r, **f, "odds": odds, "z": z, "left": r["close"] - r["at"]})
    owner = schemas[0]
    print(f"\n{'guard':40s} {'kept: bets':>10s} {'$ in':>9s} {'profit':>8s} {'c/$1':>6s} | {'skipped: bets':>13s}"
          f" {'$ in':>9s} {'profit':>8s} {'c/$1':>6s} | owner kept c/$1, skipped c/$1")
    for name, ok in H.guards():
        k = [l for l in looks if ok(l)]; s_ = [l for l in looks if not ok(l)]
        sm = lambda xs, key: sum(x[key] for x in xs)
        cpd = lambda xs: 100 * sm(xs, "pnl") / sm(xs, "spent") if sm(xs, "spent") else float("nan")
        ko = [l for l in k if l["book"] == owner]; so = [l for l in s_ if l["book"] == owner]
        print(f"{name:40s} {len(k):10d} {sm(k, 'spent'):9,.0f} {sm(k, 'pnl'):+8,.0f} {cpd(k):+6.2f} | {len(s_):13d}"
              f" {sm(s_, 'spent'):9,.0f} {sm(s_, 'pnl'):+8,.0f} {cpd(s_):+6.2f} | {cpd(ko):+6.2f}, {cpd(so):+6.2f}")
    by = {}
    for l in looks:
        d = datetime.fromtimestamp(l["close"] - 1, NY).date()
        by.setdefault(d, [0, 0.0, 0.0]); by[d][0] += 1; by[d][1] += l["spent"]; by[d][2] += l["pnl"]
    print("\nby day (all books): bets, $ in, profit")
    for d in sorted(by):
        print(f"  {d}  {by[d][0]:5d} {by[d][1]:10,.0f} {by[d][2]:+9,.0f}")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 60)

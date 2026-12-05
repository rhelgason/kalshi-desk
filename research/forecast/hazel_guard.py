"""
12-05: can Hourly Hazel keep her winnings and lose less on bitcoin's crash nights? (owner: "tune her rather than bench her")

Her live rule (desk/strategies/other_markets.py HourlyHazel: a look every 2 minutes, 2-29 minutes before the hour, the
favourite at 92-99.5c, one tick over the side's best bid, 110 s bids, no coin check) replayed on Kalshi's trade tape of
bitcoin's hourly ladder (KXBTCD), the same fills as the replay library (research/forecast/library.py: trades below our
bid fill us, QUEUE share of trades at our price). One bid at a time per strike, and a strike is done once a bid fills
(live: an open position makes the ticker busy).

Each look also records what bitcoin was doing just before it (Binance 1 s closes, Coinbase 1-minute closes where Binance
hasn't published yet): moves over 15 min / 1 h / 4 h / 24 h, the realised volatility over 1 h / 4 h / 24 h, the biggest
hourly move of the last 6 / 12 / 24 h, and the coin check's odds (spot vs strike with 4 h vol, as Sadie's coin team
uses). Filters (guards) are then tried on the same looks: a guard that rejects a look lets the next look bid instead,
exactly as live.

    CB=cb1m.json python research/forecast/hazel_guard.py data/tape_hz data/tape_hz2   # writes data/hazel_looks.pkl, then the report
    python research/forecast/hazel_guard.py --report             # report from the saved looks
"""
import bisect, gzip, json, math, os, pickle, sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(__file__))
from library import Binance  # noqa: E402

A, B, LO, HI, QUEUE, LAT, TTL = 120, 1740, 0.92, 0.995, 0.3, 1.0, 110
SIZES = [10, 50, 150, 400]
tick = lambda p: 0.001 if p >= 0.9 or p <= 0.1 else 0.01
Phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
LOOKS = "data/hazel_looks.pkl"


class Price:
    """Binance 1 s closes, then Coinbase 1-minute closes (scratch cb1m.json) for days Binance hasn't posted."""

    def __init__(self, cb_path=None):
        self.b = Binance("BTC")
        self.cb = {}
        if cb_path and os.path.exists(cb_path):
            self.cb = {int(k): v for k, v in json.load(open(cb_path)).items()}
        self.cbk = sorted(self.cb)
        # Binance's last real second: the forward-fill keeps repeating the last close after it
        px = self.b.px
        last = len(px) - 1
        while last > 0 and px[last] == px[last - 1]:
            last -= 1
        self.b_last = self.b.t0 + last

    def get(self, s):
        if s <= self.b_last:
            return self.b.get(s)
        if not self.cbk:
            return None
        i = bisect.bisect_right(self.cbk, s - 60) - 1  # the minute candle that has closed by s
        return self.cb[self.cbk[i]] if i >= 0 else None


def rv(v, at, secs):
    """Realised per-second volatility from 1-minute log returns over the last secs."""
    c = [v.get(s) for s in range(at - secs, at, 60)]
    if None in c or len(c) < 3:
        return None
    r = [math.log(b / a) for a, b in zip(c, c[1:])]
    return max((sum(x * x for x in r) / len(r)) ** 0.5 / math.sqrt(60), 1e-7)


def mv(v, at, secs):
    a, b = v.get(at - secs), v.get(at - 1)
    return math.log(b / a) if a and b else None


def max_hour_move(v, at, hours):
    """The biggest absolute 1-hour move (on 10-minute steps) over the last `hours`."""
    best = 0.0
    for e in range(at - hours * 3600 + 3600, at + 1, 600):
        a, b = v.get(e - 3600), v.get(e - 1)
        if a and b:
            best = max(best, abs(math.log(b / a)))
    return best


class Feat:
    """Per-moment features are shared by every strike looking at the same second: cache by `at`."""

    def __init__(self, v):
        self.v, self.cache = v, {}

    def at(self, at):
        f = self.cache.get(at)
        if f is None:
            v = self.v
            f = self.cache[at] = dict(
                spot=v.get(at - 1), m15=mv(v, at, 900), m1h=mv(v, at, 3600), m4h=mv(v, at, 14400), m24h=mv(v, at, 86400),
                v1h=rv(v, at, 3600), v4h=rv(v, at, 14400), v24h=rv(v, at, 86400),
                mx6=max_hour_move(v, at, 6), mx12=max_hour_move(v, at, 12), mx24=max_hour_move(v, at, 24))
        return f


def replay(m, feat):
    """Every look Hazel would make on this strike, each with what a bid there would fill (fills list) and the moment."""
    close, strike = m["close"], m["strike"]
    t = m["t"]
    best = {"yes": None, "no": None}
    i, looks = 0, []
    first = (close - B) // 120 * 120 + 5
    for at in range(first, close - A, 120):
        if not (A < close - at <= B):
            continue
        while i < len(t) and t[i][0] < at:
            _, yp, n, taker = t[i]
            side, p = (("no", round(1 - yp, 4)) if taker == "yes" else ("yes", yp))
            best[side] = p
            i += 1
        for s_ in ("yes", "no"):
            q = best[s_]
            if q and LO <= q < HI:
                price = round(min(q + tick(q), 0.999), 4)
                # what this bid fills during at+LAT .. at+TTL
                fl = []
                j = i
                while j < len(t) and t[j][0] <= at + TTL:
                    tt, yp, n, taker = t[j]
                    side, p = (("no", round(1 - yp, 4)) if taker == "yes" else ("yes", yp))
                    if tt >= at + LAT and side == s_:
                        qq = n if p < price - 1e-9 else n * QUEUE if abs(p - price) < 1e-9 else 0
                        if qq >= 0.01:
                            fl.append(qq)
                    j += 1
                f = feat.at(at)
                sd4 = f["v4h"]
                odds = None
                if sd4 and f["spot"]:
                    sd = sd4 * math.sqrt(max(close - at - 60, 0) + 60 * (61 * 121) / 6 / 3600)
                    fy = Phi(math.log(f["spot"] / strike) / max(sd, 1e-9))
                    odds = fy if s_ == "yes" else 1 - fy
                z = None
                if sd4 and f["spot"]:
                    z = math.log(f["spot"] / strike) / (sd4 * math.sqrt(close - at)) * (1 if s_ == "yes" else -1)
                looks.append(dict(at=at, side=s_, price=price, qty=sum(fl), odds=odds, z=z, left=close - at))
                break  # the bot bids the first side that is a favourite (only one can be)
    return looks


def build(tape_dirs, cb_path):
    v = Price(cb_path)
    print("binance to", datetime.fromtimestamp(v.b_last, timezone.utc), "coinbase minutes", len(v.cb), flush=True)
    feat = Feat(v)
    strikes, seen = [], set()
    lines = (ln for d in tape_dirs for ln in gzip.open(os.path.join(d, "KXBTCD.jsonl.gz"), "rt"))
    if True:
        for n, line in enumerate(lines):
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if m["ticker"] in seen or m.get("result") not in ("yes", "no") or not m.get("t") or not m.get("strike"):
                continue
            seen.add(m["ticker"])
            if v.get(m["close"] - B - 86400) is None:
                continue  # needs a day of price history before the first look
            looks = replay(m, feat)
            if looks:
                strikes.append(dict(ticker=m["ticker"], close=m["close"], strike=m["strike"], result=m["result"],
                                    looks=[{**lk, **{k: feat.at(lk["at"])[k] for k in feat.at(lk["at"])}} for lk in looks]))
            if n % 2000 == 0:
                print(n, "markets read,", len(strikes), "with looks", flush=True)
    pickle.dump(strikes, open(LOOKS, "wb"))
    return strikes


# ---- guards: (name, function(look) -> True to allow the bid) ----
def guards():
    G = [("as now", lambda l: True)]
    G += [(f"coin check margin {m:+.2f}", (lambda m: lambda l: l["odds"] is not None and l["odds"] >= l["price"] + m)(m))
          for m in (-0.03, -0.02, 0.0, 0.01)]
    for h, key in (("15m", "m15"), ("1h", "m1h"), ("4h", "m4h"), ("24h", "m24h")):
        for x in {"15m": (0.004, 0.006, 0.008), "1h": (0.01, 0.015, 0.02), "4h": (0.015, 0.02, 0.025, 0.03, 0.04),
                  "24h": (0.03, 0.04, 0.05, 0.08)}[h]:
            G.append((f"pause if |btc {h} move| > {100 * x:.1f}%",
                      (lambda key, x: lambda l: l[key] is not None and abs(l[key]) <= x)(key, x)))
    for hrs, key in ((6, "mx6"), (12, "mx12"), (24, "mx24")):
        for x in (0.015, 0.02, 0.03):
            G.append((f"pause {hrs}h after any 1h move > {100 * x:.1f}%",
                      (lambda key, x: lambda l: l[key] <= x)(key, x)))
    # volatility: per-second sd -> hourly %, i.e. sd * 60 (sqrt 3600)
    for key, lab in (("v1h", "1h"), ("v4h", "4h"), ("v24h", "24h")):
        for x in (0.004, 0.005, 0.006, 0.008):
            G.append((f"pause if {lab} vol > {100 * x:.1f}%/h",
                      (lambda key, x: lambda l: l[key] is not None and l[key] * 60 <= x)(key, x)))
    ab = lambda l, k, x: l[k] is not None and abs(l[k]) <= x
    G += [("4h>2% or 15m>0.6%", lambda l: ab(l, "m4h", 0.02) and ab(l, "m15", 0.006)),
          ("4h>2% or 24h>5%", lambda l: ab(l, "m4h", 0.02) and ab(l, "m24h", 0.05)),
          ("4h>2% or 24h>5% or 15m>0.6%", lambda l: ab(l, "m4h", 0.02) and ab(l, "m24h", 0.05) and ab(l, "m15", 0.006)),
          ("4h>2.5% or 15m>0.6%", lambda l: ab(l, "m4h", 0.025) and ab(l, "m15", 0.006)),
          ("24h>3% or 15m>0.6%", lambda l: ab(l, "m24h", 0.03) and ab(l, "m15", 0.006))]
    for zz in (1.5, 2.0, 2.5, 3.0):
        G.append((f"distance >= {zz} sd (4h vol)", (lambda zz: lambda l: l["z"] is not None and l["z"] >= zz)(zz)))
    for p in (0.94, 0.95, 0.96, 0.97):
        G.append((f"price >= {p:.2f}", (lambda p: lambda l: l["price"] >= p)(p)))
    for lo, hi in ((120, 900), (300, 1740), (120, 1200), (600, 1740)):
        G.append((f"{lo // 60}-{hi // 60} min left", (lambda lo, hi: lambda l: lo < l["left"] <= hi)(lo, hi)))
    return G


def outcome(strike, ok, size):
    """The first allowed look whose bid fills: (dollars in, profit). None if she never fills."""
    for l in strike["looks"]:
        if not ok(l):
            continue
        q = min(l["qty"], size / l["price"])
        if q >= 0.01:
            spent = q * l["price"]
            return l, spent, (q if l["side"] == strike["result"] else 0) - spent
    return None


ET = timezone(timedelta(hours=-5))


def report(strikes, size=150, per_hour_cap=None, out=print):
    strikes = sorted(strikes, key=lambda s: s["close"])
    t_split = strikes[len(strikes) // 2]["close"]
    weeks = sorted({(s["close"] - strikes[0]["close"]) // (7 * 86400) for s in strikes})
    out(f"\n=== bid ${size} a strike{'' if not per_hour_cap else f', Hazel at most ${per_hour_cap} an hour'}: "
        f"{len(strikes)} strikes, {datetime.fromtimestamp(strikes[0]['close'], ET):%b %d} - "
        f"{datetime.fromtimestamp(strikes[-1]['close'], ET):%b %d} (ET) ===")
    out(f"{'guard':40s} {'bets':>6s} {'$ in':>9s} {'profit':>9s} {'c/$1':>6s} {'halves':>13s} {'wk up':>6s}"
        f" {'worst hr':>9s} {'worst day':>9s} {'Dec4 2+3am':>11s} {'Dec 4 eve':>9s} {'ex Dec3-4':>9s}")
    rows = []
    for name, ok in guards():
        bets = []
        for s in strikes:
            r = outcome(s, ok, size)
            if r:
                bets.append((s["close"], r[1], r[2]))
        if per_hour_cap:  # bets in an hour share a cap, biggest volume first isn't known: take them in strike order
            by, kept = {}, []
            for c, sp, pr in bets:
                room = per_hour_cap - by.get(c, 0)
                if room <= 0.01:
                    continue
                f = min(1, room / sp)
                by[c] = by.get(c, 0) + sp * f
                kept.append((c, sp * f, pr * f))
            bets = kept
        if not bets:
            continue
        spent = sum(b[1] for b in bets); prof = sum(b[2] for b in bets)
        h = [sum(b[2] for b in bets if (b[0] < t_split) == k) / max(1e-9, sum(b[1] for b in bets if (b[0] < t_split) == k))
             for k in (True, False)]
        hr, day, wk = {}, {}, {}
        for c, sp, pr in bets:
            hr[c] = hr.get(c, 0) + pr
            d = datetime.fromtimestamp(c - 1, ET).date()
            day[d] = day.get(d, 0) + pr
            w = (c - strikes[0]["close"]) // (7 * 86400)
            wk[w] = wk.get(w, 0) + pr
        night = sum(pr for c, sp, pr in bets if datetime(2026, 12, 4, 1, tzinfo=ET).timestamp() < c <= datetime(2026, 12, 4, 3, tzinfo=ET).timestamp())
        eve = sum(pr for c, sp, pr in bets if datetime(2026, 12, 4, 16, tzinfo=ET).timestamp() < c <= datetime(2026, 12, 4, 21, tzinfo=ET).timestamp())
        crash = {datetime(2026, 12, 3).date(), datetime(2026, 12, 4).date()}
        calm = sum(pr for c, sp, pr in bets if datetime.fromtimestamp(c - 1, ET).date() not in crash)
        rows.append((name, len(bets), spent, prof))
        out(f"{name:40s} {len(bets):6d} {spent:9,.0f} {prof:+9,.0f} {100 * prof / spent:+6.2f} "
            f"{100 * h[0]:+6.2f}/{100 * h[1]:+5.2f} {sum(x > 0 for x in wk.values()):>2d}/{len(wk):<2d} "
            f"{min(hr.values()):+9,.0f} {min(day.values()):+9,.0f} {night:+11,.0f} {eve:+9,.0f} {calm:+9,.0f}")
    return rows


CAPS = [5, 10, 20, 40, 80, 160, 320, 640, 1280, 2560, 5120, 10240]


def library(strikes, ok):
    """The model's format (research/forecast/hazel_library.py): per strike, what a bid of each CAPS size fills and
    makes, with only the looks the guard allows. As the library replay does, she keeps bidding a strike she holds."""
    wins = []
    for s in strikes:
        fl = [(l["qty"], l["price"]) for l in s["looks"] if ok(l) and l["qty"] >= 0.01]
        if not fl:
            wins.append([s["close"], 0]); continue
        side = next(l["side"] for l in s["looks"] if ok(l) and l["qty"] >= 0.01)
        fl = [(l["qty"], l["price"]) for l in s["looks"] if ok(l) and l["qty"] >= 0.01 and l["side"] == side]
        won = side == s["result"]
        curve = []
        for c in CAPS:
            spent = got = 0.0
            for q, p in fl:
                take = min(q, (c - spent) / p)
                if take < 0.01:
                    break
                spent += take * p; got += take
            curve.append([round(spent, 2), round((got if won else 0) - spent, 3)])
        wins.append([s["close"], 1, curve, None, None, None])
    return wins


def night(strikes, size=150, out=print):
    """Hour by hour, Dec 4 midnight - 5 am ET and the evening, as now."""
    for c in sorted({s["close"] for s in strikes}):
        d = datetime.fromtimestamp(c, ET)
        if d.date() != datetime(2026, 12, 4).date():
            continue
        bets = [r for s in strikes if s["close"] == c for r in [outcome(s, lambda l: True, size)] if r]
        lost = [r for r in bets if r[2] < 0]
        out(f"  {d:%H:%M} ET close: {len(bets):3d} bets ${sum(r[1] for r in bets):7,.0f} in, {sum(r[2] for r in bets):+7,.0f};"
            f" {len(lost)} lost (${-sum(r[2] for r in lost):,.0f})")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--report"]:
        S = pickle.load(open(LOOKS, "rb"))
    else:
        cb = os.environ.get("CB")  # Coinbase 1-minute closes for days Binance hasn't posted
        S = build(sys.argv[1:], cb)
    for size in (int(x) for x in os.environ.get("SIZES", "150").split(",")):
        report(S, size)
    if os.environ.get("LIBS"):  # the model's libraries for these guards (hazel_guard_model.py on the server)
        G = dict(guards())
        names = ["as now"] + [n for n in os.environ["LIBS"].split(";") if n]
        out = {n: library(S, G[n]) for n in names}
        with gzip.open(os.path.join(os.path.dirname(__file__), "hazel_guard_libs.json.gz"), "wt") as f:
            json.dump(out, f, separators=(",", ":"))
        print("libraries:", ", ".join(names))
    if os.environ.get("NIGHT"):
        night(S)

"""
12-05: the prediction model on Hourly Hazel with a bitcoin guard (research/forecast/hazel_guard.py) vs as now vs benched,
on the owner's real office, the same futures (seeds) for every setup.

What changes per setup:
  * her replay library (the model's "BTCD" coin): rebuilt from the Sep-Dec trade tape with only the looks the guard
    allows (research/forecast/hazel_guard_libs.json.gz, made by hazel_guard.py --libs; includes the Dec 3-4 crash);
  * her edge: that guarded tape blended with only the REAL bets the guard would have kept (last 30 days, every family
    book, as the nightly model's real_record; tagged by hazel_real_guard.py's way);
  * her fill rate is calibrated once (unguarded) and kept, since the guard can't change how her bids fill.

Run on the server (needs DATABASE_URL):
    python research/forecast/hazel_guard_model.py > /home/desk/hazel_guard_model.txt
"""
import copy, gzip, json, math, os, sys, time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, os.path.dirname(__file__))
from desk import forecast as F  # noqa: E402
from desk.paper.ledger import Ledger  # noqa: E402
import hazel_guard as H  # noqa: E402
import hazel_real_guard as R  # noqa: E402

N, SEEDS = int(os.environ.get("N", "500")), (7, 8)
LIBS = Path(__file__).with_name("hazel_guard_libs.json.gz")


def real_looks(url, schemas, days=30):
    since = datetime.fromtimestamp(time.time() - days * 86400, timezone.utc).isoformat()
    rows = []
    for s in schemas:
        for r in R.bets(Ledger(url, s, shared=True), since):
            close, strike = R.parse(r["ticker"])
            at = int(datetime.fromisoformat(str(r["first"]).replace("Z", "+00:00")).timestamp())
            rows.append(dict(close=close, strike=strike, at=at, spent=float(r["spent"]), pnl=float(r["pnl"]), price=float(r["avgp"])))
    v = R.Minutes(min(r["at"] for r in rows) - 2 * 86400, max(r["at"] for r in rows) + 60)
    feat = H.Feat(v)
    out = []
    for r in rows:
        f = feat.at(r["at"])
        sd4, spot = f["v4h"], f["spot"]
        odds = z = None
        if sd4 and spot:
            side = "yes" if spot >= r["strike"] else "no"
            sd = sd4 * math.sqrt(max(r["close"] - r["at"] - 60, 0) + 60 * (61 * 121) / 6 / 3600)
            fy = H.Phi(math.log(spot / r["strike"]) / max(sd, 1e-9))
            odds = fy if side == "yes" else 1 - fy
            z = abs(math.log(spot / r["strike"])) / (sd4 * math.sqrt(max(r["close"] - r["at"], 60)))
        out.append({**r, **f, "odds": odds, "z": z, "left": r["close"] - r["at"]})
    return out


def main():
    url = os.environ["DATABASE_URL"]
    schemas = F.family_schemas(url)
    leds = [Ledger(url, s, shared=True) for s in schemas]
    paper = F.real_record([Ledger(url, "public", shared=True)])
    fc = F.Forecaster.load()
    with gzip.open(F.LIBRARY, "rt") as fh:
        base = json.load(fh)
    libs = json.load(gzip.open(LIBS, "rt"))
    guards = dict(H.guards())
    real = real_looks(url, schemas)
    print(f"{len(real)} real Hazel bets in the last 30 days (family): ${sum(r['spent'] for r in real):,.0f} in,"
          f" {sum(r['pnl'] for r in real):+,.0f}", flush=True)

    book0 = F.book_from(leds[0], leds, fc.lib, "real", paper)
    F.calibrate_fills(fc, book0, F.real_fill_rates(leds[0]))
    fill = next(s.fill for s in book0.staff if s.key == "hourly_btc")
    print(f"start ${book0.equity:,.0f}, family others ${book0.others:,.0f}; Hazel fill {fill:.2f}", flush=True)

    setups = [("old library, as now (this morning's run)", fc, book0)]
    for name, wins in libs.items():
        lib = F.Library({**base, "coins": {**base["coins"], "BTCD": wins}})
        f2 = F.Forecaster(lib)
        b = copy.deepcopy(book0)
        h = next(s for s in b.staff if s.key == "hourly_btc")
        ok = guards[name]
        kept = [r for r in real if ok(r)]
        n = len(kept); spent = sum(r["spent"] for r in kept); pnl = sum(r["pnl"] for r in kept)
        tape = lib.tape_edge["BTCD"]
        w = F.PRIOR_BETS + n
        h.tape_edge = tape
        h.real_bets, h.real_edge = n, (pnl / spent if spent else None)
        h.edge = (F.PRIOR_BETS * tape + n * (pnl / spent if spent else 0)) / w
        h.edge_sd = math.hypot(F.BET_SD / math.sqrt(w), F.REGIME_SD)
        h.fill = fill
        print(f"{name:32s} tape {100 * tape:+.2f}c ({lib.tape_rate['BTCD']:.0f} strikes a day), real kept {n} bets"
              f" {100 * (h.real_edge or 0):+.2f}c, blended {100 * h.edge:+.2f}c", flush=True)
        setups.append((name, f2, b))
    b = copy.deepcopy(book0)
    b.staff = [s for s in b.staff if s.key != "hourly_btc"]
    setups.append(("benched", fc, b))

    q = lambda col, p: sorted(col)[int(p * (len(col) - 1))]
    print()
    for name, f2, b in setups:
        t = time.time()
        ends = {30: [], 90: [], 180: []}
        worst = []
        for seed in SEEDS:
            res = f2.paths(b, n=N, seed=seed)
            for d in ends:
                ends[d] += [l[d] for l in res["lines"]]
            worst += res["worst"]
        print(f"{name:40s}", "  ".join(f"{d}d p10 ${q(ends[d], .1):,.0f} p50 ${q(ends[d], .5):,.0f} p90 ${q(ends[d], .9):,.0f}"
                                       for d in ends),
              f"  worst day p10 {100 * q(worst, .1):.1f}%  ({time.time() - t:.0f}s)", flush=True)


if __name__ == "__main__":
    main()

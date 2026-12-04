"""12-04: Hourly Hazel (hourly_btc) after the night of Dec 3-4 (family -$2,970 on bitcoin's 2 and 3 am ET hourly closes;
owner halted by the 20% daily-loss stop). Her real record is now about zero per $1 over ~7,000 bets (model nightly:
real -0.17c, blended -0.13c), where on 11-19 the tape's +0.7c carried her. The prediction model on the owner's real
office: Hazel as now (Senior) / Intern / benched / capped at $100 or $300 family per bid, 500 futures x 2 seeds,
the same seeds for every setup, fill rates calibrated to real fills as nightly. Run on the server:
    python research/forecast/hazel_check2.py > /home/desk/hazel_check2.txt
"""
import copy, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from desk import forecast as F  # noqa: E402
from desk.paper.ledger import Ledger  # noqa: E402

url = os.environ["DATABASE_URL"]
schemas = F.family_schemas(url)
leds = [Ledger(url, s, shared=True) for s in schemas]
paper = F.real_record([Ledger(url, "public", shared=True)])
fc = F.Forecaster.load()
book = F.book_from(leds[0], leds, fc.lib, "real", paper)
F.calibrate_fills(fc, book, F.real_fill_rates(leds[0]))
h = next(s for s in book.staff if s.key == "hourly_btc")
print(f"start ${book.equity:,.0f}, family others ${book.others:,.0f}; Hazel level {h.level}, blended edge"
      f" {100 * h.edge:+.2f}c per $1 (sd {100 * h.edge_sd:.2f}c; tape {100 * (h.tape_edge or 0):+.2f}c, real"
      f" {100 * (h.real_edge or 0):+.2f}c on {h.real_bets} bets), fill {h.fill:.2f}", flush=True)
setups = []
for name, level, cap in (("as now", None, 0.0), ("Intern", 0, 0.0), ("benched", -1, 0.0),
                         ("cap $100", None, 100.0), ("cap $300", None, 300.0)):
    b = copy.deepcopy(book)
    if level == -1:
        b.staff = [s for s in b.staff if s.key != "hourly_btc"]
    else:
        s = next(s for s in b.staff if s.key == "hourly_btc")
        if level is not None:
            s.level = level
        s.cap = cap
    setups.append((name, b))
q = lambda col, p: sorted(col)[int(p * (len(col) - 1))]
for name, b in setups:
    t = time.time()
    ends = {30: [], 90: [], 180: []}
    worst = []
    for seed in (7, 8):
        res = fc.paths(b, n=500, seed=seed)
        for d in ends:
            ends[d] += [l[d] for l in res["lines"]]
        worst += res["worst"]
    print(f"{name:10s}", "  ".join(f"{d}d p10 ${q(ends[d], .1):,.0f} p50 ${q(ends[d], .5):,.0f} p90 ${q(ends[d], .9):,.0f}" for d in ends),
          f"  worst day p10 {100 * q(worst, .1):.1f}%  ({time.time() - t:.0f}s)", flush=True)

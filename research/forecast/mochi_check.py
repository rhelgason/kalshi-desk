"""12-04: where should 🐕 Mochi the Doge (maker_doge) sit? He was VP in every office and lost -8.6c per $1 across the
family in the week of Nov 30 (season -4.9c per $1 dollar-weighted, but positive per bet: early bets were small and
good, recent big ones lost). The prediction model on the owner's real office, Mochi at VP / Senior / Associate /
Intern / benched, 1,000 futures x 3 seeds, the same seeds for every setup, fill rates calibrated to real fills as
nightly. The model's own weekly reviews still run inside each future. Run on the server:
    python research/forecast/mochi_check.py > /home/desk/mochi_check.txt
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
fills = F.calibrate_fills(fc, book, F.real_fill_rates(leds[0]))
for s in book.staff:
    if s.key in fills:
        s.fill = fills[s.key]["fill"]
m = next(s for s in book.staff if s.key == "maker_doge")
print(f"start ${book.equity:,.0f}, family others ${book.others:,.0f}; Mochi level {m.level}, blended edge"
      f" {100 * m.edge:+.2f}c per $1 (sd {100 * m.edge_sd:.2f}c; tape {100 * (m.tape_edge or 0):+.2f}c, real"
      f" {100 * (m.real_edge or 0):+.2f}c on {m.real_bets} bets), fill {m.fill:.2f}", flush=True)
setups = []
for name, level in (("VP (now)", 3), ("Senior", 2), ("Associate", 1), ("Intern", 0), ("benched", None)):
    b = copy.deepcopy(book)
    if level is None:
        b.staff = [s for s in b.staff if s.key != "maker_doge"]
    else:
        next(s for s in b.staff if s.key == "maker_doge").level = level
    setups.append((name, b))
q = lambda col, p: sorted(col)[int(p * (len(col) - 1))]
for name, b in setups:
    t = time.time()
    ends = {30: [], 90: [], 180: []}
    worst = []
    for seed in (7, 8, 9):
        res = fc.paths(b, n=1000, seed=seed)
        for d in ends:
            ends[d] += [l[d] for l in res["lines"]]
        worst += res["worst"]
    print(f"{name:10s}", "  ".join(f"{d}d p10 ${q(ends[d], .1):,.0f} p50 ${q(ends[d], .5):,.0f} p90 ${q(ends[d], .9):,.0f}" for d in ends),
          f"  worst day p10 {100 * q(worst, .1):.1f}%  ({time.time() - t:.0f}s)", flush=True)

"""12-11: after the owner fell under the money put in (pool $2,274, put in $2,327; high $5,066): should 🦎 Sunny (SOL,
season -$624 for the owner and negative on Training) and 🐙 Ripley (XRP, promoted to VP the night before, -$380 the
next day) keep betting, and are the levels (VP = double bets) worth their extra swings? The prediction model on the
owner's office, 1,000 futures x 3 seeds, the same seeds for every setup, fills calibrated as nightly. Server:
    python research/forecast/sol_xrp_check.py > /home/desk/sol_xrp_check.txt
"""
import copy
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from desk import forecast as F  # noqa: E402
from desk.paper.ledger import Ledger  # noqa: E402

url = os.environ["DATABASE_URL"]
leds = [Ledger(url, s, shared=True) for s in F.family_schemas(url)]
paper = F.real_record([Ledger(url, "public", shared=True)])
fc = F.Forecaster.load()
book = F.book_from(leds[0], leds, fc.lib, "real", paper)
fills = F.calibrate_fills(fc, book, F.real_fill_rates(leds[0]))
for s in book.staff:
    if s.key in fills:
        s.fill = fills[s.key]["fill"]
print(f"start ${book.equity:,.0f}, family others ${book.others:,.0f}", flush=True)
for s in sorted(book.staff, key=lambda s: s.edge):
    print(f"  {s.key:14} level {s.level}  edge {100 * s.edge:+.2f}c (tape {100 * (s.tape_edge or 0):+.2f}c, real"
          f" {100 * (s.real_edge or 0):+.2f}c on {s.real_bets} bets)", flush=True)


def setup(drop=(), flat=None):
    b = copy.deepcopy(book)
    b.staff = [s for s in b.staff if s.key not in drop]
    if flat is not None:
        for s in b.staff:
            s.level = flat
    return b


setups = [("as now", setup()), ("SOL benched", setup(("maker_sol",))), ("XRP benched", setup(("maker_xrp",))),
          ("SOL + XRP benched", setup(("maker_sol", "maker_xrp"))), ("everyone Associate (no VPs)", setup(flat=1))]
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
    print(f"{name:28s}", "  ".join(f"{d}d p10 ${q(ends[d], .1):,.0f} p50 ${q(ends[d], .5):,.0f} p90 ${q(ends[d], .9):,.0f}"
                                   for d in ends),
          f"  worst day p10 {100 * q(worst, .1):.1f}%  ({time.time() - t:.0f}s)", flush=True)

"""11-29: should 🐹 Hyper Hank (maker_hype) join the real book? The prediction model on the owner's real office, as
now vs with Hank hired (as an Intern, how a mid-season hire starts), 1,000 futures x 3 seeds, the same seeds for
both. Fill rates calibrated to real fills as nightly; Hank gets the coin team's average. Run on the server:
    python research/forecast/hank_check.py > /home/desk/hank_check.txt
"""
import copy, os, statistics, sys, time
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
coin_fill = statistics.mean(v["fill"] for k, v in fills.items() if k.startswith("maker_") and k not in ("maker_wti", "maker_natgas"))
record = F.real_record(leds)
hank = F.build_staff(fc.lib, ["maker_hype"], {"maker_hype": 0}, record, paper)[0]
hank.fill = coin_fill
print(f"start ${book.equity:,.0f}, family others ${book.others:,.0f}; Hank's blended edge {100*hank.edge:+.2f}c per $1"
      f" (tape {100*(hank.tape_edge or 0):+.2f}c, paper bets {paper.get('maker_hype', {}).get('bets', 0)}), fill {coin_fill:.2f}")
with_hank = copy.deepcopy(book)
with_hank.staff.append(hank)
q = lambda col, p: sorted(col)[int(p * (len(col) - 1))]
for name, b in (("as now", book), ("with Hank", with_hank)):
    t = time.time()
    ends = {30: [], 90: [], 180: []}
    worst = []
    for seed in (7, 8, 9):
        res = fc.paths(b, n=1000, seed=seed)
        for d in ends:
            ends[d] += [l[d] for l in res["lines"]]
        worst += res["worst"]
    print(f"{name:10s}", "  ".join(f"{d}d p10 ${q(ends[d], .1):,.0f} p50 ${q(ends[d], .5):,.0f} p90 ${q(ends[d], .9):,.0f}" for d in ends),
          f"  worst day p10 {100*q(worst, .1):.1f}%  ({time.time()-t:.0f}s)", flush=True)

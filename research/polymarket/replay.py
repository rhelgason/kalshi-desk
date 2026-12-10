"""
Sadie's rule replayed on our own Polymarket US recording (2026-12-10, first pass).

    python research/polymarket/replay.py /home/desk/pm_tape [--stake 10]

The rule, as on Kalshi but without the coin check (it needs each asset's spot price; a later pass): every 2 minutes
from 9 to 5 minutes before a 15-minute window ends, if one side is a 92-99c favorite, rest a bid on it for 2 minutes,
one tick over the best bid (if that doesn't cross the ask), else joining it. A "No" bid at p is a "Yes" offer at 1-p.

Fills come from the recording's running `traded` count: a jump between two looks is a trade of that size at about
`last`. Two fill rules:
    strict  a Yes bid at b fills only from trades below b (trades AT our price may have gone to bids queued ahead)
    loose   trades at or below b
and never more than the traded size. Maker rebates are left out (they only add). Returns are per $1 put in.
"""

from __future__ import annotations

import argparse
import glob
import gzip
import json
from collections import defaultdict

LOOKS = (540, 420, 300)  # seconds before the end: Sadie's 2-minute looks in the 5-9 minute stretch
TTL = 120
LO, HI = 0.92, 0.995


def load(folder):
    quotes = defaultdict(list)  # slug -> [(t, bid, ask, last, traded)]
    meta, result = {}, {}
    for path in sorted(glob.glob(f"{folder}/*.jsonl*")):
        op = gzip.open if path.endswith(".gz") else open
        with op(path, "rt") as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue  # today's file may end mid-line
                k, slug = d.get("k"), d.get("slug")
                if k == "q":
                    try:
                        traded = float(d.get("traded") or 0)
                    except ValueError:
                        traded = 0.0
                    quotes[slug].append((d["t"], d.get("bid"), d.get("ask"), d.get("last"), traded))
                elif k == "m":
                    meta[slug] = d
                elif k == "s":
                    s = (d.get("data") or {}).get("settlement")
                    if s is not None:
                        result[slug] = float(s)
    return quotes, meta, result


COINBASE = {"btc": "BTC-USD", "eth": "ETH-USD", "sol": "SOL-USD", "xrp": "XRP-USD"}


def candles(assets, start, end, cache):
    """Coinbase's public 1-minute closes {asset: {minute: close}}, cached to a json file."""
    import os
    import time

    import httpx

    if os.path.exists(cache):
        return {a: {int(k): v for k, v in d.items()} for a, d in json.load(open(cache)).items()}
    out = {}
    with httpx.Client(timeout=20) as cl:
        for a in assets:
            px, t = {}, int(start)
            while t < end:
                e = min(t + 300 * 60, int(end))
                for _ in range(4):
                    r = cl.get(f"https://api.exchange.coinbase.com/products/{COINBASE[a]}/candles",
                               params={"granularity": 60, "start": t, "end": e})
                    if r.status_code == 200:
                        break
                    time.sleep(1)
                for row in r.json() if r.status_code == 200 else []:
                    px[int(row[0])] = float(row[4])
                t = e
                time.sleep(0.12)
            out[a] = px
    json.dump(out, open(cache, "w"))
    return out


def odds_up(px, at, beat, secs_left):
    """Chance the price ends above `beat`, from spot and the last 4 hours' 1-minute vol (the bot's coin check)."""
    import math

    m = int(at) // 60 * 60
    spot = next((px[m - 60 * i] for i in range(1, 4) if m - 60 * i in px), None)
    closes = [px.get(m - 60 * i) for i in range(240, 0, -1)]
    closes = [c for c in closes if c]
    if not spot or len(closes) < 100 or not beat:
        return None
    rets = [math.log(b / a) for a, b in zip(closes, closes[1:])]
    sd = (sum(r * r for r in rets) / len(rets)) ** 0.5 * math.sqrt(secs_left / 60)
    if sd <= 0:
        return 1.0 if spot > beat else 0.0
    z = math.log(spot / beat) / sd
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def replay(quotes, meta, result, stake, px=None, margin=None):
    out = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0, 0, 0.0]))  # rule -> key -> [spent, pnl, bets, wins, $cap]
    for slug, q in quotes.items():
        m, res = meta.get(slug), result.get(slug)
        if not m or res not in (0.0, 1.0) or "-updown-15m-" not in slug:
            continue
        q.sort()
        asset, end = m.get("asset") or slug.split("-")[1], m["end"]
        day = slug.rsplit("-", 4)[-4:-1]
        week = "w1" if "-".join(day) < "2026-11-30" else "w2"
        busy = False  # one bid per window at a time; after a fill, no more (like the bot: one position per market)
        for before in LOOKS:
            if busy:
                break
            t0 = end - before
            now = [x for x in q if x[0] <= t0]
            if not now or t0 - now[-1][0] > 10:
                continue
            _, bid, ask, last, traded0 = now[-1]
            pick = None
            if bid is not None and LO <= bid < HI:  # Yes is the favourite
                price = round(bid + 0.01, 2) if ask is None or bid + 0.01 < ask - 1e-9 else bid
                pick = ("yes", price, price > bid)
            elif ask is not None and LO <= 1 - ask < HI:  # No is the favourite: our No bid is a Yes offer
                no_bid = round(1 - ask, 2)
                yes_bid = bid if bid is not None else 0.0
                price = round(no_bid + 0.01, 2) if no_bid + 0.01 < 1 - yes_bid - 1e-9 else no_bid
                pick = ("no", price, price > no_bid)
            if not pick:
                continue
            side, price, alone = pick
            if margin is not None:  # the coin check: skip when spot vs strike gives our side worse odds than our bid
                if asset not in (px or {}):
                    continue
                up = odds_up(px[asset], t0, m.get("beat"), before)
                if up is None or (up if side == "yes" else 1 - up) < price + margin:
                    continue
            window = [x for x in q if t0 < x[0] <= t0 + TTL]
            want = stake / price
            for rule in ("strict", "loose"):
                filled, cap, prev = 0.0, 0.0, traded0
                for _, _, _, lst, tr in window:
                    jump = tr - prev
                    prev = max(prev, tr)
                    if jump <= 0 or lst is None:
                        continue
                    yes_px = lst if side == "yes" else 1 - lst  # trade price on our side
                    hit = yes_px < price - 1e-9 or (yes_px <= price + 1e-9 and (rule == "loose" or alone))
                    if hit:
                        cap += jump * price
                        filled = min(want, filled + jump)
                if filled <= 0:
                    continue
                won = (res == 1.0) == (side == "yes")
                spent = filled * price
                pnl = filled * (1 - price) if won else -spent
                for key in ("ALL", asset, f"{asset} {week}", f"band {int(price * 100) // 2 * 2}c"):
                    o = out[rule][key]
                    o[0] += spent; o[1] += pnl; o[2] += 1; o[3] += won; o[4] += cap
                if rule == "strict":
                    busy = True
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--stake", type=float, default=10.0)
    ap.add_argument("--coin-check", type=float, default=None, help="odds margin, e.g. 0 (the bot's); coins only")
    a = ap.parse_args()
    quotes, meta, result = load(a.folder)
    days = len(glob.glob(f"{a.folder}/*.jsonl*"))
    print(f"{len(meta)} windows listed, {len(result)} settled, {days} days; ${a.stake:.0f} bids"
          + (f"; coin check margin {a.coin_check:+.2f}" if a.coin_check is not None else ""))
    px = None
    if a.coin_check is not None:
        ends = [m["end"] for m in meta.values()]
        px = candles(list(COINBASE), min(ends) - 6 * 3600, max(ends), f"{a.folder}/coinbase_1m.json")
    out = replay(quotes, meta, result, a.stake, px, a.coin_check)
    for rule in ("strict", "loose"):
        print(f"\n{rule} fills: key, bets, won %, $ in, profit, c per $1, $ traded at/through our price per bet")
        for key in sorted(out[rule], key=lambda k: (k != "ALL", k)):
            s, p, n, w, cap = out[rule][key]
            print(f"  {key:16} {n:5}  {w / n * 100:5.1f}%  ${s:8,.0f}  {p:+8.1f}  {p / s * 100:+6.2f}c  ${cap / n:7,.0f}")


if __name__ == "__main__":
    main()

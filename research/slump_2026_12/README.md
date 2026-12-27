# The December slump (reviewed 2026-12-26)

The real book went from $4,830 (Dec 3) to $2,094 with $2,327 put in. Season 8: -0.04c per $1 on $474k bet (se 0.5c).

## What happened
1. **The edge shrank.** The same rule (92c+ bids, 5-9 min left, coin check) on every window, flat bets, 28 days at a time:
   Sep 21 +2.2c, Oct 5 +1.5c, Oct 19 +1.5c, Nov 2 +1.2c, Nov 18 +0.7c, Dec 2 +0.6c, Dec 16 +0.2c.
   Aug 25-Nov 2 (what it was chosen on): +1.56c (se 0.29). Nov 4-Dec 26 (never seen): +0.49c (se 0.35, 5,710 bets).
2. **The first two weeks were luck on top** (+2.5c per $1), and everything was sized from them.
3. **Bets grew 9x as the edge faded**: $16 a bet before Nov 17, $144 in December (VPs 8% of the pool, 16% a closing moment).
4. **Hourly Hazel lost $1,690**, 46% of all volume. Her five worst hours cost $2,746.

Replayed from the owner's settled bets: without Hazel $3,542 now instead of ~$2,100; half-size bets, same staff, $2,276.

## What holds up
Bids at 95c and up. Per $1, flat, `strict` fills (a trade must go through our price):

| | Aug 25-Nov 2 | Nov 4-30 | Dec 1-26 |
|---|---|---|---|
| coins 92-95c | +2.15 | -0.26 | -0.38 |
| coins 95c+ | +1.46 | +1.06 (t 2.8) | +0.99 (t 3.0) |

Oil, gas, gold and silver at 95c+, not used to find this: +1.51c (t 4.3, 1,623 bets), all four up.
Real money, coins + oil + gas: 95c+ made +1.72c in December ($134k), under 95c lost 1.88c ($68k). BUT the friends' offices, on
much the same markets, made +0.32c at 95c+ and +2.30c under: the price rule is likely, not proven. Expect about half
the measured edge. The cut was picked from nine tried on Nov-Dec coins.

## What didn't help
- **Volatility**: 12 measures (15 min to 7 days, the coin's own and bitcoin's), quartiles, November against December: none kept
  its pattern. If anything calm markets were the worse ones in November.
- **The coin check**: +0.30c without, +0.49c with it. 31% of live bids fail the replay's version (Kraken against Binance
  prices; Belle worst, 54%), and those bids did no worse. Harmless, not a shield.
- **Cutting bets when the trailing 28-day edge drops**: a smoother ride, no more money.
- **Promotions**: an employee's week says nothing about their next (correlation -0.09, 73 pairs), and the eight coins'
  records can't be told apart (Q 6.3 on 7 df). So everyone bets the same.

## Hourly Hazel
Every strike since Nov 19: +0.50c (se 0.27), +0.75c with her guards; paper +0.15c, real -0.94c (se 0.89). Thin, and every
strike of an hour loses together. Benched on real money, stays on Training.

## Sizing (sz.py: 6 months, days redrawn, no fill limits, so compare rows, don't read them as forecasts)
| chance of ending lower | edge +0.5c | +0.25c | 0 |
|---|---|---|---|
| as it was: 92c+, 8% bets, 16% a moment | - | 71% | 95% |
| 95c+, 4% bets, 16% a moment | 0% | 17% | 86% |
| **95c+, 2% bets, 8% a moment** | 0% | 10% | 81% |

## The prediction model
30-day calls: 10 of 10 under the middle guess (5.0x said, 2.0x real). 7-day: 33% under its 1-in-10 bad case, 70% under the
middle. Retired: its trade library ends Nov 2, so it kept betting on an edge that had gone.

## Run it again (monthly; ~5 minutes, no key needed; Kalshi keeps ~7 weeks of settled markets)
    mkdir -p data/slump/tape data/slump/k1; export SLUMP_DIR=data/slump   # python with numpy + pandas (+ httpx for candles*.py)
    (cd data/slump && bash ../../research/slump_2026_12/coin_prices.sh)   # Binance 1-minute prices; edit the months inside
    python research/slump_2026_12/candles.py                              # every coin window (candles_more.py: commodities, Hazel)
    cd research/slump_2026_12 && SLUMP_DIR=../../data/slump python cr.py && SLUMP_DIR=../../data/slump python cs.py
**Stop rule: if 95c+ coins and commodities together are under +0.3c per $1 over the latest two months, stop real money.**

"""
Skill or luck? How confident are we that an employee's edge is real?

Every settled bet has an "edge": what the contract paid out minus what we paid
(price + fee). A real edge means the AVERAGE is above zero, consistently, not
just a few lucky wins. We compare that average to how much it could wander by
luck alone:

    confidence = chance the true average edge is above zero

50% means "no idea" (a coin flip), 95% is strong evidence.

Rebuilt 2026-12-26. The old version said Hourly Hazel was 95% sure to be skilled
while she had lost $1,690. Three things were wrong, and each made luck look like skill:
  * every bet counted the same, so hundreds of $5 wins outvoted a few $250 losses.
    Now every contract counts: the average is the money made per contract.
  * bets that close together win and lose together, but counted as separate proof.
    Now everything an employee has on one closing moment is ONE piece of evidence.
  * a favorite bettor who hasn't lost yet showed almost no luck in the numbers, so
    "100% sure" after 128 wins at 97c. Now the luck is never taken to be smaller
    than the prices themselves say it is (a 97c bet should lose 3 times in 100).

Reality check: a paper fill can be a little better than a real one (other bots
get there first, prices move). So we also ask: would the edge survive if every
contract cost 1 cent more? 2 cents? That's the "cushion".
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Optional

from desk.paper.accuracy import Bet

MIN_BETS = 30  # closing moments; below this, always "too early to tell"


def norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


@dataclass
class Evidence:
    strategy: str
    bets: int
    contracts: float
    edge: float  # average edge per contract, dollars, after fees (every contract counts the same)
    moments: int  # closing moments those bets fell on: the pieces of evidence that are really separate
    se: float  # how far luck alone could move `edge`
    pnl: float  # realized P&L on settled bets
    pnl_1c: float  # ...if every contract had cost 1 cent more
    pnl_2c: float
    confidence: float  # P(true edge > 0)
    confidence_1c: float  # P(true edge > 1 cent): survives slightly worse fills
    bets_needed: Optional[int]  # roughly how many bets to reach 95% at this edge and pace
    verdict: str
    verdict_key: str

    def to_dict(self) -> dict:
        return asdict(self)


def _confidence(edge: float, se: float, moments: int, threshold: float = 0.0) -> float:
    if moments < 2 or se <= 1e-12:
        return 0.5
    return norm_cdf((edge - threshold) / se)


def moment_of(ticker: str) -> str:
    """The closing moment in a ticker: KXBTCD-26DEC2606-T48899.99 -> 26DEC2606. Every strike of an hour, every city of
    a day, is one moment for the employee holding them."""
    parts = ticker.split("-")
    return parts[1] if len(parts) > 1 else ticker


def verdict(moments: int, confidence: float, confidence_1c: float) -> tuple[str, str]:
    if moments < MIN_BETS:
        return "too_early", f"Too early to tell (bets on {moments} of {MIN_BETS} closing times)"
    if confidence >= 0.95 and confidence_1c >= 0.8:
        return "strong", "Strong evidence of skill"
    if confidence >= 0.95:
        return "fragile", "Real edge, but thin: 1 cent of slippage could erase it"
    if confidence >= 0.8:
        return "promising", "Promising, needs more bets"
    if confidence <= 0.05:
        return "losing", "Reliably losing money"
    if confidence <= 0.2:
        return "probably_not", "Probably no edge"
    return "luck", "Could easily be luck"


def evidence_from_sums(strategy: str, bets: int, moments: int, contracts: float, pnl: float, seen: float,
                       fair: float) -> Evidence:
    """From totals: `seen` = sum over closing moments of (profit - edge x contracts)^2, how much results really varied;
    `fair` = sum over bets of contracts^2 x price x (1 - price), how much they'd vary if every price were exactly right."""
    edge = pnl / contracts if contracts else 0.0
    se = 0.0
    if moments > 1 and contracts:
        se = math.sqrt(max(seen * moments / (moments - 1), fair)) / contracts
    conf = _confidence(edge, se, moments)
    conf_1c = _confidence(edge, se, moments, threshold=0.01)
    needed = None
    if edge > 0 and se > 0:
        needed = max(bets, math.ceil(bets * (1.645 * se / edge) ** 2))
    key, text = verdict(moments, conf, conf_1c)
    return Evidence(
        strategy=strategy, bets=bets, contracts=round(contracts, 2), edge=edge, moments=moments, se=se,
        pnl=round(pnl, 2), pnl_1c=round(pnl - 0.01 * contracts, 2), pnl_2c=round(pnl - 0.02 * contracts, 2),
        confidence=conf, confidence_1c=conf_1c, bets_needed=needed, verdict=text, verdict_key=key,
    )


def evidence(bets: list[Bet], strategy: str) -> Evidence:
    mine = [b for b in bets if b.strategy == strategy]
    by: dict[str, list[float]] = {}
    for b in mine:
        m = by.setdefault(moment_of(b.ticker), [0.0, 0.0])
        m[0] += b.count
        m[1] += b.count * (b.outcome - b.price - b.fee_per_contract)
    contracts, pnl = sum(m[0] for m in by.values()), sum(m[1] for m in by.values())
    edge = pnl / contracts if contracts else 0.0
    return evidence_from_sums(strategy, len(mine), len(by), contracts, pnl,
                              seen=sum((p - edge * c) ** 2 for c, p in by.values()),
                              fair=sum(b.count ** 2 * b.price * (1 - b.price) for b in mine))

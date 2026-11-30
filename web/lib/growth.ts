// 11-29: growth the way a fund reports it, shared by the cockpit's chart and table (components/ReturnsChart)

/** One office for the chart: its colour, money put in (now), start, running profit after each finished bet, and
 *  money put in or taken out mid-season (11-29). */
export type ReturnLine = {
  key: string; label: string; color: string; putIn: number; since: number; pnl: [t: number, sum: number][];
  moves?: [t: number, amount: number][];
};

/**
 * 11-29 (a friend's deposit flattened his whole line before it): growth the way a fund reports it. Each finished bet
 * grows the office by its profit over what the office was worth just before it (money put in by then plus profit so
 * far), and those steps multiply up. Money put in later adds to the worth that later bets are measured against, never
 * to the growth. Returns [t, growth factor] after each bet, starting at [since, 1].
 */
export function growth(l: ReturnLine): [number, number][] {
  const moves = [...(l.moves ?? [])].sort((a, b) => a[0] - b[0]);
  let putIn = l.putIn - moves.reduce((s, m) => s + m[1], 0), j = 0, prev = 0, factor = 1;
  const out: [number, number][] = [[l.since, 1]];
  for (const [t, sum] of l.pnl) {
    while (j < moves.length && moves[j][0] <= t) putIn += moves[j++][1];
    const worth = putIn + prev;
    if (worth > 0) factor *= 1 + (sum - prev) / worth;
    prev = sum;
    out.push([t, factor]);
  }
  return out;
}
export const factorAt = (g: [number, number][], t: number) => {
  let v = 1;
  for (const [ts, f] of g) { if (ts > t) break; v = f; }
  return v;
};
export const putInAt = (l: ReturnLine, t: number) => l.putIn - (l.moves ?? []).filter((m) => m[0] > t).reduce((s, m) => s + m[1], 0);

/** Growth over the whole season, as a fraction (0.5 = +50%): what $1 there from the start became, minus 1. */
export const seasonGrowth = (l: ReturnLine) => { const g = growth(l); return g[g.length - 1][1] - 1; };

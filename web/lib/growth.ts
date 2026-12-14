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

/**
 * 12-13 (owner: the fund-style number confused people, e.g. +241% while barely above the money put in): the plain
 * return. Profit since `start` over the money at work: what the office was worth at `start` plus money added since.
 * From the season's start that is simply profit over money put in. (growth() above stays for reference.)
 */
export function simpleReturn(l: ReturnLine, sumAt: (t: number) => number, start: number, t: number): number {
  const s0 = sumAt(start), atWork = putInAt(l, t) + s0;
  return atWork > 0 ? (sumAt(t) - s0) / atWork : 0;
}

/** The season's return, as a fraction (0.15 = +15%): profit so far over money put in. */
export const seasonGrowth = (l: ReturnLine) => {
  const profit = l.pnl[l.pnl.length - 1]?.[1] ?? 0;
  return l.putIn > 0 ? profit / l.putIn : 0;
};

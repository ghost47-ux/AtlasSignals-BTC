"""Path 6: Asia range liquidity sweep (MSNR ICT Asia range).

Asia session high/low (00:00-08:00 UTC) form liquidity. A sweep beyond
that level followed by a reclaim is a reversal setup. Entry is a limit at
the Asia level.
"""

from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, range_ok


def _asia_range(rows, now):
    hi = None
    lo = None
    for r in rows:
        if r.ts.date() != now.date():
            continue
        if r.ts.hour < 8:
            if hi is None or r.high > hi:
                hi = r.high
            if lo is None or r.low < lo:
                lo = r.low
    return hi, lo


def evaluate(ctx):
    results = []
    tf = ctx["tf"]
    rows = ctx["rows"]
    i = ctx["i"]
    now = ctx["now"]
    atr = ctx["atr"]
    exec_rows = ctx["exec_rows"]
    entry_idx = ctx["exec_entry_idx"]
    bias = ctx.get("htf_bias", 0)
    if entry_idx is None or entry_idx < 0 or entry_idx >= len(exec_rows):
        return results
    if not range_ok(rows[i], atr):
        return results
    bar = rows[i]

    ah, al = _asia_range(rows, now)
    if ah is None or al is None:
        return results

    # Sweep of Asia high -> SELL reversal.
    if bar.high > ah and bar.close < ah:
        upper_wick = bar.high - max(bar.open, bar.close)
        rng = bar.high - bar.low
        if rng > 0 and upper_wick >= 0.4 * rng and bar.close < ah - 0.2 * atr:
            if trend_allows(bias, "SELL"):
                sl = ah + 1.0 * atr
                tp = ah - 2.5 * atr
                cand = candidate(
                    "path6_asia",
                    tf,
                    "SELL",
                    i,
                    now,
                    exec_rows,
                    [],
                    "asia_sweep",
                    entry_idx,
                    sl,
                    tp,
                    atr,
                    "Asia range high liquidity sweep and reclaim.",
                    structure_price=ah,
                    htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
                    momentum=ctx.get("momentum", False),
                    htf_poi=ctx.get("htf_poi", False),
                    entry_price=ah,
                )
                if not geometry_ok(cand):
                    results.append(cand)
                else:
                    results.append(cand)

    # Sweep of Asia low -> BUY reversal.
    if bar.low < al and bar.close > al:
        lower_wick = min(bar.open, bar.close) - bar.low
        rng = bar.high - bar.low
        if rng > 0 and lower_wick >= 0.4 * rng and bar.close > al + 0.2 * atr:
            if trend_allows(bias, "BUY"):
                sl = al - 1.0 * atr
                tp = al + 2.5 * atr
                cand = candidate(
                    "path6_asia",
                    tf,
                    "BUY",
                    i,
                    now,
                    exec_rows,
                    [],
                    "asia_sweep",
                    entry_idx,
                    sl,
                    tp,
                    atr,
                    "Asia range low liquidity sweep and reclaim.",
                    structure_price=al,
                    htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
                    momentum=ctx.get("momentum", False),
                    htf_poi=ctx.get("htf_poi", False),
                    entry_price=al,
                )
                if not geometry_ok(cand):
                    results.append(cand)
                else:
                    results.append(cand)

    return results

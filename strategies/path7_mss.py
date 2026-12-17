"""Path 7: Market structure shift (MSS/CHOCH) continuation.

When price breaks the most recent swing high/low with a body close beyond
it, the structure has shifted and a continuation entry is taken in the
break direction.
"""

from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, structure_allows, range_ok


def _last_swing_high(rows, i):
    for j in range(i - 2, 1, -1):
        if j + 2 > i:
            continue
        if rows[j].high >= rows[j-1].high and rows[j].high >= rows[j-2].high and rows[j].high >= rows[j+1].high and rows[j].high >= rows[j+2].high:
            return rows[j].high, j
    return None, None


def _last_swing_low(rows, i):
    for j in range(i - 2, 1, -1):
        if j + 2 > i:
            continue
        if rows[j].low <= rows[j-1].low and rows[j].low <= rows[j-2].low and rows[j].low <= rows[j+1].low and rows[j].low <= rows[j+2].low:
            return rows[j].low, j
    return None, None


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

    # Bullish MSS: break above last swing high.
    sh, sh_idx = _last_swing_high(rows, i)
    if sh is not None and bar.close > sh + 0.5 * atr:
        if bias != 0 and trend_allows(bias, "BUY") and structure_allows(ctx.get("structure_bias", 0), "BUY") and ctx.get("htf_poi", False):
            sl = sh - 0.5 * atr
            tp = sh + 2.5 * atr
            cand = candidate(
                "path7_mss",
                tf,
                "BUY",
                i,
                now,
                exec_rows,
                [],
                "mss",
                entry_idx,
                sl,
                tp,
                atr,
                "Bullish market structure shift (break of swing high).",
                structure_price=sh,
                htf_bias=bias,
                structure_bias=ctx.get("structure_bias", 0),
                momentum=ctx.get("momentum", False),
                htf_poi=ctx.get("htf_poi", False),
                entry_price=exec_rows[entry_idx].open,
            )
            if not geometry_ok(cand):
                results.append(cand)
            else:
                results.append(cand)

    # Bearish MSS: break below last swing low.
    slp, sl_idx = _last_swing_low(rows, i)
    if slp is not None and bar.close < slp - 0.5 * atr:
        if bias != 0 and trend_allows(bias, "SELL") and structure_allows(ctx.get("structure_bias", 0), "SELL") and ctx.get("htf_poi", False):
            sl = slp + 0.5 * atr
            tp = slp - 2.5 * atr
            cand = candidate(
                "path7_mss",
                tf,
                "SELL",
                i,
                now,
                exec_rows,
                [],
                "mss",
                entry_idx,
                sl,
                tp,
                atr,
                "Bearish market structure shift (break of swing low).",
                structure_price=slp,
                htf_bias=bias,
                structure_bias=ctx.get("structure_bias", 0),
                momentum=ctx.get("momentum", False),
                htf_poi=ctx.get("htf_poi", False),
                entry_price=exec_rows[entry_idx].open,
            )
            if not geometry_ok(cand):
                results.append(cand)
            else:
                results.append(cand)

    return results

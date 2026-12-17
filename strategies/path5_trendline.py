"""Path 5: Trendline Key (MSNR TL).

A trendline is tested twice and entered on the third test. Bearish: a
descending trendline through 3+ swing highs; price approaches from below and
rejects (close below the line). Bullish: an ascending trendline through 3+
swing lows; price approaches from above and bounces (close above the line).
Entry is a LIMIT at the trendline price; SL beyond the line; TP 2.5 ATR away.
"""
from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, structure_allows, range_ok

SWING = 2

def _swing_highs(rows, i, lookback=60):
    out = []
    start = max(SWING, i - lookback)
    end = i - SWING
    for j in range(start, end + 1):
        h = rows[j].high
        if (h >= rows[j-1].high and h >= rows[j-2].high and
                h >= rows[j+1].high and h >= rows[j+2].high):
            out.append((j, h))
    return out[-4:]

def _swing_lows(rows, i, lookback=60):
    out = []
    start = max(SWING, i - lookback)
    end = i - SWING
    for j in range(start, end + 1):
        l = rows[j].low
        if (l <= rows[j-1].low and l <= rows[j-2].low and
                l <= rows[j+1].low and l <= rows[j+2].low):
            out.append((j, l))
    return out[-4:]

def evaluate(ctx):
    results = []
    tf = ctx["tf"]
    if tf not in ("M15", "H1"):
        return results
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

    # Bearish trendline: descending line through swing highs.
    sh = _swing_highs(rows, i)
    if len(sh) >= 3:
        a, b, c_ = sh[-3], sh[-2], sh[-1]
        if a[1] > b[1] > c_[1]:
            span = c_[0] - a[0]
            if span >= 4:
                slope = (c_[1] - a[1]) / span
                if slope < 0:
                    tl_price = c_[1] + slope * (i - c_[0])
                    if bar.high >= tl_price - 0.5 * atr and bar.close < tl_price - 0.2 * atr:
                        if trend_allows(bias, "SELL") and structure_allows(ctx.get("structure_bias", 0), "SELL"):
                            sl = tl_price + 1.0 * atr
                            tp = exec_rows[entry_idx].open - 2.5 * atr
                            cand = candidate(
                                "path5_trendline", tf, "SELL", i, now, exec_rows, [],
                                "trendline", entry_idx, sl, tp, atr,
                                "Bearish trendline key: third test rejection.",
                                structure_price=tl_price, htf_bias=bias,
                                structure_bias=ctx.get("structure_bias", 0),
                                momentum=ctx.get("momentum", False),
                                htf_poi=ctx.get("htf_poi", False),
                                entry_price=exec_rows[entry_idx].open,
                            )
                            if not geometry_ok(cand):
                                results.append(cand)
                            else:
                                results.append(cand)

    # Bullish trendline: ascending line through swing lows.
    sls = _swing_lows(rows, i)
    if len(sls) >= 3:
        a, b, c_ = sls[-3], sls[-2], sls[-1]
        if a[1] < b[1] < c_[1]:
            span = c_[0] - a[0]
            if span >= 4:
                slope = (c_[1] - a[1]) / span
                if slope > 0:
                    tl_price = c_[1] + slope * (i - c_[0])
                    if bar.low <= tl_price + 0.5 * atr and bar.close > tl_price + 0.2 * atr:
                        if trend_allows(bias, "BUY") and structure_allows(ctx.get("structure_bias", 0), "BUY"):
                            sl = tl_price - 1.0 * atr
                            tp = exec_rows[entry_idx].open + 2.5 * atr
                            cand = candidate(
                                "path5_trendline", tf, "BUY", i, now, exec_rows, [],
                                "trendline", entry_idx, sl, tp, atr,
                                "Bullish trendline key: third test bounce.",
                                structure_price=tl_price, htf_bias=bias,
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

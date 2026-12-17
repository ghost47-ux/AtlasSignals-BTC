"""Path 2: liquidity sweep and reclaim, plus OCL pullback hold.

A liquidity sweep takes price beyond a level (wick) and closes back on the
correct side of it. That is a classic stop-run reversal and is preferred over
a plain touch. OCL (open-close level) pullback holds are kept as continuation.
"""

from perception.m1_adapter import level_live
from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, range_ok
from levelkit.helpers import nearest_above_price, nearest_below_price


def _sweep_reclaim(bar, level_price, direction):
    rng = bar.high - bar.low
    if rng <= 0:
        return False
    if direction == "BUY":
        if bar.low < level_price and bar.close > level_price:
            lower_wick = min(bar.open, bar.close) - bar.low
            return lower_wick >= 0.35 * rng
    else:
        if bar.high > level_price and bar.close < level_price:
            upper_wick = bar.high - max(bar.open, bar.close)
            return upper_wick >= 0.35 * rng
    return False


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
    target_mult = 1.5
    if entry_idx is None or entry_idx < 0 or entry_idx >= len(exec_rows):
        return results
    if not range_ok(rows[i], atr):
        return results

    bar = rows[i]
    prev_close = rows[i - 1].close if i > 0 else bar.open

    for lv in ctx["levels_this_tf"]:
        price = lv["price"]

        # Liquidity sweep of an A resistance -> SELL reversal.
        if lv["kind"] in ("A", "Aw") and lv["side"] in ("resistance", "wick_resistance"):
            if _sweep_reclaim(bar, price, "SELL"):
                if not trend_allows(bias, "SELL"):
                    continue
                sl = price + 0.1 * atr
                tp_lvl = nearest_below_price(ctx["all_prices_sorted"], price - 2.0 * atr)
                tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open - target_mult * atr
                c = candidate(
                    "path2_rejection",
                    tf,
                    "SELL",
                    i,
                    now,
                    exec_rows,
                    [lv["uid"]],
                    "sweep_reclaim",
                    entry_idx,
                    sl,
                    tp,
                    atr,
                    "Liquidity sweep and reclaim at A resistance.",
                    structure_price=price,
                    htf_bias=bias,
                    momentum=ctx.get("momentum", False),
                )
                if not geometry_ok(c):
                    results.append(c)
                else:
                    if abs(c["entry_price"] - price) > 2.0 * atr:
                        set_rejection(c, "level_too_far")
                    results.append(c)

        # Liquidity sweep of a V support -> BUY reversal.
        elif lv["kind"] in ("V", "Vw") and lv["side"] in ("support", "wick_support"):
            if _sweep_reclaim(bar, price, "BUY"):
                if not trend_allows(bias, "BUY"):
                    continue
                sl = price - 0.1 * atr
                tp_lvl = nearest_above_price(ctx["all_prices_sorted"], price + 2.0 * atr)
                tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open + target_mult * atr
                c = candidate(
                    "path2_rejection",
                    tf,
                    "BUY",
                    i,
                    now,
                    exec_rows,
                    [lv["uid"]],
                    "sweep_reclaim",
                    entry_idx,
                    sl,
                    tp,
                    atr,
                    "Liquidity sweep and reclaim at V support.",
                    structure_price=price,
                    htf_bias=bias,
                    momentum=ctx.get("momentum", False),
                )
                if not geometry_ok(c):
                    results.append(c)
                else:
                    if abs(c["entry_price"] - price) > 2.0 * atr:
                        set_rejection(c, "level_too_far")
                    results.append(c)

        # OCL pullback hold (bullish OCL as support).
        elif lv["layer"] == "ocl":
            pair_color = lv.get("pair_color")
            if pair_color == "bullish" and bar.low <= price and min(bar.open, bar.close) > price and bar.close > price:
                if not trend_allows(bias, "BUY"):
                    continue
                if bar.close < (bar.high + bar.low) / 2:
                    continue
                if prev_close > price + 0.4 * atr:
                    sl = price - 0.1 * atr
                    tp_lvl = nearest_above_price(ctx["all_prices_sorted"], price + 2.0 * atr)
                    tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open + target_mult * atr
                    c = candidate(
                        "path2_rejection",
                        tf,
                        "BUY",
                        i,
                        now,
                        exec_rows,
                        [lv["uid"]],
                        "immediate",
                        entry_idx,
                        sl,
                        tp,
                        atr,
                        "Bullish OCL pullback hold.",
                        structure_price=price,
                        htf_bias=bias,
                        momentum=ctx.get("momentum", False),
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > 2.0 * atr:
                            set_rejection(c, "level_too_far")
                        results.append(c)
            if pair_color == "bearish" and bar.high >= price and max(bar.open, bar.close) < price and bar.close < price:
                if not trend_allows(bias, "SELL"):
                    continue
                if bar.close > (bar.high + bar.low) / 2:
                    continue
                if prev_close < price - 0.4 * atr:
                    sl = price + 0.1 * atr
                    tp_lvl = nearest_below_price(ctx["all_prices_sorted"], price - 2.0 * atr)
                    tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open - target_mult * atr
                    c = candidate(
                        "path2_rejection",
                        tf,
                        "SELL",
                        i,
                        now,
                        exec_rows,
                        [lv["uid"]],
                        "immediate",
                        entry_idx,
                        sl,
                        tp,
                        atr,
                        "Bearish OCL pullback hold.",
                        structure_price=price,
                        htf_bias=bias,
                        momentum=ctx.get("momentum", False),
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > 2.0 * atr:
                            set_rejection(c, "level_too_far")
                        results.append(c)

    return results

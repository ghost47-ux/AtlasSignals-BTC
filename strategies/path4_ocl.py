"""Path 4: OCL (open-close level) impulse and continuation.

OCL is a same-colour candle pair where the first close becomes a level. A
fresh OCL in the trend direction is an impulse; a pullback that holds the OCL
is a continuation entry.
"""

from perception.m1_adapter import level_live
from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, range_ok
from levelkit.helpers import nearest_above_price, nearest_below_price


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

    # New OCL impulse continuation.
    for lv in ctx["levels_this_tf"]:
        if lv["layer"] != "ocl":
            continue
        if lv["created_idx"] != i:
            continue
        price = lv["price"]
        color = lv.get("pair_color")
        if color == "bullish":
            if bias == 0 or not trend_allows(bias, "BUY"):
                continue
            if not ctx.get("htf_poi", False):
                continue
            if bar.close < (bar.high + bar.low) / 2:
                continue
            sl = price - 0.1 * atr
            tp_lvl = nearest_above_price(ctx["all_prices_sorted"], price + 2.0 * atr)
            tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open + target_mult * atr
            c = candidate(
                "path4_ocl",
                tf,
                "BUY",
                i,
                now,
                exec_rows,
                [lv["uid"]],
                "impulse",
                entry_idx,
                sl,
                tp,
                atr,
                "Bullish OCL impulse continuation.",
                structure_price=price,
                htf_bias=bias,
                momentum=ctx.get("momentum", False),
            )
            if not geometry_ok(c):
                results.append(c)
            else:
                if abs(c["entry_price"] - price) > 2.5 * atr:
                    set_rejection(c, "impulse_too_far")
                results.append(c)
        elif color == "bearish":
            if bias == 0 or not trend_allows(bias, "SELL"):
                continue
            if not ctx.get("htf_poi", False):
                continue
            if bar.close > (bar.high + bar.low) / 2:
                continue
            sl = price + 0.1 * atr
            tp_lvl = nearest_below_price(ctx["all_prices_sorted"], price - 2.0 * atr)
            tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open - target_mult * atr
            c = candidate(
                "path4_ocl",
                tf,
                "SELL",
                i,
                now,
                exec_rows,
                [lv["uid"]],
                "impulse",
                entry_idx,
                sl,
                tp,
                atr,
                "Bearish OCL impulse continuation.",
                structure_price=price,
                htf_bias=bias,
                momentum=ctx.get("momentum", False),
            )
            if not geometry_ok(c):
                results.append(c)
            else:
                if abs(c["entry_price"] - price) > 2.5 * atr:
                    set_rejection(c, "impulse_too_far")
                results.append(c)

    # OCL pullback continuation.
    for lv in ctx["levels_this_tf"]:
        if lv["layer"] != "ocl":
            continue
        price = lv["price"]
        color = lv.get("pair_color")
        if color == "bullish":
            if not trend_allows(bias, "BUY"):
                continue
            if bar.close < (bar.high + bar.low) / 2:
                continue
            if bar.low <= price + 0.4 * atr and bar.close > price + 0.4 * atr:
                if i > 0 and rows[i - 1].close > price + 0.4 * atr:
                    sl = price - 0.1 * atr
                    tp_lvl = nearest_above_price(ctx["all_prices_sorted"], max(price, bar.close) + 2.0 * atr)
                    tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open + target_mult * atr
                    c = candidate(
                        "path4_ocl",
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
                        "Bullish OCL pullback continuation.",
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
        elif color == "bearish":
            if not trend_allows(bias, "SELL"):
                continue
            if bar.close > (bar.high + bar.low) / 2:
                continue
            if bar.high >= price - 0.4 * atr and bar.close < price - 0.4 * atr:
                if i > 0 and rows[i - 1].close < price - 0.4 * atr:
                    sl = price + 0.1 * atr
                    tp_lvl = nearest_below_price(ctx["all_prices_sorted"], min(price, bar.close) - 2.0 * atr)
                    tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open - target_mult * atr
                    c = candidate(
                        "path4_ocl",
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
                        "Bearish OCL pullback continuation.",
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

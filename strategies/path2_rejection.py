"""Path 2: live-level rejection and wick sweep."""

from perception.m1_adapter import level_live
from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, range_ok
from levelkit.helpers import nearest_above_price, nearest_below_price


def _bar(rows, i):
    return rows[i]


def evaluate(ctx):
    results = []
    tf = ctx["tf"]
    rows = ctx["rows"]
    i = ctx["i"]
    now = ctx["now"]
    atr = ctx["atr"]
    all_levels = ctx["all_levels"]
    exec_rows = ctx["exec_rows"]
    entry_idx = ctx["exec_entry_idx"]
    bias = ctx.get("htf_bias", 0)
    target_mult = 1.5
    if entry_idx is None or entry_idx < 0 or entry_idx >= len(exec_rows):
        return results
    if not range_ok(rows[i], atr):
        return results

    for lv in ctx["levels_this_tf"]:
        price = lv["price"]
        bar = rows[i]
        prev_close = rows[i - 1].close if i > 0 else bar.open

        if lv["kind"] in ("A", "Aw") and lv["side"] in ("resistance", "wick_resistance"):
            # Approach from below: wick reaches level, body stays below.
            if bar.high >= price and bar.low < price and max(bar.open, bar.close) < price:
                # rejection if close below level
                if bar.close < price:
                    if not trend_allows(bias, "SELL"):
                        continue
                    if bar.close > (bar.high + bar.low) / 2:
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
                        "immediate",
                        entry_idx,
                        sl,
                        tp,
                        atr,
                        "Live A resistance wick rejection.",
                        structure_price=price,
                htf_bias=ctx.get("htf_bias", 0),
                momentum=ctx.get("momentum", False),
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > 2.0 * atr:
                            set_rejection(c, "level_too_far")
                        results.append(c)

        elif lv["kind"] in ("V", "Vw") and lv["side"] in ("support", "wick_support"):
            if bar.low <= price and bar.high > price and min(bar.open, bar.close) > price:
                if bar.close > price:
                    if not trend_allows(bias, "BUY"):
                        continue
                    if bar.close < (bar.high + bar.low) / 2:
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
                        "immediate",
                        entry_idx,
                        sl,
                        tp,
                        atr,
                        "Live V support wick rejection.",
                        structure_price=price,
                htf_bias=ctx.get("htf_bias", 0),
                momentum=ctx.get("momentum", False),
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > 2.0 * atr:
                            set_rejection(c, "level_too_far")
                        results.append(c)

        elif lv["layer"] == "ocl":
            pair_color = lv.get("pair_color")
            # Bullish OCL as support during pullback from above.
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
                htf_bias=ctx.get("htf_bias", 0),
                momentum=ctx.get("momentum", False),
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > 2.0 * atr:
                            set_rejection(c, "level_too_far")
                        results.append(c)
            # Bearish OCL as resistance during pullback from below.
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
                htf_bias=ctx.get("htf_bias", 0),
                momentum=ctx.get("momentum", False),
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > 2.0 * atr:
                            set_rejection(c, "level_too_far")
                        results.append(c)

    return results

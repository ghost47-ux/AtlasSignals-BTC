"""Path 1: fresh A/V reversal opportunities."""

from perception.m1_adapter import atr_at
from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, range_ok
from levelkit.helpers import nearest_above_price, nearest_below_price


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

    # A level created at this bar -> potential SELL reversal.
    for lv in ctx["levels_this_tf"]:
        if lv["layer"] != "body" or lv["kind"] != "A":
            continue
        if lv["created_idx"] != i:
            continue
        if entry_idx is None or entry_idx < 0 or entry_idx >= len(exec_rows):
            continue
        if not trend_allows(bias, "SELL"):
            continue
        if not range_ok(rows[i], atr):
            continue
        level_price = lv["price"]
        second = lv["second_candle"]
        wick_high = max(second["high"], lv["first_candle"]["high"])
        sl = level_price + 0.1 * atr
        tp_level = None
        tp_level = nearest_below_price(ctx["all_prices_sorted"], level_price - 2.0 * atr)
        if tp_level is None:
            tp = exec_rows[entry_idx].open - target_mult * (sl - exec_rows[entry_idx].open)
        else:
            tp = tp_level
        c = candidate(
            "path1_fresh_av",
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
            "Fresh A resistance created by bullish-to-bearish transition.",
            structure_price=level_price,
                htf_bias=ctx.get("htf_bias", 0),
                momentum=ctx.get("momentum", False),
        )
        if not geometry_ok(c):
            results.append(c)
            continue
        # Require the A level to be near entry.
        if abs(c["entry_price"] - level_price) > 2.0 * atr:
            set_rejection(c, "level_too_far")
        results.append(c)

    # V level created at this bar -> potential BUY reversal.
    for lv in ctx["levels_this_tf"]:
        if lv["layer"] != "body" or lv["kind"] != "V":
            continue
        if lv["created_idx"] != i:
            continue
        if entry_idx is None or entry_idx < 0 or entry_idx >= len(exec_rows):
            continue
        if not trend_allows(bias, "BUY"):
            continue
        if not range_ok(rows[i], atr):
            continue
        level_price = lv["price"]
        second = lv["second_candle"]
        wick_low = min(second["low"], lv["first_candle"]["low"])
        sl = level_price - 0.1 * atr
        tp_level = None
        tp_level = nearest_above_price(ctx["all_prices_sorted"], level_price + 2.0 * atr)
        if tp_level is None:
            tp = exec_rows[entry_idx].open + target_mult * (exec_rows[entry_idx].open - sl)
        else:
            tp = tp_level
        c = candidate(
            "path1_fresh_av",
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
            "Fresh V support created by bearish-to-bullish transition.",
            structure_price=level_price,
                htf_bias=ctx.get("htf_bias", 0),
                momentum=ctx.get("momentum", False),
        )
        if not geometry_ok(c):
            results.append(c)
            continue
        if abs(c["entry_price"] - level_price) > 2.0 * atr:
            set_rejection(c, "level_too_far")
        results.append(c)

    return results

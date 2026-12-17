"""Path 1: fresh A/V reversal at a newly created level.

A (resistance) is created on a bullish->bearish transition; V (support) on a
bearish->bullish transition. The level price is the exact body join. Entry is
taken on the following bar only when the transition bar rejects price (close in
the rejection half) and the higher-timeframe bias allows the direction.
"""

from perception.m1_adapter import atr_at
from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, structure_allows, range_ok
from levelkit.helpers import nearest_above_price, nearest_below_price


def _rejection_ok(bar, direction):
    rng = bar.high - bar.low
    if rng <= 0:
        return False
    if direction == "SELL":
        # close in the lower half of the bar = bearish rejection at resistance
        return bar.close <= (bar.high + bar.low) / 2
    # BUY: close in the upper half = bullish rejection at support
    return bar.close >= (bar.high + bar.low) / 2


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

    # A level created at this bar -> SELL reversal at resistance.
    for lv in ctx["levels_this_tf"]:
        if lv["layer"] != "body" or lv["kind"] != "A":
            continue
        if lv["created_idx"] != i:
            continue
        if bias == 0 or not trend_allows(bias, "SELL"):
            continue
        if not structure_allows(ctx.get("structure_bias", 0), "SELL"):
            continue
        if not _rejection_ok(rows[i], "SELL"):
            continue
        level_price = lv["price"]
        sl = level_price + 0.1 * atr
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
            "Fresh A resistance created by bullish-to-bearish transition with rejection.",
            structure_price=level_price,
            htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
            momentum=ctx.get("momentum", False),
            htf_poi=ctx.get("htf_poi", False),
        )
        if not geometry_ok(c):
            results.append(c)
            continue
        if abs(c["entry_price"] - level_price) > 2.0 * atr:
            set_rejection(c, "level_too_far")
        results.append(c)

    # V level created at this bar -> BUY reversal at support.
    for lv in ctx["levels_this_tf"]:
        if lv["layer"] != "body" or lv["kind"] != "V":
            continue
        if lv["created_idx"] != i:
            continue
        if bias == 0 or not trend_allows(bias, "BUY"):
            continue
        if not structure_allows(ctx.get("structure_bias", 0), "BUY"):
            continue
        if not _rejection_ok(rows[i], "BUY"):
            continue
        level_price = lv["price"]
        sl = level_price - 0.1 * atr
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
            "Fresh V support created by bearish-to-bullish transition with rejection.",
            structure_price=level_price,
            htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
            momentum=ctx.get("momentum", False),
            htf_poi=ctx.get("htf_poi", False),
        )
        if not geometry_ok(c):
            results.append(c)
            continue
        if abs(c["entry_price"] - level_price) > 2.0 * atr:
            set_rejection(c, "level_too_far")
        results.append(c)

    return results

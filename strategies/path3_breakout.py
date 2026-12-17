"""Path 3: breakout and SBR/RBS retest continuation.

A level broken by a body close flips its role (SBR: support->resistance,
RBS: resistance->support). The retest from the new side that rejects gives a
continuation entry in the breakout direction. Direct body breaks are also
recorded when they close with momentum.
"""

from perception.m1_adapter import body_contains
from strategies.common import candidate, geometry_ok, set_rejection, trend_allows, structure_allows, range_ok
from levelkit.helpers import nearest_above_price, nearest_below_price


def evaluate(ctx):
    results = []
    tf = ctx["tf"]
    rows = ctx["rows"]
    i = ctx["i"]
    now = ctx["now"]
    atr = ctx["atr"]
    broken = ctx["broken_levels"]
    exec_rows = ctx["exec_rows"]
    entry_idx = ctx["exec_entry_idx"]
    bias = ctx.get("htf_bias", 0)
    target_mult = 1.5
    if entry_idx is None or entry_idx < 0 or entry_idx >= len(exec_rows):
        return results
    if not range_ok(rows[i], atr):
        return results

    bar = rows[i]

    # Body breaks of live levels.
    for lv in ctx["levels_this_tf"]:
        price = lv["price"]
        if not body_contains(bar, price):
            continue
        if lv["kind"] == "A" and lv["side"] == "resistance":
            if not trend_allows(bias, "BUY"):
                continue
            if not structure_allows(ctx.get("structure_bias", 0), "BUY"):
                continue
            if not (bar.close > price + 0.5 * atr):
                continue
            if bar.close < (bar.high + bar.low) / 2:
                continue
            if abs(bar.close - bar.open) < 0.4 * atr:
                continue
            sl = price - 0.1 * atr
            tp_lvl = nearest_above_price(ctx["all_prices_sorted"], price + 2.0 * atr)
            tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open + target_mult * atr
            c = candidate(
                "path3_breakout",
                tf,
                "BUY",
                i,
                now,
                exec_rows,
                [lv["uid"]],
                "breakout",
                entry_idx,
                sl,
                tp,
                atr,
                "Bullish body break of A resistance.",
                structure_price=price,
                htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
                momentum=ctx.get("momentum", False),
                htf_poi=ctx.get("htf_poi", False),
            )
            if not geometry_ok(c):
                results.append(c)
            else:
                if abs(c["entry_price"] - price) > 2.5 * atr:
                    set_rejection(c, "chase_break")
                else:
                    broken.append({"uid": lv["uid"], "tf": tf, "kind": "A", "price": price, "break_idx": i, "direction": "bullish"})
                results.append(c)
        elif lv["kind"] == "V" and lv["side"] == "support":
            if not trend_allows(bias, "SELL"):
                continue
            if not structure_allows(ctx.get("structure_bias", 0), "SELL"):
                continue
            if not (bar.close < price - 0.5 * atr):
                continue
            if bar.close > (bar.high + bar.low) / 2:
                continue
            if abs(bar.close - bar.open) < 0.4 * atr:
                continue
            sl = price + 0.1 * atr
            tp_lvl = nearest_below_price(ctx["all_prices_sorted"], price - 2.0 * atr)
            tp = tp_lvl if tp_lvl is not None else exec_rows[entry_idx].open - target_mult * atr
            c = candidate(
                "path3_breakout",
                tf,
                "SELL",
                i,
                now,
                exec_rows,
                [lv["uid"]],
                "breakout",
                entry_idx,
                sl,
                tp,
                atr,
                "Bearish body break of V support.",
                structure_price=price,
                htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
                momentum=ctx.get("momentum", False),
                htf_poi=ctx.get("htf_poi", False),
            )
            if not geometry_ok(c):
                results.append(c)
            else:
                if abs(c["entry_price"] - price) > 2.5 * atr:
                    set_rejection(c, "chase_break")
                else:
                    broken.append({"uid": lv["uid"], "tf": tf, "kind": "V", "price": price, "break_idx": i, "direction": "bearish"})
                results.append(c)

    # Retests of broken levels (SBR/RBS).
    for bk in broken:
        if bk["tf"] != tf:
            continue
        if i - bk["break_idx"] < 2:
            continue
        price = bk["price"]
        if bk["direction"] == "bullish":
            # Pullback to old A from above; body holds above.
            if bar.low <= price + 0.4 * atr and bar.low >= price - 0.4 * atr and bar.close > price + 0.4 * atr:
                if not trend_allows(bias, "BUY"):
                    continue
                if not structure_allows(ctx.get("structure_bias", 0), "BUY"):
                    continue
                if i > 0 and rows[i - 1].close > price + 0.4 * atr:
                    # rejection: close in upper half
                    if bar.close < (bar.high + bar.low) / 2:
                        continue
                    sl = price - 1.0 * atr
                    tp_lvl = nearest_above_price(ctx["all_prices_sorted"], max(price, bar.close) + 2.0 * atr)
                    tp = tp_lvl if tp_lvl is not None else price + target_mult * atr
                    c = candidate(
                        "path3_breakout",
                        tf,
                        "BUY",
                        i,
                        now,
                        exec_rows,
                        [bk["uid"]],
                        "retest",
                        entry_idx,
                        sl,
                        tp,
                        atr,
                        "Retest of broken A resistance as support (RBS).",
                        structure_price=price,
                        htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
                        momentum=ctx.get("momentum", False),
                htf_poi=ctx.get("htf_poi", False),
                entry_price=price,
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > target_mult * atr:
                            set_rejection(c, "retest_too_far")
                        results.append(c)
        else:
            if bar.high >= price - 0.4 * atr and bar.high <= price + 0.4 * atr and bar.close < price - 0.4 * atr:
                if not trend_allows(bias, "SELL"):
                    continue
                if not structure_allows(ctx.get("structure_bias", 0), "SELL"):
                    continue
                if i > 0 and rows[i - 1].close < price - 0.4 * atr:
                    if bar.close > (bar.high + bar.low) / 2:
                        continue
                    sl = price + 1.0 * atr
                    tp_lvl = nearest_below_price(ctx["all_prices_sorted"], min(price, bar.close) - 2.0 * atr)
                    tp = tp_lvl if tp_lvl is not None else price - target_mult * atr
                    c = candidate(
                        "path3_breakout",
                        tf,
                        "SELL",
                        i,
                        now,
                        exec_rows,
                        [bk["uid"]],
                        "retest",
                        entry_idx,
                        sl,
                        tp,
                        atr,
                        "Retest of broken V support as resistance (SBR).",
                        structure_price=price,
                        htf_bias=bias,
                    structure_bias=ctx.get("structure_bias", 0),
                        momentum=ctx.get("momentum", False),
                htf_poi=ctx.get("htf_poi", False),
                entry_price=price,
                    )
                    if not geometry_ok(c):
                        results.append(c)
                    else:
                        if abs(c["entry_price"] - price) > target_mult * atr:
                            set_rejection(c, "retest_too_far")
                        results.append(c)

    return results

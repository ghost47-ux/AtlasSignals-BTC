"""Small helpers for level state and selection."""

from datetime import datetime, timezone


def tf_rank(tf):
    order = {"M5": 0, "M15": 1, "M30": 2, "H1": 3, "H4": 4, "D1": 5, "W1": 6}
    return order.get(tf, 99)


def higher_timeframes(tf):
    return [x for x in ["M5", "M15", "M30", "H1", "H4", "D1", "W1"] if tf_rank(x) > tf_rank(tf)]


def nearest_level(levels, price, direction, as_of_ts, min_distance=0.0):
    """Return nearest known level on the requested side of price."""
    candidates = []
    for lv in levels:
        if lv["avail_ts"] > as_of_ts:
            continue
        if direction == "above" and lv["price"] > price + min_distance:
            candidates.append(lv)
        elif direction == "below" and lv["price"] < price - min_distance:
            candidates.append(lv)
    if not candidates:
        return None
    if direction == "above":
        return min(candidates, key=lambda x: x["price"])
    return max(candidates, key=lambda x: x["price"])


import bisect


def nearest_above_price(sorted_prices, threshold):
    i = bisect.bisect_right(sorted_prices, threshold)
    if i < len(sorted_prices):
        return sorted_prices[i]
    return None


def nearest_below_price(sorted_prices, threshold):
    i = bisect.bisect_left(sorted_prices, threshold) - 1
    if i >= 0:
        return sorted_prices[i]
    return None


def levels_in_price_band(levels, center, half_width, as_of_ts):
    out = []
    for lv in levels:
        if lv["avail_ts"] > as_of_ts:
            continue
        if abs(lv["price"] - center) <= half_width:
            out.append(lv)
    return out

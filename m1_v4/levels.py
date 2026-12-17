"""Exact OHLC body levels: A, V, OCL and optional Aw/Vw wick levels.

Rules (owner directive, 2026-12-16):

- A (resistance): bullish candle immediately followed by a bearish candle.
  price = max(previous_bullish_close, current_bearish_open).
  Ray starts at the left edge of the bullish candle.
- V (support): bearish candle immediately followed by a bullish candle.
  price = min(previous_bearish_close, current_bullish_open).
  Ray starts at the left edge of the bearish candle.
- OCL: two consecutive candles of the same colour. price = close of the first
  candle. The close-to-next-open difference is preserved as a gap record. A
  ray starts at the left edge of the first candle.
- Aw/Vw: optional separate wick layer. Aw = max(previous_high, current_high)
  on a bullish-to-bearish transition. Vw = min(previous_low, current_low) on
  a bearish-to-bullish transition.

A level stays live until a later candle body reaches or passes through its
price. The body interval is [min(open, close), max(open, close)]. A wick alone
never invalidates a level. Every qualifying occurrence is recorded; there is
no merge, significance threshold, minimum distance or count cap.

This module uses only OHLC bars. It does not use ATR, volume or any later bar
to decide detection of an occurrence.
"""

from datetime import timezone

# Candle body half-width in index units. Render uses the same value so the
# horizontal ray starts at the actual left edge of the trigger candle body.
CANDLE_HALF_WIDTH = 0.32


def iso(ts):
    return ts.astimezone(timezone.utc).isoformat()


def candle_color(bar):
    """Return 'bullish', 'bearish' or None for a zero-body candle."""
    if bar.close > bar.open:
        return "bullish"
    if bar.close < bar.open:
        return "bearish"
    return None


def body_contains(bar, price):
    """True when a candle body reaches or passes through price.

    The open-close interval is inclusive. The high-low wick is ignored.
    """
    body_low = min(bar.open, bar.close)
    body_high = max(bar.open, bar.close)
    return body_low <= price <= body_high


def _ohlc(bar):
    return {
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
    }


def _base_record(rows, first_idx, second_idx, kind, price, side):
    first = rows[first_idx]
    second = rows[second_idx]
    return {
        "id": f"{kind}-{second_idx}",
        "kind": kind,
        "side": side,
        "price": price,
        "start_idx": first_idx,
        "start_ts": iso(first.ts),
        "created_idx": second_idx,
        "created_ts": iso(second.ts),
        "first_candle": _ohlc(first),
        "second_candle": _ohlc(second),
        "invalidation_idx": None,
        "invalidation_ts": None,
        "invalidation_candle": None,
        "live": True,
        "active_at_series_end": True,
    }


def _invalidate(level, bar, idx):
    level["invalidation_idx"] = idx
    level["invalidation_ts"] = iso(bar.ts)
    level["invalidation_candle"] = _ohlc(bar)
    level["live"] = False
    level["active_at_series_end"] = False


def build_body_levels(rows):
    """Return every A and V level, including invalidated history."""
    levels = []
    active = []
    for i in range(1, len(rows)):
        bar = rows[i]
        # Read bar i against levels created before bar i.
        still_active = []
        for lv in active:
            if body_contains(bar, lv["price"]):
                _invalidate(lv, bar, i)
            else:
                still_active.append(lv)
        active = still_active

        prev = rows[i - 1]
        prev_color = candle_color(prev)
        cur_color = candle_color(bar)
        if prev_color == "bullish" and cur_color == "bearish":
            price = max(prev.close, bar.open)
            lv = _base_record(
                rows, i - 1, i, "A", price, "resistance"
            )
            lv["formula"] = {
                "previous_bullish_close": prev.close,
                "current_bearish_open": bar.open,
                "rule": "max(previous_bullish_close, current_bearish_open)",
            }
            levels.append(lv)
            active.append(lv)
        elif prev_color == "bearish" and cur_color == "bullish":
            price = min(prev.close, bar.open)
            lv = _base_record(
                rows, i - 1, i, "V", price, "support"
            )
            lv["formula"] = {
                "previous_bearish_close": prev.close,
                "current_bullish_open": bar.open,
                "rule": "min(previous_bearish_close, current_bullish_open)",
            }
            levels.append(lv)
            active.append(lv)
    levels.sort(key=lambda r: (r["start_idx"], r["kind"]))
    return levels


def build_ocl_levels(rows):
    """Return every same-colour OCL join, with exact close/open gap data."""
    levels = []
    active = []
    for i in range(1, len(rows)):
        bar = rows[i]
        still_active = []
        for lv in active:
            if body_contains(bar, lv["price"]):
                _invalidate(lv, bar, i)
            else:
                still_active.append(lv)
        active = still_active

        prev = rows[i - 1]
        prev_color = candle_color(prev)
        cur_color = candle_color(bar)
        if prev_color is None or prev_color != cur_color:
            continue
        price = prev.close
        lv = _base_record(rows, i - 1, i, "OCL", price, "body_join")
        gap = bar.open - price
        lv["pair_color"] = prev_color
        lv["formula"] = {
            "previous_close": prev.close,
            "current_open": bar.open,
            "rule": "previous_close of two same-colour candles",
        }
        lv["previous_close"] = prev.close
        lv["next_open"] = bar.open
        lv["gap"] = gap
        lv["gap_low"] = min(prev.close, bar.open)
        lv["gap_high"] = max(prev.close, bar.open)
        lv["has_gap"] = bool(bar.open != prev.close)
        levels.append(lv)
        active.append(lv)
    levels.sort(key=lambda r: (r["start_idx"], r["kind"]))
    return levels


def build_wick_levels(rows):
    """Return the optional wick layer Aw/Vw separately from body levels."""
    levels = []
    active = []
    for i in range(1, len(rows)):
        bar = rows[i]
        still_active = []
        for lv in active:
            if body_contains(bar, lv["price"]):
                _invalidate(lv, bar, i)
            else:
                still_active.append(lv)
        active = still_active

        prev = rows[i - 1]
        prev_color = candle_color(prev)
        cur_color = candle_color(bar)
        if prev_color == "bullish" and cur_color == "bearish":
            price = max(prev.high, bar.high)
            lv = _base_record(rows, i - 1, i, "Aw", price, "wick_resistance")
            lv["formula"] = {
                "previous_high": prev.high,
                "current_high": bar.high,
                "rule": "max(previous_high, current_high)",
            }
            levels.append(lv)
            active.append(lv)
        elif prev_color == "bearish" and cur_color == "bullish":
            price = min(prev.low, bar.low)
            lv = _base_record(rows, i - 1, i, "Vw", price, "wick_support")
            lv["formula"] = {
                "previous_low": prev.low,
                "current_low": bar.low,
                "rule": "min(previous_low, current_low)",
            }
            levels.append(lv)
            active.append(lv)
    levels.sort(key=lambda r: (r["start_idx"], r["kind"]))
    return levels


def build_all(rows):
    """Build the separate body, OCL and wick level layers."""
    return {
        "levels": build_body_levels(rows),
        "ocl": build_ocl_levels(rows),
        "wick_levels": build_wick_levels(rows),
    }


def sample_records(records, start_idx, end_idx):
    """Records created inside a chart sample window.

    The OHLC sample is the bars start_idx..end_idx. Its first bar cannot form
    a two-candle trigger inside the sample, so created_idx starts at
    start_idx + 1. Historical records outside the sample stay in the full
    series JSON, not on the sample chart.
    """
    return [
        r
        for r in records
        if start_idx < r["created_idx"] <= end_idx
    ]


def live_at_window_end(record, end_idx):
    inv = record["invalidation_idx"]
    return inv is None or inv > end_idx

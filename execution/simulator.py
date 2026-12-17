"""Simulated execution for approved signals (after M5 confirmation, no look-ahead).

A setup is confirmed by the M5 bar that starts at the decision boundary and
closes five minutes later. The live bot performs this check at the 15-minute
boundary's M5 confirmation close. The simulator therefore:

  * rejects a setup as stale if the confirmation bar already touched SL or TP;
  * places a LIMIT order at ``signal["entry_price"]`` (the boundary M5 open) at
    the confirmation close. The confirmation bar closed in the trade direction,
    so that limit price is on the retrace side of the market;
  * fills the limit only on a later M5 bar, within ``limit_expiry_bars`` bars,
    and cancels it if TP is touched before a fill;
  * measures the trade only from the actual fill, never from the confirmation
    bar.

``live=True`` returns a pending limit plan without looking at future bars. The
live bot emits that plan; the outcome is not known at emission time.
"""

from datetime import timedelta

# Cancel an unfilled limit after the next M5 bar (5 minutes).
LIMIT_ORDER_TTL_BARS = 1


def _stale_on_confirmation(bar, direction, sl, tp):
    if direction == "BUY":
        return bar.low <= sl or bar.high >= tp
    return bar.high >= sl or bar.low <= tp


def _unfilled_trade(signal, placed_ts, expires_ts, reason):
    entry_price = signal["entry_price"]
    return {
        "status": "unfilled_limit",
        "order_type": "LIMIT",
        "entry_price": entry_price,
        "limit_price": entry_price,
        "confirmation_ts": None,
        "confirmation_close": None,
        "fill_ts": None,
        "exit_idx": None,
        "exit_ts": None,
        "exit_price": None,
        "exit_reason": reason,
        "gross_points": 0.0,
        "net_points": 0.0,
        "mae": 0.0,
        "mfe": 0.0,
        "holding_bars": 0,
        "holding_time_seconds": 0.0,
        "placed_at": placed_ts.isoformat() if placed_ts else None,
        "expires_at": expires_ts.isoformat() if expires_ts else None,
    }


def simulate_trade(
    signal,
    rows,
    cost_points=0.0,
    live=False,
    limit_expiry_bars=LIMIT_ORDER_TTL_BARS,
):
    """Simulate one approved setup on M5 rows without using the confirmation bar.

    ``signal["entry_idx"]`` is the index of the M5 confirmation bar (the bar
    that starts at the decision boundary). It is used only to validate
    freshness; entry and exit accounting start after it closes.
    """
    entry_idx = signal.get("entry_idx")
    if entry_idx is None or entry_idx < 0 or entry_idx >= len(rows):
        return None

    direction = signal["direction"]
    sl = signal["sl"]
    tp = signal["tp"]
    limit_price = signal["entry_price"]
    conf = rows[entry_idx]
    conf_close_ts = conf.ts + timedelta(minutes=5)
    expires_ts = conf_close_ts + timedelta(minutes=5 * limit_expiry_bars)

    # Stale: the move already reached SL or TP before the signal could be sent.
    if _stale_on_confirmation(conf, direction, sl, tp):
        return None

    if live:
        # No future bars are known at emission time. Emit a resting limit plan.
        return {
            "status": "pending_limit",
            "order_type": "LIMIT",
            "entry_price": limit_price,
            "limit_price": limit_price,
            "confirmation_ts": conf.ts.isoformat(),
            "confirmation_close": float(conf.close),
            "fill_ts": None,
            "exit_idx": None,
            "exit_ts": None,
            "exit_price": None,
            "exit_reason": "pending_fill",
            "gross_points": None,
            "net_points": None,
            "mae": 0.0,
            "mfe": 0.0,
            "holding_bars": 0,
            "holding_time_seconds": 0.0,
            "placed_at": conf_close_ts.isoformat(),
            "expires_at": expires_ts.isoformat(),
        }

    start_idx = entry_idx + 1
    if start_idx >= len(rows):
        return None

    conf_close = float(conf.close)
    marketable = (
        (direction == "BUY" and conf_close <= limit_price)
        or (direction == "SELL" and conf_close >= limit_price)
    )

    if marketable:
        # A crossing limit would fill at the confirmation close. Exits are
        # measured from the next bar because the confirmation bar is already closed.
        fill_ts = conf_close_ts
        fill_price = conf_close
        fill_idx = entry_idx
        exit_start_idx = start_idx
    else:
        fill_idx = None
        fill_price = limit_price
        fill_ts = None
        for j in range(start_idx, min(len(rows), start_idx + limit_expiry_bars)):
            bar = rows[j]
            if direction == "BUY":
                # TP reached before the pullback limit fills: the order is stale.
                if bar.high >= tp:
                    out = _unfilled_trade(signal, conf_close_ts, expires_ts, "tp_before_fill")
                    out["confirmation_ts"] = conf.ts.isoformat()
                    out["confirmation_close"] = conf_close
                    return out
                if bar.low <= limit_price:
                    fill_idx = j
                    fill_ts = bar.ts
                    break
            else:
                if bar.low <= tp:
                    out = _unfilled_trade(signal, conf_close_ts, expires_ts, "tp_before_fill")
                    out["confirmation_ts"] = conf.ts.isoformat()
                    out["confirmation_close"] = conf_close
                    return out
                if bar.high >= limit_price:
                    fill_idx = j
                    fill_ts = bar.ts
                    break
        if fill_idx is None:
            out = _unfilled_trade(signal, conf_close_ts, expires_ts, "limit_expired")
            out["confirmation_ts"] = conf.ts.isoformat()
            out["confirmation_close"] = conf_close
            return out
        exit_start_idx = fill_idx

    # Simulate exits from the fill bar onward. If both SL and TP are touched in
    # one bar, SL is assumed first (conservative).
    exit_price = None
    exit_idx = None
    exit_reason = "end_of_data"
    mae = 0.0
    mfe = 0.0
    for j in range(exit_start_idx, len(rows)):
        bar = rows[j]
        if direction == "BUY":
            mae = max(mae, fill_price - bar.low)
            mfe = max(mfe, bar.high - fill_price)
            sl_hit = bar.low <= sl
            tp_hit = bar.high >= tp
            if sl_hit and tp_hit:
                exit_price, exit_idx = sl, j
                exit_reason = "sl_and_tp_same_bar_conservative_sl"
                break
            if sl_hit:
                exit_price, exit_idx, exit_reason = sl, j, "sl"
                break
            if tp_hit:
                exit_price, exit_idx, exit_reason = tp, j, "tp"
                break
        else:
            mae = max(mae, bar.high - fill_price)
            mfe = max(mfe, fill_price - bar.low)
            sl_hit = bar.high >= sl
            tp_hit = bar.low <= tp
            if sl_hit and tp_hit:
                exit_price, exit_idx = sl, j
                exit_reason = "sl_and_tp_same_bar_conservative_sl"
                break
            if sl_hit:
                exit_price, exit_idx, exit_reason = sl, j, "sl"
                break
            if tp_hit:
                exit_price, exit_idx, exit_reason = tp, j, "tp"
                break

    if exit_price is None:
        last = rows[-1]
        exit_price = last.close
        exit_idx = len(rows) - 1
        exit_reason = "end_of_data"

    gross = (exit_price - fill_price) if direction == "BUY" else (fill_price - exit_price)
    net = gross - cost_points
    holding_bars = exit_idx - (fill_idx if not marketable else entry_idx) + 1
    holding_time = rows[exit_idx].ts - (fill_ts or rows[exit_idx].ts)
    return {
        "status": "filled",
        "order_type": "LIMIT",
        "entry_price": fill_price,
        "limit_price": limit_price,
        "confirmation_ts": conf.ts.isoformat(),
        "confirmation_close": conf_close,
        "fill_ts": fill_ts.isoformat() if fill_ts else None,
        "fill_idx": fill_idx,
        "exit_idx": exit_idx,
        "exit_ts": rows[exit_idx].ts.isoformat(),
        "exit_price": exit_price,
        "exit_reason": exit_reason,
        "gross_points": gross,
        "net_points": net,
        "mae": mae,
        "mfe": mfe,
        "holding_bars": holding_bars,
        "holding_time_seconds": holding_time.total_seconds(),
        "placed_at": conf_close_ts.isoformat(),
        "expires_at": expires_ts.isoformat(),
    }

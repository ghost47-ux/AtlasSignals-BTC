"""Simulated execution for approved signals (no M5 confirmation, no look-ahead).

A setup is approved from the decision bar. The order is a LIMIT at
``signal["entry_price"]`` placed when the next execution bar opens, with a
short time-to-live. Fills and exits are measured only from actual fills; the
decision bar itself is never counted as a trade result.

``live=True`` returns a pending limit plan without looking at future bars.
"""

from datetime import timedelta

LIMIT_ORDER_TTL_BARS = 1


def _unfilled_trade(signal, placed_ts, expires_ts, reason, conf, conf_close):
    entry_price = signal["entry_price"]
    return {
        "status": "unfilled_limit",
        "order_type": "LIMIT",
        "entry_price": entry_price,
        "limit_price": entry_price,
        "confirmation_ts": conf.ts.isoformat(),
        "confirmation_close": conf_close,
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
    entry_idx = signal.get("entry_idx")
    if entry_idx is None or entry_idx < 0 or entry_idx >= len(rows):
        return None

    direction = signal["direction"]
    sl = signal["sl"]
    tp = signal["tp"]
    limit_price = signal["entry_price"]

    conf = rows[entry_idx]
    conf_close = float(conf.close)
    placed_ts = conf.ts
    expires_ts = placed_ts + timedelta(minutes=5 * limit_expiry_bars)

    if live:
        return {
            "status": "pending_limit",
            "order_type": "LIMIT",
            "entry_price": limit_price,
            "limit_price": limit_price,
            "confirmation_ts": conf.ts.isoformat(),
            "confirmation_close": conf_close,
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
            "placed_at": placed_ts.isoformat(),
            "expires_at": expires_ts.isoformat(),
        }

    start_idx = entry_idx
    if start_idx >= len(rows):
        return None

    bar0 = rows[start_idx]
    marketable = (
        (direction == "BUY" and float(bar0.open) <= limit_price)
        or (direction == "SELL" and float(bar0.open) >= limit_price)
    )

    if marketable:
        fill_ts = bar0.ts
        fill_price = float(bar0.open)
        fill_idx = start_idx
        exit_start_idx = start_idx
    else:
        fill_idx = None
        fill_price = limit_price
        fill_ts = None
        for j in range(start_idx, min(len(rows), start_idx + limit_expiry_bars)):
            bar = rows[j]
            if direction == "BUY":
                if bar.high >= tp:
                    out = _unfilled_trade(signal, placed_ts, expires_ts, "tp_before_fill", conf, conf_close)
                    return out
                if bar.low <= limit_price:
                    fill_idx = j
                    fill_ts = bar.ts
                    break
            else:
                if bar.low <= tp:
                    out = _unfilled_trade(signal, placed_ts, expires_ts, "tp_before_fill", conf, conf_close)
                    return out
                if bar.high >= limit_price:
                    fill_idx = j
                    fill_ts = bar.ts
                    break
        if fill_idx is None:
            out = _unfilled_trade(signal, placed_ts, expires_ts, "limit_expired", conf, conf_close)
            return out
        exit_start_idx = fill_idx

    if fill_ts is None and not marketable:
        pass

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
    holding_bars = exit_idx - fill_idx + 1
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
        "placed_at": placed_ts.isoformat(),
        "expires_at": expires_ts.isoformat(),
    }

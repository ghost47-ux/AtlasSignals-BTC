"""Simulated execution for approved signals."""

from datetime import timedelta


def simulate_trade(signal, rows, cost_points=0.0):
    """Simulate a trade on the same timeframe rows.

    Conservative assumption: if both SL and TP are touched in the same bar,
    SL is assumed to be hit first.
    """
    entry_idx = signal["entry_idx"]
    if entry_idx >= len(rows):
        return None
    direction = signal["direction"]
    sl = signal["sl"]
    tp = signal["tp"]
    entry_price = signal["entry_price"]
    entry_ts = rows[entry_idx].ts

    exit_price = None
    exit_idx = None
    exit_reason = "open_at_end"
    mae = 0.0
    mfe = 0.0
    for j in range(entry_idx, len(rows)):
        bar = rows[j]
        if direction == "BUY":
            adverse = entry_price - bar.low
            favourable = bar.high - entry_price
            mae = max(mae, adverse)
            mfe = max(mfe, favourable)
            sl_hit = bar.low <= sl
            tp_hit = bar.high >= tp
            if sl_hit and tp_hit:
                exit_price = sl
                exit_idx = j
                exit_reason = "sl_and_tp_same_bar_conservative_sl"
                break
            if sl_hit:
                exit_price = sl
                exit_idx = j
                exit_reason = "sl"
                break
            if tp_hit:
                exit_price = tp
                exit_idx = j
                exit_reason = "tp"
                break
        else:
            adverse = bar.high - entry_price
            favourable = entry_price - bar.low
            mae = max(mae, adverse)
            mfe = max(mfe, favourable)
            sl_hit = bar.high >= sl
            tp_hit = bar.low <= tp
            if sl_hit and tp_hit:
                exit_price = sl
                exit_idx = j
                exit_reason = "sl_and_tp_same_bar_conservative_sl"
                break
            if sl_hit:
                exit_price = sl
                exit_idx = j
                exit_reason = "sl"
                break
            if tp_hit:
                exit_price = tp
                exit_idx = j
                exit_reason = "tp"
                break
    if exit_price is None:
        last = rows[-1]
        exit_price = last.close
        exit_idx = len(rows) - 1
        exit_reason = "end_of_data"

    if direction == "BUY":
        gross = exit_price - entry_price
    else:
        gross = entry_price - exit_price
    net = gross - cost_points
    holding_bars = exit_idx - entry_idx + 1
    holding_time = rows[exit_idx].ts - entry_ts
    return {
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
    }

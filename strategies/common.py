"""Shared helpers for strategy paths."""

from datetime import timedelta


def candidate(
    path,
    tf,
    direction,
    decision_idx,
    decision_ts,
    rows,
    level_ids,
    entry_type,
    entry_idx,
    sl,
    tp,
    atr,
    reasoning,
    structure_price=None,
    htf_bias=0,
    structure_bias=0,
    momentum=False,
    htf_poi=False,
    entry_price=None,
):
    if entry_price is None:
        entry_price = rows[entry_idx].open
    bar = rows[entry_idx]
    body = abs(bar.close - bar.open)
    if direction == "BUY":
        entry_bar_confirms = bar.close > bar.open and body >= 0.23 * atr and bar.close > entry_price
    else:
        entry_bar_confirms = bar.close < bar.open and body >= 0.23 * atr and bar.close < entry_price
    risk = abs(entry_price - sl)
    reward = abs(tp - entry_price)
    rr = reward / risk if risk > 0 else 0.0

    # Confidence score 0-100, calibrated to observed outcome predictors.
    score = 0.0
    # Timeframe: M5 is most reliable in current data.
    if tf == "M5":
        score += 35.0
    elif tf == "M15":
        score += 18.0
    elif tf == "H1":
        score += 5.0
    else:
        score += 0.0
    # Path: path4 and path1 are more reliable than path2/path3.
    if path == "path4_ocl":
        score += 20.0
    elif path == "path1_fresh_av":
        score += 15.0
    elif path == "path2_rejection":
        score += 8.0
    elif path == "path5_trendline":
        score += 25.0
    elif path == "path6_asia":
        score += 20.0
    elif path == "path7_mss":
        score += 15.0
    else:
        score += 3.0
    # Momentum is recorded for research only. It does not affect confidence
    # or signal approval until a causal unseen test beats simple baselines.
    if 1.2 <= rr <= 1.6:
        score += 15.0
    elif 1.6 < rr <= 2.0:
        score += 8.0
    else:
        score += 2.0
    # HTF bias alignment (H4 trend).
    if htf_bias != 0 and ((direction == "BUY" and htf_bias == 1) or (direction == "SELL" and htf_bias == -1)):
        score += 10.0
    elif htf_bias == 0:
        score += 5.0
    # H1 market structure alignment.
    if structure_bias != 0 and ((direction == "BUY" and structure_bias == 1) or (direction == "SELL" and structure_bias == -1)):
        score += 4.0
    # HTF POI confluence: decision price sits on a higher-timeframe level.
    if htf_poi:
        score += 4.0
    # QT session: London/NY active hours are higher quality.
    try:
        _h = decision_ts.hour if hasattr(decision_ts, "hour") else int(str(decision_ts)[11:13])
    except Exception:
        _h = -1
    if 12 <= _h <= 16:
        score += 4.0
    elif 7 <= _h <= 20:
        score += 2.0
    # Body strength.
    if atr and atr > 0:
        score += min(8.0, (body / atr) * 8.0)
    # Confirmation bar.
    if entry_bar_confirms:
        score += 8.0
    confidence = int(max(0, min(100, round(score))))
    return {
        "candidate_id": f"{path}-{tf}-{decision_idx}-{direction}",
        "path": path,
        "tf": tf,
        "direction": direction,
        "decision_idx": decision_idx,
        "decision_ts": decision_ts.isoformat() if hasattr(decision_ts, "isoformat") else str(decision_ts),
        "level_ids": list(level_ids),
        "entry_type": entry_type,
        "entry_idx": entry_idx,
        "entry_ts": rows[entry_idx].ts.isoformat(),
        "entry_price": entry_price,
        "entry_bar_confirms": entry_bar_confirms,
        "sl": sl,
        "tp": tp,
        "atr": atr,
        "structure_price": structure_price,
        "risk": risk,
        "reward": reward,
        "rr": rr,
        "confidence": confidence,
        "body_atr": (body / atr) if atr and atr > 0 else 0.0,
        "level_layer": ",".join(level_ids),
        "htf_bias": htf_bias,
        "momentum": bool(momentum),
        "chase_atr": (abs(entry_price - structure_price) / atr) if (structure_price is not None and atr and atr > 0) else 0.0,
        "reasoning": reasoning,
        "rejection_reason": None,
    }


def geometry_ok(c, min_rr=1.2, max_chase_atr=2.0):
    # No M5 confirmation gate: a setup is approved from the decision bar alone.
    c_atr = c["atr"] if c["atr"] else 0.0
    if c_atr <= 0:
        c["rejection_reason"] = "no_atr"
        return False
    if c["entry_price"] <= 0 or c["sl"] <= 0 or c["tp"] <= 0:
        c["rejection_reason"] = "invalid_price"
        return False
    if c["direction"] == "BUY":
        if not (c["sl"] < c["entry_price"] < c["tp"]):
            c["rejection_reason"] = "bad_geometry"
            return False
    else:
        if not (c["tp"] < c["entry_price"] < c["sl"]):
            c["rejection_reason"] = "bad_geometry"
            return False
    if c["risk"] <= 0:
        c["rejection_reason"] = "zero_risk"
        return False
    if c["rr"] < min_rr:
        c["rejection_reason"] = f"low_rr_{c['rr']:.2f}"
        return False
    _min_body = 0.1 if c.get("path") == "path5_trendline" else 0.25
    if c.get("body_atr", 0) < _min_body:
        c["rejection_reason"] = "weak_body"
        return False
    if c.get("structure_price") is not None:
        chase = abs(c["entry_price"] - c["structure_price"]) / c_atr
        if chase > 1.5:
            c["rejection_reason"] = f"chase_{chase:.2f}atrr"
            return False
    return True


def set_rejection(c, reason):
    c["rejection_reason"] = reason
    return c


def trend_allows(bias, direction):
    if bias == 0:
        return True
    if direction == "BUY":
        return bias == 1
    return bias == -1


def structure_allows(bias, direction):
    """Hard filter on H1 market-structure bias.

    Neutral (0) stays allowed so we do not over-filter, but an opposed
    structure bias blocks the trade: a fresh setup must not fight the
    higher-timeframe swing structure.
    """
    if bias == 0:
        return True
    if direction == "BUY":
        return bias == 1
    return bias == -1


def range_ok(bar, atr, max_multiple=2.0):
    if atr is None or atr <= 0:
        return False
    return (bar.high - bar.low) <= max_multiple * atr


def confirmed_entry_idx(exec_rows, start_idx, direction, atr, max_bars=8):
    """Return a causal M5 entry index after a short confirmation."""
    if start_idx is None or start_idx >= len(exec_rows) - 1:
        return start_idx
    last = min(len(exec_rows) - 1, start_idx + max_bars)
    anchor = exec_rows[start_idx].open
    for j in range(start_idx, last):
        bar = exec_rows[j]
        if direction == "BUY":
            if bar.close > bar.open and bar.close > anchor + 0.4 * atr:
                nxt = j + 1
                if nxt < len(exec_rows):
                    return nxt
        else:
            if bar.close < bar.open and bar.close < anchor - 0.4 * atr:
                nxt = j + 1
                if nxt < len(exec_rows):
                    return nxt
    return start_idx

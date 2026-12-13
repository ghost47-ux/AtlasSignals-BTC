"""SHOCK_RECLAIM — act on a confirmed failure after a large price move.

A large candle does not trigger an entry by itself. This path waits for price
in the next four bars to sweep a recent 8-bar extreme, reclaim it, and close
with a rejection wick. Entry is at that close. The stop sits 0.10 ATR beyond
the rejection wick. The target is limited to 1R and must fit inside an opposing
extreme already present before the decision bar.

The risk distance may reach 2 ATR because it follows the actual rejection
wick, not a fixed candle-size rule. Position size falls as that risk grows.
All inputs are OHLC and ATR available at the decision close.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SHOCK_MIN_ATR = 2.5
SHOCK_MAX_AGE = 4
SWEEP_LOOKBACK = 8
OBJECTIVE_LOOKBACK = 24


def build(df: pd.DataFrame, i: int, memory=None) -> dict | None:
    """Build a failed-shock candidate only after a wick-confirmed reclaim."""
    try:
        i = int(i)
        if df is None or i < max(OBJECTIVE_LOOKBACK, SWEEP_LOOKBACK) or i >= len(df):
            return None
        O = df["open"].to_numpy(float)
        H = df["high"].to_numpy(float)
        L = df["low"].to_numpy(float)
        C = df["close"].to_numpy(float)
        A = df["atr"].to_numpy(float)
        atr = float(A[i])
        if not np.isfinite(atr) or atr <= 0:
            return None

        shock = None
        for k in range(i - 1, max(0, i - SHOCK_MAX_AGE) - 1, -1):
            shock_atr = float(A[k])
            shock_range = float(H[k] - L[k])
            body = float(C[k] - O[k])
            if (not np.isfinite(shock_atr) or shock_atr <= 0
                    or shock_range <= 0
                    or abs(body) < SHOCK_MIN_ATR * shock_atr):
                continue
            impulse_side = 1 if body > 0 else -1
            close_pos = ((C[k] - L[k]) / shock_range if impulse_side > 0
                         else (H[k] - C[k]) / shock_range)
            if close_pos >= 0.55:
                shock = (k, impulse_side, abs(body) / shock_atr)
                break
        if shock is None:
            return None

        k, impulse_side, shock_size = shock
        direction_side = -impulse_side
        direction = "LONG" if direction_side > 0 else "SHORT"
        shock_key = (str(pd.Timestamp(df["datetime"].iloc[k]))
                     if "datetime" in df.columns else str(k))
        if memory is not None and shock_key in getattr(
                memory, "_shock_reclaim_fired", set()):
            return None

        edge_start = i - SWEEP_LOOKBACK
        prior_low = float(np.min(L[edge_start:i]))
        prior_high = float(np.max(H[edge_start:i]))
        bar_range = float(H[i] - L[i])
        if bar_range <= 0:
            return None

        if direction_side > 0:
            level = prior_low
            swept_reclaimed = L[i] < level and C[i] > level
            close_pos = (C[i] - L[i]) / bar_range
            wick = min(O[i], C[i]) - L[i]
        else:
            level = prior_high
            swept_reclaimed = H[i] > level and C[i] < level
            close_pos = (H[i] - C[i]) / bar_range
            wick = H[i] - max(O[i], C[i])
        if not swept_reclaimed:
            return None
        if (C[i] - O[i]) * direction_side < 0.15 * atr:
            return None
        if close_pos < 0.60 or wick / bar_range < 0.25:
            return None
        # A reclaim must close through the previous bar, not only make a wick.
        if direction_side > 0:
            if C[i] <= max(O[i - 1], C[i - 1]):
                return None
        elif C[i] >= min(O[i - 1], C[i - 1]):
            return None

        entry = float(C[i])
        stop = (float(L[i]) - 0.10 * atr if direction_side > 0
                else float(H[i]) + 0.10 * atr)
        risk = abs(entry - stop)
        risk_atr = risk / atr
        if risk_atr < 0.25 or risk_atr > 2.0:
            return None

        # The objective is known before this bar. A nearer target must still
        # leave room for the measured 1R reaction; otherwise stand down.
        target_start = max(0, i - OBJECTIVE_LOOKBACK)
        objective = (float(np.max(H[target_start:i]) if direction_side > 0
                           else np.min(L[target_start:i])))
        room = (objective - entry) * direction_side
        if room < risk:
            return None
        target = entry + direction_side * risk

        return {
            "bar_idx": i,
            "bar_time": df["datetime"].iloc[i] if "datetime" in df.columns else None,
            "direction": direction,
            "entry_price": round(entry, 2),
            "stop_loss": round(stop, 2),
            "take_profit": round(target, 2),
            "tp_fill_wait": round(target, 2),
            "execution_type": "MARKET",
            "exec_kind": "MARKET",
            "setup_path": "SHOCK_RECLAIM",
            "setup_scenario": "SHOCK_RECLAIM",
            "setup_tier": "B",
            "setup_state": "SCORED",
            "setup_quality": 5,
            "opportunity_score": 0.66,
            "position_size": min(1.0, 1.0 / risk_atr),
            "structural_rr": 1.0,
            "shock_reclaim": True,
            "shock_reclaim_key": shock_key,
            "shock_size_atr": round(shock_size, 2),
            "reclaim_level": round(level, 2),
            "rejection_wick_atr": round(wick / atr, 3),
            "risk_atr": round(risk_atr, 3),
            "price_action_reason": (
                f"{shock_size:.2f}-ATR impulse failed; price swept and "
                f"reclaimed {level:.2f} with a {wick/bar_range:.0%} wick; "
                f"entry at reclaim close, stop 0.10 ATR beyond its wick, "
                "1R target inside the prior opposing extreme"),
        }
    except Exception:
        return None


def gate(trade: dict, df: pd.DataFrame, i: int, memory=None) -> dict | None:
    """Validate the path's own geometry without moving its wick stop."""
    try:
        if not isinstance(trade, dict) or not trade.get("shock_reclaim"):
            return None
        atr = float(df["atr"].iloc[int(i)])
        entry = float(trade["entry_price"])
        stop = float(trade["stop_loss"])
        target = float(trade["take_profit"])
        direction = str(trade["direction"])
        risk = abs(entry - stop)
        reward = abs(target - entry)
        ordered = ((direction == "LONG" and stop < entry < target)
                   or (direction == "SHORT" and target < entry < stop))
        if not np.isfinite(atr) or atr <= 0 or not ordered:
            return None
        if not (0.25 * atr <= risk <= 2.0 * atr):
            return None
        if reward + 0.01 < risk:
            return None
        close = float(df["close"].iloc[int(i)])
        # ATR-scaled print tolerance (was a fixed 0.01 gold print: on BTC that
        # demanded entry equal to close to the cent, so the path never fired)
        try:
            from .config import PRICE_EPS_ATR as _EPS_ATR
        except Exception:
            _EPS_ATR = 0.02
        if abs(close - entry) > _EPS_ATR * atr:
            return None
        if memory is not None:
            try:
                if memory.open_position_blocks(direction, bar=int(i), df=df):
                    memory.log_defect(
                        "SHOCK_RECLAIM refused: opposite position remains live",
                        {"bar": int(i)})
                    return None
            except Exception:
                pass
            try:
                if memory.is_churn(entry, atr, bar=int(i)):
                    memory.log_defect(
                        "SHOCK_RECLAIM refused: nearby recent entry",
                        {"bar": int(i)})
                    return None
            except Exception:
                pass
            memory._shock_reclaim_fired = set(getattr(
                memory, "_shock_reclaim_fired", set()))
            memory._shock_reclaim_fired.add(str(trade["shock_reclaim_key"]))
            try:
                memory.record_campaign_fire(direction, entry, bar=int(i))
                memory.note_open(
                    direction, entry, stop, target, int(i), path="SHOCK_RECLAIM",
                    execution_type="MARKET", bar_time=str(df["datetime"].iloc[i]),
                    close=close)
                memory.log_defect(
                    "SHOCK_RECLAIM promoted: "
                    f"{direction} MARKET {entry:.2f} SL {stop:.2f} "
                    f"TP {target:.2f} ({risk/atr:.2f} ATR risk, "
                    f"size {float(trade.get('position_size', 1.0)):.2f}); "
                    f"{trade.get('price_action_reason', '')}",
                    {"bar": int(i)})
            except Exception:
                pass
        return trade
    except Exception:
        return None

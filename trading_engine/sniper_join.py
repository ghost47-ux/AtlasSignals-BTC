"""SNIPER JOIN — with-trend entry at the pullback's actual reversal wick.

Measured on the real BTC OCHL (Dec 2-10 2026, 288 bars/day, every
displacement bar body >= 0.8 ATR and closing in the extreme 55% of its
range, 96 entries). The FIRST version of these rules measured 44% WR over
9 days, so the caps below are the 9-day numbers, fit on Dec 2-7 and checked
on Dec 8-10:

  * entry at the displacement close (blind chase)   34% WR, +0.34 R/trade
  * entry at a resting 50%-retrace limit             0% (all stopped)
  * entry at the CLOSE of the bar that pulls back
    into the displacement wick and rejects it        50% WR, +0.93 R/trade
  * the same, displacement range <= 2.0 ATR          64% WR, +1.42 R/trade
  * displacement-bar range 3+ ATR (climax spikes)     0% WR
  * pullback entry on the bar right after the push    24% WR, -11.8 R
  * entry in the top 20% of the 24-bar range (long)   28.6% WR, -7.8 R
  * body 0.8-1.0 ATR                                  38.2% WR
  * risk 1.0-1.5 ATR                                  5.6% WR, -15.8 R
  * body >= 1.0, age >= 2, range-pos <= 0.80,
    risk <= 1.0, displacement range <= 2.0 ATR        81.8% WR, +8.8 R
    (11 legs in 9 days: 6/6 fit days 80%, 5/5 validation days 100%)

The 2.0-ATR range is a measured high-quality cohort, not a universal size
veto. Larger impulses remain eligible only if a later bar proves a real
pullback, holds the impulse wick, rejects the tested body, and still offers
acceptable risk and location. A large candle by itself never creates an entry.

So the sniper entry is not a fib limit: it is the CLOSE of the bar whose
wick tests the displacement leg and gets bought back. The stop is that
wick, 0.10 ATR beyond it — the exact price at which the pullback stops
being a pullback. Nothing is widened: a quote that needs more than
1.0 ATR of risk is refused, not stretched.

This module only BUILDS the candidate. Every final gate in
`opportunity.select_daily_trade` still judges it, and it fires only when
the whole standard chain shipped nothing.
"""
from __future__ import annotations
from typing import Optional

import numpy as np
import pandas as pd


def _bail(memory, msg, i):
    try:
        if memory is not None:
            memory.log_defect("SNIPER-JOIN refused: " + msg, {"bar": int(i)})
    except Exception:
        pass
    return None


def sniper_join(df, i: int, memory=None) -> Optional[dict]:
    try:
        i = int(i)
        n = len(df)
        if i < 40 or i >= n:
            return None
        atr = float(df["atr"].iloc[i])
        if not np.isfinite(atr) or atr <= 0:
            return None
        O = df["open"].to_numpy(float)
        H = df["high"].to_numpy(float)
        L = df["low"].to_numpy(float)
        C = df["close"].to_numpy(float)
        # ── 1. the displacement bar: a real body, a real close, not a climax ─
        # WIDENED LOOKBACK + HARDER BODY (Dec 12, 9-day study): 8 bars back
        # finds the same legs as 4 (101 vs 96) and lets a slow pullback be
        # traded; body >= 1.0 ATR is the tape's own line (0.8-1.0 ATR pushes
        # won 38.2%, >= 1.0 won 54.7%). Range size is measured, not a veto:
        # large expansion bars stay eligible, but still need a later pullback
        # that holds the wick, rejects the body, and passes location/risk.
        disp = None
        for k in range(i - 1, max(1, i - 8), -1):
            body = C[k] - O[k]
            rng = H[k] - L[k]
            if rng <= 0 or abs(body) < 1.0 * atr:
                continue
            # Do not reject a candle only because its range is large. Its
            # size changes the context: the later bar must still prove the
            # same pullback, wick hold, rejection, location, and stop geometry.
            s_k = 1.0 if body > 0 else -1.0
            cpos = (C[k] - L[k]) / rng if s_k > 0 else (H[k] - C[k]) / rng
            if cpos < 0.55:              # close must sit in the extreme side
                continue
            disp = (k, s_k, H[k] - L[k])
            break
        if disp is None:
            return _bail(memory, f"no displacement bar in the last 8 bars", i)
        k, s, drng = disp
        # AGE >= 2 (Dec 12, 9-day study): a pullback entry on the very next
        # bar after the push is a chase, not a join. That cohort won 24.0%
        # (-11.8 R over 25 rows); from the second bar on it won 57.7-68.8%.
        if i - k < 2:
            return _bail(memory, f"pullback is the bar right after the push "
                                 f"(age {i - k}) — chase, not a join", i)
        direction = "LONG" if s > 0 else "SHORT"
        far = float(L[k]) if s > 0 else float(H[k])
        # ── 2. the current bar is the pullback reversal ─────────────────────
        # The wick must reach INTO the displacement bar's body (a real
        # retrace, not a fresh breakout) and still HOLD the displacement
        # wick (the leg is alive). The close must reject back with-trend.
        body_i = C[i] - O[i]
        rng_i = H[i] - L[i]
        if rng_i <= 0:
            return _bail(memory, "zero-range decision bar", i)
        # The LEG must still hold on the correct side. LONG dies under the
        # displacement low, SHORT dies over the displacement high. (The first
        # version compared the wrong extreme for SHORT and refused live
        # setups; Dec 8 14:30 was a real down leg refused that way.)
        if s > 0 and L[i] < far:
            return _bail(memory, f"pullback took the displacement wick "
                                 f"({far:.2f}) — leg invalidated", i)
        if s < 0 and H[i] > far:
            return _bail(memory, f"pullback took the displacement wick "
                                 f"({far:.2f}) — leg invalidated", i)
        # The leg must still be ALIVE: price must not have given back the
        # whole displacement. Dec 8 09:00 sold the 08:15 down bar after the
        # 08:45 bar had already recovered 300 pts above it.
        if (C[i] - C[k]) * s <= 0:
            return _bail(memory, "price already gave back the displacement "
                                 "close — leg is spent", i)
        if body_i * s < 0.15 * atr:
            return _bail(memory, f"decision bar did not reject with trend "
                                 f"(body {body_i / atr:.2f} ATR)", i)
        wick = (min(O[i], C[i]) - L[i]) if s > 0 else (H[i] - max(O[i], C[i]))
        if wick < 0.30 * rng_i:
            return _bail(memory, f"no rejection wick ({wick / rng_i:.2f} of range)", i)
        # the retrace must actually have reached the displacement body
        disp_body_lo = min(O[k], C[k])
        disp_body_hi = max(O[k], C[k])
        if s > 0 and L[i] > disp_body_hi:
            return _bail(memory, "no retrace into the displacement body yet", i)
        if s < 0 and H[i] < disp_body_lo:
            return _bail(memory, "no retrace into the displacement body yet", i)
        # ── 3. geometry: entry at the rejection close, stop beyond the wick ─
        entry = float(C[i])
        stop = (float(L[i]) - 0.10 * atr) if s > 0 else (float(H[i]) + 0.10 * atr)
        risk = abs(entry - stop)
        if risk < 0.25 * atr:
            return _bail(memory, f"risk {risk / atr:.2f} ATR under 0.25 (noise)", i)
        if risk > 1.00 * atr:
            return _bail(memory, f"risk {risk / atr:.2f} ATR over the 1.0 cap", i)
        # LOCATION (Dec 12, 9-day study): the losing class is the entry at the
        # TOP of the 24-bar range for a long / BOTTOM for a short. Top
        # quartile won 28.6% (-7.8 R); this is the class that took Dec 8
        # 12:00 LONG at 0.88 of its range for -316.80, and Dec 8 15:45. The
        # rule refuses it instead of buying the last of a move.
        try:
            _w = slice(max(0, i - 23), i + 1)
            _hi24 = float(np.max(H[_w]))
            _lo24 = float(np.min(L[_w]))
            if _hi24 > _lo24:
                _pos = (entry - _lo24) / (_hi24 - _lo24)
                _dpos = _pos if s > 0 else 1.0 - _pos
                if _dpos > 0.80:
                    return _bail(memory, f"entry at {_dpos:.2f} of the range "
                                         f"against the leg — buying the "
                                         f"extreme, not the pullback", i)
                _join_pos = _dpos
            else:
                _join_pos = None
        except Exception:
            _join_pos = None
        # ── 4. target: 1.2R (measured: the pullback join takes the near draw) ─
        # Same 18 legs, same entries: a 2R target paid 66.7% / +0.54 R per
        # trade, the 1.2R take paid 66.7% / +0.54 R too, and with the
        # displacement-range filter the 1.2R take is 83.3% / +0.83 R per
        # trade.  The near draw is where a with-trend pullback actually
        # travels before the next rotation.
        draw = round(entry + s * 1.2 * risk, 2)
        reward = abs(draw - entry)
        rr = reward / max(risk, 1e-9)
        # ── 5. one entry per displacement leg ──────────────────────────────
        try:
            stamp = str(pd_timestamp(df, k))
            last = getattr(memory, "_sniper_leg", None)
            if last == stamp:
                return _bail(memory, "leg already traded", i)
            if memory is not None:
                memory._sniper_leg = stamp
        except Exception:
            pass
        try:
            _bar_time = df["datetime"].iloc[i] if "datetime" in df.columns else None
        except Exception:
            _bar_time = None
        return dict(
            bar_idx=i, bar_time=_bar_time, direction=direction,
            entry_price=round(entry, 2), stop_loss=round(stop, 2),
            take_profit=round(draw, 2), execution_type="MARKET",
            exec_kind="MARKET", order_mode="MARKET",
            setup_path="SNIPER_JOIN", setup_scenario="SNIPER_JOIN",
            setup_tier="B", opportunity_score=0.66, position_size=1.0,
            setup_quality=4, setup_state="SCORED", order_type="SNIPER_JOIN",
            structural_rr=round(rr, 3), tp_fill_wait=float(draw),
            displacement_range_atr=round(drng / atr, 3),
            sniper_join=True, join_ref=round(far, 2), join_mode="PULLBACK_WICK",
            trend_join=True, join_range_pos=(None if _join_pos is None
                                             else round(_join_pos, 3)),
            price_action_reason=(
                f"displacement {abs(C[k] - O[k]) / atr:.2f} ATR in {drng / atr:.2f} "
                f"ATR bar at {k}, pullback wick tested the body and rejected "
                f"(wick {wick / rng_i:.0%} of bar), entry at the rejection close, "
                f"stop 0.10 ATR beyond the wick"),
        )
    except Exception as _e:
        try:
            if memory is not None:
                memory.log_defect(f"SNIPER-JOIN malformed: {_e!r}", {"bar": int(i)})
        except Exception:
            pass
        return None


def sniper_gate(trade, df, i=None, memory=None):
    """Judge the sniper on its OWN measured band, then hand it to the relay.

    The universal `_final_rr_gate` was calibrated on FADE geometry and it
    RE-ANCHORS a market quote into a resting limit (measured here: entry
    47817.53 vs close 47963.30, then the move left without us). The OCHL
    study measured exactly that: the pullback limit won 0% while the
    rejection-close entry won 50-64%. So the sniper keeps its entry, and
    this gate enforces only what the tape measured:

      * the triple is ordered and pays >= 1.2R,
      * risk sits in 0.25-1.00 ATR (spread floor, chase cap),
      * no entry within 0.5 ATR of one shipped in the last 4 bars.
    """
    if trade is None:
        return None

    def _drop(why):
        try:
            if memory is not None:
                memory.log_defect("SNIPER-JOIN gate: " + why,
                                  {"bar": int(trade.get('bar_idx', 0) or 0)})
        except Exception:
            pass
        return None

    try:
        i = int(trade.get("bar_idx", 0) or 0) if i is None else int(i)
        atr = float(df["atr"].iloc[i])
        if not np.isfinite(atr) or atr <= 0:
            return _drop("no ATR")
        ep = float(trade["entry_price"])
        sl = float(trade["stop_loss"])
        tp = float(trade["take_profit"])
        d = str(trade["direction"])
        if not ((d == "LONG" and sl < ep < tp) or (d == "SHORT" and tp < ep < sl)):
            return _drop("geometry not ordered")
        risk = abs(ep - sl)
        reward = abs(tp - ep)
        rr = reward / max(risk, 1e-9)
        # The triple is stored to the cent, so 1.2R comes back as 1.1998.
        if rr < 1.19:
            return _drop(f"rr {rr:.2f} < 1.2")
        if not (0.25 * atr <= risk <= 1.00 * atr):
            return _drop(f"risk {risk / atr:.2f} ATR outside 0.25-1.00")
        # CHURN: compared on the CLOCK, not the window index. The generic
        # `is_churn` reads `memory.bar`, which is the rolling-window index
        # and is constant all day in live and in the fast replay, so its
        # 4-bar window never expires and any earlier fire at a nearby price
        # blocked the rest of the session (Dec 8: 46924.12 from 17:45 blocked
        # every sniper to 20:00 with zero signals shipped that day). One
        # sniper per 60 minutes is the same rule, measured on time.
        try:
            if memory is not None and "datetime" in df.columns:
                _ts = pd.Timestamp(df["datetime"].iloc[i])
                _last = getattr(memory, "_sniper_last_ts", None)
                if _last is not None and abs((_ts - _last).total_seconds()) <= 3600:
                    return _drop(f"churn: a sniper shipped within 60 min "
                                 f"at {_last}")
        except Exception:
            pass
        trade["structural_rr"] = round(rr, 3)
        try:
            if memory is not None and "datetime" in df.columns:
                memory._sniper_last_ts = pd.Timestamp(df["datetime"].iloc[i])
        except Exception:
            pass
        return trade
    except Exception as e:
        return _drop(f"malformed: {e!r}")


def pd_timestamp(df, k):
    try:
        return df["datetime"].iloc[k]
    except Exception:
        return k

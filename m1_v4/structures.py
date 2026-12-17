"""Module 1 — reversal and candle-structure interpretation (m1_v4).

Reads OHLC bars only. No volume, no external data.

m1_v4 replaces the earlier pivot-cluster reaction levels and gap-only OCL
screen with the exact A/V/OCL body-level layer in ``levels.py``. Every
qualifying transition is recorded; rays are ended by body invalidation, not
by a pivot count, zone merge, confirmation filter or significance threshold.
Optional Aw/Vw wick levels are kept in a separate layer.

Causal fields are computed from bars that were closed at the moment of
confirmation. Fields that use later bars are named ``future_*`` and are
labels for research only; they never decide whether a structure is detected.

Reversal detection (unchanged from v3) and transitions remain part of
Module 1; the chart overlay is now the exact body-level layer only.
"""

from datetime import timezone

import levels as level_rules
import ohlc

VERSION = "m1_v4"

# Reversal thresholds. Each is a stated hypothesis checked on charts and
# against a coarser reference pivot set. They are ATR-scaled and
# timeframe-free in this version; per-timeframe scaling is a Phase 1 open
# question.
PARAMS = {
    "atr_period": 14,          # Wilder ATR lookback
    "swing_k": 2,              # bars on each side to confirm a pivot
    "equal_atr": 0.05,         # tie tolerance for equal highs/lows
    "leg_in_min_atr": 3.0,     # preceding leg size required for a reversal
    "rejection_wick": 0.35,    # wick share of range at the extreme
    "rejection_close_pos": 0.60,  # close-away-from-extreme share of range
    "follow_through_min_atr": 1.0,  # move away from extreme by confirmation
    "follow_min_ratio_of_leg": 0.33,  # follow-through must recover part of the leg
}


def iso(ts):
    return ts.astimezone(timezone.utc).isoformat()


def pivots(rows, atr, params=None):
    """Confirmed fractal pivots at the local extreme of ``2*k+1`` bars.

    A pivot at index i is only known at index i+k (``confirmed_idx``).
    With equal extremes the first bar of the plateau wins.
    """
    p = params or PARAMS
    k = p["swing_k"]
    eq = p["equal_atr"]
    out = []
    for i in range(k, len(rows) - k):
        eps = eq * atr[i] if atr[i] else 0.0
        left = rows[i - k : i]
        right = rows[i + 1 : i + 1 + k]
        hi = rows[i].high
        lo = rows[i].low
        if hi >= max(b.high for b in left) - eps and hi > max(
            b.high for b in right
        ) - eps:
            out.append(
                {
                    "idx": i,
                    "ts": iso(rows[i].ts),
                    "side": "high",
                    "price": hi,
                    "confirmed_idx": i + k,
                    "confirmed_ts": iso(rows[i + k].ts),
                    "confirmation_delay_bars": k,
                }
            )
        if lo <= min(b.low for b in left) + eps and lo < min(
            b.low for b in right
        ) + eps:
            out.append(
                {
                    "idx": i,
                    "ts": iso(rows[i].ts),
                    "side": "low",
                    "price": lo,
                    "confirmed_idx": i + k,
                    "confirmed_ts": iso(rows[i + k].ts),
                    "confirmation_delay_bars": k,
                }
            )
    out.sort(key=lambda r: (r["idx"], r["side"]))
    return out


def classify_reversals(rows, atr, pv, params=None):
    """Attach reversal evidence to every pivot and mark meaningful reversals.

    Meaningful = large enough preceding leg + rejection at the extreme +
    visible follow-through within the confirmation window ``k``.
    """
    p = params or PARAMS
    k = p["swing_k"]
    out = []
    for n, piv in enumerate(pv):
        i = piv["idx"]
        rec = dict(piv)
        a = atr[i]
        rec["atr"] = a
        rec["is_reversal"] = False
        rec["reject_reason"] = None
        if a is None or a <= 0:
            rec["reject_reason"] = "no_atr"
            out.append(rec)
            continue
        side = piv["side"]
        price = piv["price"]
        # Prior opposite pivot = the leg into this extreme.
        prior = None
        for q in reversed(pv[:n]):
            if q["side"] != side:
                prior = q
                break
        # Next opposite pivot = the leg after this extreme (retrospective).
        nxt = None
        for q in pv[n + 1 :]:
            if q["side"] != side:
                nxt = q
                break
        rec["prior_opposite_idx"] = prior["idx"] if prior else None
        rec["prior_opposite_ts"] = prior["ts"] if prior else None
        bar = rows[i]
        rng = bar.high - bar.low
        body = abs(bar.close - bar.open)
        upper = bar.high - max(bar.open, bar.close)
        lower = min(bar.open, bar.close) - bar.low
        if side == "high":
            leg_in = (price - prior["price"]) / a if prior else None
            wick = upper
            close_away = (bar.high - bar.close) / rng if rng > 0 else 0.0
            follow = (price - min(rows[j].low for j in range(i + 1, i + k + 1))) / a
            future_swing = (price - nxt["price"]) / a if nxt and nxt["idx"] > i else None
        else:
            leg_in = (prior["price"] - price) / a if prior else None
            wick = lower
            close_away = (bar.close - bar.low) / rng if rng > 0 else 0.0
            follow = (max(rows[j].high for j in range(i + 1, i + k + 1)) - price) / a
            future_swing = (nxt["price"] - price) / a if nxt and nxt["idx"] > i else None
        wick_share = wick / rng if rng > 0 else 0.0
        rec.update(
            {
                "range": rng,
                "body": body,
                "wick_at_extreme": wick,
                "wick_share": wick_share,
                "close_away_share": close_away,
                "body_share": body / rng if rng > 0 else 0.0,
                "leg_in_atr": leg_in,
                "follow_through_atr": follow,
                "future_reversal_swing_atr": future_swing,
                "future_reaches_target_pivot": nxt is not None,
            }
        )
        if wick_share >= p["rejection_wick"] and wick >= body:
            kind = "wick"
        elif close_away >= p["rejection_close_pos"]:
            kind = "body"
        else:
            kind = "inside"
        rec["extreme_kind"] = kind
        reasons = []
        if leg_in is None or leg_in < p["leg_in_min_atr"]:
            reasons.append("leg_small")
        if follow < p["follow_through_min_atr"]:
            reasons.append("no_follow_through")
        if leg_in is not None and follow < p["follow_min_ratio_of_leg"] * leg_in:
            reasons.append("weak_follow_relative_to_leg")
        if not (
            wick_share >= p["rejection_wick"]
            or close_away >= p["rejection_close_pos"]
        ):
            reasons.append("no_rejection")
        rec["is_reversal"] = not reasons
        rec["reject_reason"] = ",".join(reasons) if reasons else None
        out.append(rec)
    return out


def classify_transitions(rows, atr, params=None):
    """Direction changes between adjacent candle bodies and their strength.

    Every colour change is recorded; ``kind`` says how strong it was:
      engulfing  — new body covers the prior body
      strong     — body >= 1 ATR and >= 1.5x prior body
      weak       — body < 0.5x prior body
      no_progress— body not weak, but close does not pass the prior close
      normal     — anything else that closes beyond the prior close
    ``is_notable`` = strong or engulfing with body >= 0.5 ATR.

    This is the older Module 1 strength description. Level marking uses the
    exact A/V/OCL layer in ``levels.py`` and does not filter transitions.
    """
    p = params or PARAMS
    out = []
    for i in range(1, len(rows)):
        prev = rows[i - 1]
        cur = rows[i]
        prev_dir = 1 if prev.close > prev.open else (-1 if prev.close < prev.open else 0)
        cur_dir = 1 if cur.close > cur.open else (-1 if cur.close < cur.open else 0)
        if prev_dir == 0 or cur_dir == 0 or prev_dir == cur_dir:
            continue
        a = atr[i]
        body_cur = abs(cur.close - cur.open)
        body_prev = abs(prev.close - prev.open)
        if cur_dir < 0:
            engulf = cur.open >= prev.close and cur.close <= prev.open
        else:
            engulf = cur.open <= prev.close and cur.close >= prev.open
        closes_beyond = (cur.close < prev.close) if cur_dir < 0 else (cur.close > prev.close)
        if engulf:
            kind = "engulfing"
        elif a and body_cur >= a and body_cur >= 1.5 * body_prev:
            kind = "strong"
        elif body_cur < 0.5 * body_prev:
            kind = "weak"
        elif not closes_beyond:
            kind = "no_progress"
        else:
            kind = "normal"
        level = cur.close
        horizon = min(3, len(rows) - 1 - i)
        if horizon > 0 and a:
            if cur_dir > 0:
                ext = max(rows[j].high for j in range(i + 1, i + 1 + horizon))
                fwd = (ext - level) / a
                failed = any(rows[j].close < cur.low for j in range(i + 1, i + 1 + horizon))
            else:
                ext = min(rows[j].low for j in range(i + 1, i + 1 + horizon))
                fwd = (level - ext) / a
                failed = any(rows[j].close > cur.high for j in range(i + 1, i + 1 + horizon))
        else:
            fwd = None
            failed = None
        out.append(
            {
                "idx": i,
                "ts": iso(cur.ts),
                "transition": "bearish_to_bullish" if cur_dir > 0 else "bullish_to_bearish",
                "kind": kind,
                "is_notable": bool(
                    kind == "strong"
                    or (kind == "engulfing" and a and body_cur >= 0.5 * a)
                ),
                "level": level,
                "bar_extreme": cur.high if cur_dir < 0 else cur.low,
                "prev_close": prev.close,
                "body": body_cur,
                "prev_body": body_prev,
                "body_ratio": body_cur / body_prev if body_prev > 0 else None,
                "body_atr": body_cur / a if a else None,
                "future_follow_through_atr": fwd,
                "future_failed": failed,
            }
        )
    return out


def analyze(rows, params=None):
    """Run all Module 1 detections on a bar series."""
    p = params or PARAMS
    atr = ohlc.atr_series(rows, p["atr_period"])
    pv = pivots(rows, atr, p)
    rev = classify_reversals(rows, atr, pv, p)
    transitions = classify_transitions(rows, atr, p)
    level_layers = level_rules.build_all(rows)
    return {
        "version": VERSION,
        "params": p,
        "atr": atr,
        "pivots": pv,
        "pivot_evidence": rev,
        "reversals": [r for r in rev if r["is_reversal"]],
        "transitions": transitions,
        "levels": level_layers["levels"],
        "ocl": level_layers["ocl"],
        "wick_levels": level_layers["wick_levels"],
    }


def serialize(det, rows):
    """JSON-safe view of detections (drops the raw ATR array)."""
    def ts_only(rec):
        return {k: v for k, v in rec.items() if k not in ("idx", "confirmed_idx")}

    return {
        "version": det["version"],
        "params": det["params"],
        "bars": len(rows),
        "first_ts": iso(rows[0].ts),
        "last_ts": iso(rows[-1].ts),
        "swing_points": [ts_only(r) for r in det["pivots"]],
        "reversal_evidence": [ts_only(r) for r in det["pivot_evidence"]],
        "reversals": [ts_only(r) for r in det["reversals"]],
        "transitions": [ts_only(r) for r in det["transitions"]],
        "levels": det["levels"],
        "ocl": det["ocl"],
        "wick_levels": det["wick_levels"],
    }

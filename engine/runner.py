"""Chronological replay engine for Atlas BTC.

Simulates live deployment: the first 3 days of the dataset are historical
context (all levels mapped), then analysis runs every 15 minutes, with no
look-ahead. Level tracking stays per-bar; candidate evaluation is gated by
the context window and the 15-minute cadence.
"""

import time
import bisect
from datetime import timedelta, datetime, timezone

from perception.m1_adapter import (
    analyze_timeframe,
    atr_at,
    bar_close_ts,
)
from levelkit.helpers import higher_timeframes
from strategies import path1_fresh_av, path2_rejection, path3_breakout, path4_ocl, path5_trendline, path7_mss
from execution.simulator import simulate_trade


TF_ORDER = ["M5", "M15", "H1", "H4"]


def load_timeframes(selected=None):
    selected = selected or TF_ORDER
    out = {}
    for tf in selected:
        try:
            out[tf] = analyze_timeframe(tf)
        except Exception:
            continue
    return out


def _sorted_levels(data):
    return sorted(data["levels"], key=lambda x: x["created_idx"])


def _on_cadence(ts, minutes):
    if ts.second != 0 or ts.microsecond != 0:
        return False
    return (ts.minute % minutes) == 0 and ts.hour * 60 + ts.minute >= 0


def run(all_data, cost_points=5.0, verbose=False, context_days=3, cadence_minutes=15, live=False):
    started = time.perf_counter()
    timings = {}

    t_interaction = time.perf_counter()
    all_candidates = []
    all_signals = []
    all_trades = []

    # Live-style context window: first N days are context only.
    first_ts = min(d["rows"][0].ts for d in all_data.values() if d["rows"])
    context_end = first_ts + timedelta(days=context_days)

    # Pre-sort levels.
    for tf, data in all_data.items():
        data["_levels_sorted"] = _sorted_levels(data)

    # Precompute bar close timestamps for every timeframe (pure caching, the
    # replay decisions are identical).
    close_ts_by_tf = {
        tf: [bar_close_ts(r, tf) for r in d["rows"]]
        for tf, d in all_data.items()
    }
    exec_rows = all_data.get("M5", {}).get("rows")
    if exec_rows is None:
        exec_rows = all_data.get("M15", {}).get("rows", [])
    exec_ts = [r.ts for r in exec_rows]
    h4_rows = all_data.get("H4", {}).get("rows", [])
    h4_close_ts = close_ts_by_tf.get("H4", [])

    for tf in [x for x in TF_ORDER if x in all_data]:
        data = all_data[tf]
        rows = data["rows"]
        close_ts = close_ts_by_tf[tf]
        atr_series = data["atr"]
        levels_sorted = data["_levels_sorted"]
        higher = [h for h in higher_timeframes(tf) if h in all_data]
        notable_idx = {
            t.get("idx") for t in data["det"].get("transitions", [])
            if t.get("is_notable")
        }

        known_this = []
        live_this = []
        known_higher = {h: [] for h in higher}
        live_higher = {h: [] for h in higher}
        higher_ptr = {h: -1 for h in higher}
        level_ptr = -1
        broken = []
        known_price_sorted = []
        known_price_values = []

        for i in range(len(rows)):
            now = close_ts[i]
            atr_i = atr_at(atr_series, i)

            # Advance same-tf known levels (every bar, incremental).
            while level_ptr + 1 < len(levels_sorted) and levels_sorted[level_ptr + 1]["created_idx"] <= i:
                level_ptr += 1
                lv = levels_sorted[level_ptr]
                known_this.append(lv)
                live_this.append(lv)
                pos = bisect.bisect_left(known_price_values, lv["price"])
                known_price_values.insert(pos, lv["price"])
                known_price_sorted.insert(pos, lv)

            # Remove expired from live_this.
            live_this = [lv for lv in live_this if (lv.get("invalidation_idx") is None or lv["invalidation_idx"] >= i)]

            # Advance higher-tf known levels.
            # Execution timeframe is M5 for every setup.
            exec_entry_idx = bisect.bisect_left(exec_ts, now)

            # Soft higher-timeframe bias from H4 closes known up to now.
            htf_bias = 0
            if h4_rows:
                hi = bisect.bisect_right(h4_close_ts, now) - 1
                if hi >= 10:
                    if h4_rows[hi].close > h4_rows[hi - 10].close:
                        htf_bias = 1
                    elif h4_rows[hi].close < h4_rows[hi - 10].close:
                        htf_bias = -1
                    else:
                        htf_bias = 0

            # H1 market-structure bias (swing highs/lows).
            structure_bias = 0
            if "H1" in all_data:
                h1_rows = all_data["H1"]["rows"]
                h1_close = close_ts_by_tf.get("H1", [])
                hi1 = bisect.bisect_right(h1_close, now) - 1
                if hi1 >= 20:
                    start = max(2, hi1 - 30)
                    highs = []
                    lows = []
                    for j in range(start, hi1 - 1):
                        if j + 2 > hi1:
                            break
                        if h1_rows[j].high >= h1_rows[j-1].high and h1_rows[j].high >= h1_rows[j-2].high and h1_rows[j].high >= h1_rows[j+1].high and h1_rows[j].high >= h1_rows[j+2].high:
                            highs.append(h1_rows[j].high)
                        if h1_rows[j].low <= h1_rows[j-1].low and h1_rows[j].low <= h1_rows[j-2].low and h1_rows[j].low <= h1_rows[j+1].low and h1_rows[j].low <= h1_rows[j+2].low:
                            lows.append(h1_rows[j].low)
                    if len(highs) >= 2 and len(lows) >= 2:
                        if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
                            structure_bias = 1
                        elif highs[-1] < highs[-2] and lows[-1] < lows[-2]:
                            structure_bias = -1

            all_known = list(known_this)
            all_live = list(live_this)
            for h in higher:
                hdata = all_data[h]
                hrows = hdata["rows"]
                hclose = close_ts_by_tf[h]
                while higher_ptr[h] + 1 < len(hrows) and hclose[higher_ptr[h] + 1] <= now:
                    higher_ptr[h] += 1
                hi = higher_ptr[h]
                hlevels = hdata["_levels_sorted"]
                while len(known_higher[h]) < len(hlevels) and hlevels[len(known_higher[h])]["created_idx"] <= hi:
                    lv = hlevels[len(known_higher[h])]
                    known_higher[h].append(lv)
                    live_higher[h].append(lv)
                    pos = bisect.bisect_left(known_price_values, lv["price"])
                    known_price_values.insert(pos, lv["price"])
                    known_price_sorted.insert(pos, lv)
                live_higher[h] = [lv for lv in live_higher[h] if (lv.get("invalidation_idx") is None or lv["invalidation_idx"] >= hi)]
                all_known.extend(known_higher[h])
                all_live.extend(live_higher[h])

            # Context window: skip decisions in first N days.
            if now < context_end:
                continue
            # Cadence: only evaluate on 15-minute grid.
            if not _on_cadence(now, cadence_minutes):
                continue
            if atr_i is None:
                continue

            higher_live = [lv for h in higher for lv in live_higher[h]]
            # HTF POI: decision price within 1 ATR of a higher-timeframe level.
            htf_poi = False
            if atr_i and atr_i > 0 and higher_live:
                try:
                    dist = min(abs(rows[i].close - lv["price"]) for lv in higher_live)
                    htf_poi = dist <= 1.0 * atr_i
                except Exception:
                    htf_poi = False
            ctx = {
                "tf": tf,
                "rows": rows,
                "i": i,
                "now": now,
                "atr": atr_i,
                "levels_this_tf": live_this,
                "higher_levels": higher_live,
                "htf_poi": htf_poi,
                "all_levels": all_known,
                "all_levels_sorted": known_price_sorted,
                "all_prices_sorted": known_price_values,
                "broken_levels": broken,
                "exec_rows": exec_rows,
                "exec_entry_idx": exec_entry_idx,
                "htf_bias": htf_bias,
                "structure_bias": structure_bias,
                "momentum": i in notable_idx,
            }

            cands = []
            if tf != "H4":
                cands.extend(path1_fresh_av.evaluate(ctx))
                cands.extend(path2_rejection.evaluate(ctx))
                cands.extend(path3_breakout.evaluate(ctx))
                cands.extend(path4_ocl.evaluate(ctx))
                cands.extend(path5_trendline.evaluate(ctx))
                cands.extend(path7_mss.evaluate(ctx))
            for c in cands:
                c["tf"] = tf
            all_candidates.extend(cands)

        # Deduplicate events within this timeframe.
        by_bar = {}
        for c in [x for x in all_candidates if x["tf"] == tf]:
            by_bar.setdefault(c["decision_idx"], []).append(c)

        tf_signals = []
        for bar_idx, group in by_bar.items():
            buckets = {}
            for c in group:
                sp = c.get("structure_price")
                if sp is None:
                    sp = c["entry_price"]
                bucket_key = (c["direction"], round(sp / max(c["atr"], 1e-9), 1))
                buckets.setdefault(bucket_key, []).append(c)
            for bucket_key, items in buckets.items():
                if len(items) == 1:
                    chosen = items[0]
                else:
                    chosen = max(items, key=lambda x: (x["rr"], -x["risk"]))
                    for c in items:
                        if c is not chosen:
                            c["rejection_reason"] = "duplicate_event"
                if chosen.get("rejection_reason") is None:
                    tf_signals.append(chosen)

        # Simulate trades.
        t_trade = time.perf_counter()
        exec_rows = all_data.get("M5", {}).get("rows", rows)
        for sig in tf_signals:
            # Honest execution: place the order on the bar after the decision
            # boundary. With live=True, return a pending plan (no future bars).
            trade = simulate_trade(sig, exec_rows, cost_points=cost_points, live=live)
            if trade is not None:
                sig["trade"] = trade
                all_trades.append(sig)
        timings.setdefault("trade_replay_seconds", 0.0)
        timings["trade_replay_seconds"] += time.perf_counter() - t_trade

        all_signals.extend(tf_signals)

    timings["interaction_and_signal_seconds"] = time.perf_counter() - t_interaction
    timings["total_seconds"] = time.perf_counter() - started
    return {
        "all_data": all_data,
        "candidates": all_candidates,
        "signals": all_signals,
        "trades": all_trades,
        "timings": timings,
    }
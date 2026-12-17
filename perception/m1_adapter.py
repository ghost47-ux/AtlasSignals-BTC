"""Adapter around the locked M1_V4 implementation.

This module imports M1_V4 without changing it. It only adds timing and
availability information needed by the trading engine.
"""

import os
import sys
from datetime import timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M1_DIR = os.path.join(ROOT, "m1_v4")
if M1_DIR not in sys.path:
    sys.path.insert(0, M1_DIR)

import ohlc  # noqa: E402
import structures  # noqa: E402
import levels as level_rules  # noqa: E402


TF_SECONDS = ohlc.TF_SECONDS


def bar_close_ts(bar, tf):
    return bar.ts + timedelta(seconds=TF_SECONDS[tf])


def analyze_timeframe(tf):
    rows = ohlc.load_series(tf)
    det = structures.analyze(rows)
    levels = []
    layer_specs = [
        ("body", det["levels"]),
        ("ocl", det["ocl"]),
        ("wick", det["wick_levels"]),
    ]
    for layer, records in layer_specs:
        for rec in records:
            created_idx = rec["created_idx"]
            inv_idx = rec.get("invalidation_idx")
            item = dict(rec)
            item["layer"] = layer
            item["tf"] = tf
            item["uid"] = f"{tf}:{layer}:{rec['id']}"
            item["avail_ts"] = bar_close_ts(rows[created_idx], tf)
            if inv_idx is None:
                item["invalidation_avail_ts"] = None
            else:
                item["invalidation_avail_ts"] = bar_close_ts(rows[inv_idx], tf)
            # Preserve M1 visual start as original anchor.
            item["original_start_ts"] = rec["start_ts"]
            levels.append(item)
    return {
        "tf": tf,
        "rows": rows,
        "det": det,
        "levels": levels,
        "atr": det["atr"],
    }


def body_contains(bar, price):
    return level_rules.body_contains(bar, price)


def level_live(level, as_of_ts):
    inv = level.get("invalidation_avail_ts")
    if inv is None:
        return level["avail_ts"] <= as_of_ts
    return level["avail_ts"] <= as_of_ts < inv


def known_levels(levels, as_of_ts):
    return [lv for lv in levels if lv["avail_ts"] <= as_of_ts]


def live_levels(levels, as_of_ts):
    return [lv for lv in levels if level_live(lv, as_of_ts)]


def atr_at(atr_series, idx):
    if idx < 0 or idx >= len(atr_series):
        return None
    value = atr_series[idx]
    if value is None or value <= 0:
        return None
    return value

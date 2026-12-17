"""OHLC loading, timeframe helpers and basic measurements.

This module is the only place that reads data files. It never changes them.
Only OHLC is used. Any ``volume`` column in a CSV is ignored.
"""

import csv
import os
from collections import namedtuple
from datetime import datetime, timezone

Bar = namedtuple("Bar", "ts open high low close")

LAB_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(LAB_DIR)

# Source folders relative to the project root. Read-only.
SOURCE_DIRS = [
    ("nov_2026", os.path.join(PROJECT_ROOT, "probe_data", "nov_2026")),
    ("recent", os.path.join(PROJECT_ROOT, "cache", "recent")),
]

# File stem per timeframe. The timeframe is verified from the timestamps,
# never taken from the file name alone.
TF_FILES = {
    "M5": "BTCUSD_5min.csv",
    "M15": "BTCUSD_15min.csv",
    "H1": "BTCUSD_1h.csv",
    "H4": "BTCUSD_4h.csv",
}

TF_SECONDS = {
    "M1": 60,
    "M5": 300,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14400,
    "D1": 86400,
    "W1": 604800,
}


def parse_ts(text):
    """Parse an ISO timestamp and require UTC."""
    ts = datetime.fromisoformat(text)
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def load_csv(path):
    """Read one OHLC CSV. Extra columns (volume) are ignored."""
    rows = []
    with open(path, newline="") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            rows.append(
                Bar(
                    parse_ts(raw["datetime"]),
                    float(raw["open"]),
                    float(raw["high"]),
                    float(raw["low"]),
                    float(raw["close"]),
                )
            )
    return rows


def timeframe_from_spacing(rows):
    """Return (label, median_seconds) from the observed bar spacing."""
    if len(rows) < 3:
        return "UNKNOWN", None
    deltas = sorted(
        (rows[i + 1].ts - rows[i].ts).total_seconds() for i in range(len(rows) - 1)
    )
    median = deltas[len(deltas) // 2]
    for label, seconds in TF_SECONDS.items():
        if median == seconds:
            return label, median
    return "UNKNOWN", median


def load_source(source_name, timeframe):
    """Load one timeframe from one source folder."""
    for name, folder in SOURCE_DIRS:
        if name == source_name:
            return load_csv(os.path.join(folder, TF_FILES[timeframe]))
    raise KeyError(source_name)


def load_series(timeframe, dedupe_boundary=True):
    """Load one timeframe across all source folders, chronological.

    Overlapping boundary bars must agree exactly in OHLC. A conflict raises,
    because silently choosing one copy would corrupt the record.
    """
    merged = {}
    for name, folder in SOURCE_DIRS:
        path = os.path.join(folder, TF_FILES[timeframe])
        if not os.path.exists(path):
            continue
        for bar in load_csv(path):
            if bar.ts in merged:
                old = merged[bar.ts]
                if (old.open, old.high, old.low, old.close) != (
                    bar.open,
                    bar.high,
                    bar.low,
                    bar.close,
                ):
                    raise ValueError(f"OHLC conflict at {bar.ts.isoformat()}")
                if not dedupe_boundary:
                    raise ValueError(f"duplicate bar at {bar.ts.isoformat()}")
            else:
                merged[bar.ts] = bar
    return [merged[ts] for ts in sorted(merged)]


def true_ranges(rows):
    out = []
    for i, bar in enumerate(rows):
        if i == 0:
            out.append(bar.high - bar.low)
        else:
            prev_close = rows[i - 1].close
            out.append(
                max(
                    bar.high - bar.low,
                    abs(bar.high - prev_close),
                    abs(bar.low - prev_close),
                )
            )
    return out


def atr_series(rows, period=14):
    """Wilder ATR. None until ``period`` true ranges exist."""
    tr = true_ranges(rows)
    out = [None] * len(rows)
    if len(rows) < period:
        return out
    first = sum(tr[:period]) / period
    out[period - 1] = first
    prev = first
    for i in range(period, len(rows)):
        prev = (prev * (period - 1) + tr[i]) / period
        out[i] = prev
    return out


def slice_rows(rows, start, end):
    """Inclusive UTC slice by datetime."""
    return [b for b in rows if start <= b.ts <= end]


def index_window(rows, start, end):
    """Return [first, last] index range for an inclusive UTC window."""
    idx = [i for i, b in enumerate(rows) if start <= b.ts <= end]
    if not idx:
        return None
    return idx[0], idx[-1]

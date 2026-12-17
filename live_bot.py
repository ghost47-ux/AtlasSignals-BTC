"""live_bot.py — live 15-minute analysis cycle for the M1_V4 level engine.

DATA HYDRATION
==============
The deployment configuration is unchanged: ``bybit_connector.update_all_caches``
fetches closed candles (Bybit first, Twelve Data fallback with key rotation from
``trading_engine/config.py``) and writes the rolling cache files into
``ATLAS_CACHE_DIR``. This module points the locked M1_V4 loader at those cache
files without editing the loader.

SIGNAL RULE (the 70% WR holdout combination)
============================================
Only approved setups that pass every rule are emitted:
  • rr <= 3
  • confidence >= 75
  • at most 4 emitted setups per path per UTC day
  • at most 15 emitted setups per UTC day
  • minimum rr 1.2 (already enforced by the strategy geometry gate)

A 15-minute cycle evaluates the newest fully confirmable decision boundary.
The local engine confirms every setup with the M5 entry candle that starts at
the decision boundary and closes five minutes later, so the newest boundary
with a closed confirmation candle is boundary - 5 min at a tick on
boundary + 5 min. Schedule the cron at :06/:21/:36/:51 UTC (every 15 minutes,
6 minutes after each boundary) so the just-closed candle is already published.
Each cycle emits at most one setup: the best approved candidate for that
boundary (highest confidence, then highest rr). A setup is rejected as stale if
the M5 confirmation bar already touched its SL or TP. The emitted order is a
LIMIT at the boundary price with a 5-minute time-to-live.

SIGNAL OUTPUT
=============
The emitted dict keeps every field the relay and the old engine contract use
(``direction``, ``entry_price``, ``stop_loss``, ``take_profit``,
``opportunity_score``, ``confidence``, ``setup_scenario``, ``setup_tier``,
``main_regime``, ``sub_classifier``, ``bar_time``, ``execution_type``,
``order_type``, ``position_size``, ``r_prob``, ``c_prob``, ``tradeability`` and
the flag/label fields), plus the engine detail (``tf``, ``path``, ``rr``,
``entry_type``, ``reasoning``, levels, etc.).
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

_ROOT = Path(__file__).parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from bybit_connector import (  # noqa: E402
    CACHE_FILE_MAP,
    is_market_hours,
    update_all_caches,
)

logger = logging.getLogger("live_bot")

# ─── SIGNAL RULE (70% WR holdout combination) ────────────────────────────────
MAX_PER_PATH_PER_DAY = 4
MAX_TOTAL_PER_DAY = 15
MAX_RR = 3.0
MIN_RR = 1.2
MIN_CONFIDENCE = 75
COST_POINTS = 5.0
CONTEXT_DAYS = 3

# Number of minutes after a 15-minute boundary before the local engine has the
# closed M5 candle it reads for that boundary. The entry/confirmation candle
# (M5 bar that starts at the boundary) closes at boundary + 5 min. The engine
# no longer needs the following M5 bar, so boundary + 5 min is the earliest
# time a setup for that boundary can be confirmed.
BOUNDARY_CONFIRM_DELAY_MIN = 5

# An unfilled entry limit is cancelled after the next M5 bar (5 minutes).
ORDER_TTL_MIN = 5

PATHS = ("path1_fresh_av", "path2_rejection", "path3_breakout", "path4_ocl")


class BotState:
    """Thread-safe state shared with the FastAPI entry point."""

    def __init__(self):
        self._lock = threading.RLock()
        self.reset()

    def reset(self):
        with self._lock:
            self.status = "STARTING"
            self.last_hydration = None
            self.last_signal_time = None
            self.last_signal_bar_time = None
            self.last_15m_bar = None
            self.current_signal = None
            self.current_exec_plan = None
            self.recent_signals = []
            self.error_count = 0
            self.session_date = None
            self.bars_analyzed_today = 0
            self.data_freshness = {}
            self.last_order_result = None
            self.last_analysis_15m = None

    def set_status(self, status: str):
        with self._lock:
            self.status = status

    def record_hydration(self, freshness: dict):
        with self._lock:
            self.last_hydration = datetime.now(timezone.utc)
            self.data_freshness = freshness

    def record_signal(self, signal: dict, trigger_15m: Optional[datetime] = None):
        with self._lock:
            now = datetime.now(timezone.utc)
            self.current_signal = dict(signal)
            self.current_exec_plan = None
            self.last_analysis_15m = trigger_15m
            bar_time = signal.get("bar_time")
            is_new_bar = bar_time != self.last_signal_bar_time
            if is_new_bar:
                self.last_signal_time = bar_time
                self.last_signal_bar_time = bar_time
                entry = {**self.current_signal, "received_at": now, "trigger_15m": trigger_15m}
                self.recent_signals = [entry] + self.recent_signals[:19]

    def clear_signal(self, trigger_15m: Optional[datetime] = None):
        with self._lock:
            self.current_signal = None
            self.current_exec_plan = None
            self.last_analysis_15m = trigger_15m

    def record_15m_bar(self, bar_time, bars_today: int):
        with self._lock:
            self.last_15m_bar = bar_time
            self.bars_analyzed_today = bars_today

    def increment_errors(self):
        with self._lock:
            self.error_count += 1

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "status": self.status,
                "last_hydration": self.last_hydration,
                "last_signal_time": self.last_signal_time,
                "last_signal_bar_time": self.last_signal_bar_time,
                "last_15m_bar": self.last_15m_bar,
                "current_signal": self.current_signal,
                "current_exec_plan": self.current_exec_plan,
                "recent_signals": list(self.recent_signals),
                "error_count": self.error_count,
                "session_date": self.session_date,
                "bars_analyzed_today": self.bars_analyzed_today,
                "data_freshness": dict(self.data_freshness),
                "last_order_result": self.last_order_result,
                "last_analysis_15m": self.last_analysis_15m,
            }


bot_state = BotState()
_PIPELINE_LOCK = threading.RLock()
_LAST_BOUNDARY = None


# ─── CACHE PATHS → LOCKED M1_V4 LOADER ───────────────────────────────────────

def _configure_loader():
    """Point the locked M1_V4 OHLC loader at the hydrated live cache files."""
    from perception import m1_adapter as m1a

    cache_dir = str(Path(CACHE_FILE_MAP["15min"]).parent)
    tf_files = {
        "M5": Path(CACHE_FILE_MAP["5min"]).name,
        "M15": Path(CACHE_FILE_MAP["15min"]).name,
        "H1": Path(CACHE_FILE_MAP["1h"]).name,
        "H4": Path(CACHE_FILE_MAP["4h"]).name,
    }
    m1a.ohlc.SOURCE_DIRS = [("live", cache_dir)]
    m1a.ohlc.TF_FILES = tf_files


# ─── HYDRATION ───────────────────────────────────────────────────────────────

def _hydration_cycle():
    """Refresh all four cache files (Bybit first, Twelve Data fallback)."""
    import pandas as pd

    with _PIPELINE_LOCK:
        bot_state.set_status("HYDRATING")
        logger.info("[Hydration] Refreshing market data (Bybit BTCUSDT -> Twelve Data fallback) ...")
        try:
            cache_results = update_all_caches()
            freshness = {}
            for tf, path in cache_results.items():
                if path and Path(path).exists():
                    df = pd.read_csv(path, usecols=["datetime"])
                    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
                    freshness[tf] = df["datetime"].max().to_pydatetime()
            bot_state.record_hydration(freshness)
            logger.info(
                "[Hydration] Done. Freshness: "
                + " | ".join(
                    f"{k}: {v.strftime('%Y-%m-%d %H:%M') if v else 'N/A'}"
                    for k, v in freshness.items()
                )
            )
            return freshness
        except Exception as exc:
            logger.error(f"[Hydration] Failed: {exc}")
            bot_state.increment_errors()
            return {}


# ─── BOUNDARY & SIGNAL RULE ──────────────────────────────────────────────────

def _parse_ts(value) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(str(value))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _latest_evaluable_boundary(now: Optional[datetime] = None) -> datetime:
    """Newest 15-minute boundary whose M5 confirmation candle is closed."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=BOUNDARY_CONFIRM_DELAY_MIN)
    epoch = cutoff.replace(hour=0, minute=0, second=0, microsecond=0)
    minutes = int((cutoff - epoch).total_seconds() // 60)
    return epoch + timedelta(minutes=(minutes // 15) * 15)


def _passes_rule(signal: dict) -> bool:
    try:
        rr = float(signal.get("rr", 0.0))
        confidence = float(signal.get("confidence", 0.0))
    except (TypeError, ValueError):
        return False
    if "trade" not in signal:
        return False
    if rr < MIN_RR or rr > MAX_RR:
        return False
    if confidence < MIN_CONFIDENCE:
        return False
    return True


def _select_boundary_signal(signals: list, boundary: datetime) -> Optional[dict]:
    """Apply the 70% combo rule and return the setup for ``boundary``.

    The daily caps are applied chronologically to the one emitted setup per
    15-minute boundary: at each boundary the best approved setup under the
    current path/total counts is emitted. This is causal (no future data) and
    deterministic, so re-running a boundary gives the same answer.
    """
    eligible = []
    for sig in signals:
        if not _passes_rule(sig):
            continue
        dts = _parse_ts(sig["decision_ts"])
        if dts > boundary or dts.date() != boundary.date():
            continue
        eligible.append(sig)

    by_boundary = defaultdict(list)
    for sig in eligible:
        by_boundary[_parse_ts(sig["decision_ts"])].append(sig)

    path_counts = defaultdict(int)
    total = 0
    chosen_at_boundary = None
    for ts in sorted(by_boundary):
        candidates = sorted(
            by_boundary[ts],
            key=lambda s: (
                -float(s["confidence"]),
                -float(s["rr"]),
                s.get("tf", ""),
                s.get("path", ""),
                s.get("direction", ""),
                s.get("candidate_id", ""),
            ),
        )
        pick = None
        for cand in candidates:
            path = cand.get("path", "")
            if path_counts[path] < MAX_PER_PATH_PER_DAY and total < MAX_TOTAL_PER_DAY:
                pick = cand
                break
        if pick is None:
            continue
        path_counts[pick.get("path", "")] += 1
        total += 1
        if ts == boundary:
            chosen_at_boundary = pick
    return chosen_at_boundary


# ─── SIGNAL DICT (old engine contract + new engine detail) ───────────────────

def _order_type(candidate: dict, market_price: float) -> str:
    """Classify the order from entry vs the current price (ATR-scaled band).

    ``market_price`` is the confirmation close, not the older decision close.
    A quote at the live price is a MARKET order. A quote on the retrace side
    is a resting LIMIT; on the breakout side it is a STOP. The ATR-scaled band
    is the old engine's "at the tape" tolerance.
    """
    entry = float(candidate["entry_price"])
    direction = str(candidate["direction"]).upper()
    atr = float(candidate.get("atr") or 0.0)
    band = 0.02 * atr if atr > 0 else max(0.02, entry * 1e-5)
    if abs(entry - market_price) <= band:
        return "MARKET"
    if direction == "BUY":
        return "LIMIT" if entry < market_price else "STOP"
    return "LIMIT" if entry > market_price else "STOP"


def _build_signal(candidate: dict, all_data: dict) -> dict:
    tf = candidate["tf"]
    rows = all_data[tf]["rows"]
    decision_idx = int(candidate["decision_idx"])
    decision_close = float(rows[decision_idx].close)

    m5_rows = all_data.get("M5", {}).get("rows", rows)
    entry_idx = int(candidate["entry_idx"])
    confirmation_bar = m5_rows[entry_idx]
    confirmation_close = float(confirmation_bar.close)

    direction = "LONG" if str(candidate["direction"]).upper() == "BUY" else "SHORT"
    confidence = int(round(float(candidate["confidence"])))
    opportunity_score = round(confidence / 100.0, 4)
    order_type = _order_type(candidate, confirmation_close)
    entry_type = str(candidate.get("entry_type", ""))

    htf_bias = int(candidate.get("htf_bias", 0) or 0)
    if htf_bias > 0:
        main_regime = "TRENDING_UP"
    elif htf_bias < 0:
        main_regime = "TRENDING_DOWN"
    else:
        main_regime = "RANGING"
    aligned = (direction == "LONG" and htf_bias > 0) or (direction == "SHORT" and htf_bias < 0)
    if htf_bias == 0:
        sub_classifier = "HTF_NEUTRAL"
    elif aligned:
        sub_classifier = "HTF_ALIGNED"
    else:
        sub_classifier = "HTF_OPPOSED"

    decision_ts = _parse_ts(candidate["decision_ts"])
    entry_ts = str(candidate.get("entry_ts", decision_ts.isoformat()))
    setup_path = str(candidate.get("path", "UNKNOWN"))

    signal = {
        # ── old engine required fields (relay + display contract) ──
        "direction": direction,
        "entry_price": float(candidate["entry_price"]),
        "stop_loss": float(candidate["sl"]),
        "take_profit": float(candidate["tp"]),
        "opportunity_score": opportunity_score,
        "confidence": confidence,
        "setup_tier": "A" if confidence >= 85 else "B",
        "setup_scenario": setup_path,
        "setup_path": setup_path,
        "main_regime": main_regime,
        "sub_classifier": sub_classifier,
        "bar_time": decision_ts,
        "execution_type": order_type,
        "exec_kind": order_type,
        "order_type": order_type,
        "limit_price": float(candidate["entry_price"]) if order_type == "LIMIT" else None,
        "order_expiry_minutes": ORDER_TTL_MIN,
        "confirmation_ts": confirmation_bar.ts.isoformat(),
        "confirmation_close": confirmation_close,
        "entry_type": entry_type,
        "position_size": 1.0,
        "tradeability": opportunity_score,
        "r_prob": None,
        "c_prob": None,
        "sweep_type": "",
        "sweep_reclaim": False,
        "exhaustion_flipped": False,
        "exhaustion_detected": False,
        "rejection_label": "",
        "momentum_label": "MOMENTUM_NOTABLE" if candidate.get("momentum") else "",
        "expansion_label": "",
        # ── new engine detail ──
        "candidate_id": candidate.get("candidate_id"),
        "path": setup_path,
        "tf": tf,
        "rr": float(candidate["rr"]),
        "risk": float(candidate["risk"]),
        "reward": float(candidate["reward"]),
        "atr": float(candidate["atr"]) if candidate.get("atr") is not None else None,
        "body_atr": float(candidate.get("body_atr", 0.0)),
        "chase_atr": float(candidate.get("chase_atr", 0.0)),
        "level_ids": list(candidate.get("level_ids", [])),
        "level_layer": candidate.get("level_layer", ""),
        "structure_price": candidate.get("structure_price"),
        "htf_bias": htf_bias,
        "momentum": bool(candidate.get("momentum")),
        "reasoning": candidate.get("reasoning", ""),
        "decision_ts": decision_ts.isoformat(),
        "entry_ts": entry_ts,
        "decision_close": decision_close,
        "entry_bar_confirms": bool(candidate.get("entry_bar_confirms")),
    }
    return signal


# ─── ANALYSIS CYCLE ──────────────────────────────────────────────────────────

def _run_analysis_cycle(trigger_15m: Optional[datetime] = None):
    """Run one 15-minute analysis cycle and publish the chosen setup."""
    with _PIPELINE_LOCK:
        return _run_analysis_cycle_locked(trigger_15m)


def _run_analysis_cycle_locked(trigger_15m: Optional[datetime] = None):
    global _LAST_BOUNDARY

    bot_state.set_status("ANALYSING")
    try:
        _configure_loader()
        from engine.runner import load_timeframes, run

        boundary = _latest_evaluable_boundary()
        logger.info(f"[Engine] 15M analysis cycle | decision boundary={boundary.isoformat()}")

        all_data = load_timeframes()
        if not all_data:
            logger.error("[Engine] No hydrated cache data available.")
            bot_state.clear_signal(trigger_15m=boundary)
            bot_state.set_status("DATA_ERROR")
            bot_state.increment_errors()
            return None

        result = run(all_data, cost_points=COST_POINTS, context_days=CONTEXT_DAYS, live=True)
        chosen = _select_boundary_signal(result["signals"], boundary)
        _LAST_BOUNDARY = boundary

        latest_15m = boundary
        today = boundary.date()
        m15_rows = all_data.get("M15", {}).get("rows", [])
        bars_today = sum(1 for r in m15_rows if r.ts.date() == today)

        if chosen is None:
            logger.info(f"[Engine] No approved setup for boundary={boundary.isoformat()}")
            bot_state.clear_signal(trigger_15m=latest_15m)
            bot_state.record_15m_bar(latest_15m, bars_today)
            bot_state.set_status("MONITORING")
            return None

        signal = _build_signal(chosen, all_data)
        logger.info(
            "[Engine] ✅ Setup: %s %s %s @ %.2f | SL %.2f | TP %.2f | RR %.2f | confidence=%d | %s"
            % (
                signal["direction"],
                signal["order_type"],
                signal["setup_path"],
                signal["entry_price"],
                signal["stop_loss"],
                signal["take_profit"],
                signal["rr"],
                signal["confidence"],
                signal["tf"],
            )
        )
        bot_state.record_signal(signal, trigger_15m=latest_15m)
        bot_state.record_15m_bar(latest_15m, bars_today)
        bot_state.set_status("SIGNAL_ACTIVE")
        return signal
    except Exception as exc:
        logger.exception(f"[Engine] Analysis cycle failed: {exc}")
        bot_state.increment_errors()
        bot_state.set_status("ERROR")
        return None

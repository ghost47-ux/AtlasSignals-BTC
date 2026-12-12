"""Line tracer for one decision bar: shows the last executed lines before a
None return, so the silent reject of the with-trend join is located exactly."""
from __future__ import annotations
import io, sys, warnings
from contextlib import redirect_stdout

import pandas as pd

warnings.filterwarnings("ignore")

from probe_replay import _load_raw
from trading_engine.live_context import prepare_live_context, last_registry
from trading_engine.state_memory import MarketMemory
from trading_engine import opportunity as opp
from trading_engine.config import PERCEPTION as PCFG

day = sys.argv[1] if len(sys.argv) > 1 else "2026-12-09"
hhmm = sys.argv[2] if len(sys.argv) > 2 else "11:00"

raw = _load_raw("cache/recent")
r15 = raw["15min"].reset_index(drop=True)
mask = (r15["datetime"].dt.strftime("%Y-%m-%d") == day) & \
       (r15["datetime"].dt.strftime("%H:%M") == hhmm)
gidx = int(r15.index[mask][0])
as_of = r15["datetime"].iloc[gidx]
with redirect_stdout(io.StringIO()):
    df, htf = prepare_live_context(raw["15min"], raw["1h"], raw["4h"],
                                   raw["5min"], as_of=as_of)
reg = last_registry()
i = len(df) - 1
warm = max(int(PCFG["warmup_bars"]), 8)
recs = [dict(bar_idx=j, bar_time=df["datetime"].iloc[j],
             main_regime=str(df["main_regime"].iloc[j]),
             sub_classifier=str(df["sub_classifier"].iloc[j]),
             regime_score=float(df["regime_score"].iloc[j]),
             session_label=str(df["session_label"].iloc[j])
                          if "session_label" in df.columns else "default")
        for j in range(len(df)) if j >= warm]
med = float(htf.iloc[-96:].median())
print("bar", as_of, "close", float(df["close"].iloc[-1]),
      "atr", float(df["atr"].iloc[-1]), "mkt", df["mkt_mode"].iloc[-1])
print("recs", len(recs), "i", i)

hist = []


def _tracer(frame, event, arg):
    if frame.f_code.co_filename.endswith("opportunity.py"):
        if event == "line":
            hist.append((frame.f_code.co_name, frame.f_lineno))
        elif event == "return" and frame.f_code.co_name in (
                "_select_daily_trade_core", "_apply_range_geometry"):
            print("RETURN", frame.f_code.co_name, "->",
                  "None" if arg is None else "dict")
    return _tracer


mem = MarketMemory()
_og = opp._final_rr_gate


def _traced(trade, frame, memory=None, _seen={}):
    out = _og(trade, frame, memory)
    if isinstance(trade, dict):
        print("GATE", trade.get("bar_idx"), trade.get("setup_path"),
              trade.get("direction"), trade.get("entry_price"),
              trade.get("stop_loss"), trade.get("take_profit"),
              "join=" + str(bool(trade.get("trend_join"))),
              "->", "PASS" if out else "DROP")
        for _k in ("enh_note", "reprice_note", "level_geometry",
                   "order_mode", "honesty_note", "gen_note", "entry_kind"):
            if trade.get(_k):
                print("   ", _k, "=", str(trade.get(_k))[:220])
    return out


opp._final_rr_gate = _traced
sys.settrace(_tracer)
try:
    out = opp.select_daily_trade(day_records=recs, df=df, htf_slope_pct=med,
                                 analysis_bar_idx=i, memory=mem,
                                 registry=reg)
finally:
    sys.settrace(None)
print("RESULT", None if out is None else
      {k: out.get(k) for k in ("setup_path", "direction", "entry_price",
                               "stop_loss", "take_profit", "execution_type")})
print("--- last 40 executed _select_daily_trade_core lines")
for name, ln in [h for h in hist if h[0] == "_select_daily_trade_core"][-40:]:
    print(f"{ln:6d} {name}")
print("--- last 15 executed _final_rr_gate lines")
for name, ln in [h for h in hist if h[0] == "_final_rr_gate"][-15:]:
    print(f"{ln:6d} {name}")
print("--- last 25 defects")
for d in mem.defect_log[-25:]:
    print("  ", str(d.get("defect") if isinstance(d, dict) else d)[:150])

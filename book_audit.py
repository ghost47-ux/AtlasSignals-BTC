"""POSITION-BOOK AUDIT — is the book keeping phantom trades open?

For every decision bar of a day this replays the real engine and asks two
independent questions about the global position book:

  book_live : what `memory.position_live()` says (this is what vetoes the
              opposite direction)
  tape_live : what the real OCHL says (was SL or TP actually hit between the
              recorded signal bar and this bar?)

A row where they differ is a phantom: the book keeps a dead trade open and
refuses every opposite setup while it does.  Every refusal it caused is
counted from the defect log ("BOOK: refusing", "SAME-CAMPAIGN STACK").

Usage:  python book_audit.py 2026-12-08 2026-12-09
Writes: results/book_audit/<day>.jsonl  and  results/book_audit/<day>.json
"""
from __future__ import annotations
import io, json, os, sys, time, warnings
from contextlib import redirect_stdout
from pathlib import Path
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")


def run_day(day):
    raw = probe_load()
    H, L, C, O, DTS = raw["H"], raw["L"], raw["C"], raw["O"], raw["DTS"]
    r15 = raw["r15"]
    from trading_engine.opportunity import select_daily_trade
    from trading_engine.state_memory import MarketMemory
    from trading_engine.live_context import prepare_live_context, last_registry
    from trading_engine.config import PERCEPTION as PCFG
    from trading_engine.live_context import CONTEXT as _CTX
    PBARS = int(_CTX["primary_bars"])
    pos = np.flatnonzero(r15["datetime"].dt.strftime("%Y-%m-%d").to_numpy() == day).tolist()
    if not pos:
        return [], dict(day=day, error="no bars")
    day_end = pos[-1]
    warm = max(int(PCFG["warmup_bars"]), 8)
    cap = int(PCFG.get("primary_warmup_bars", 864))
    offset = max(0, (day_end + 1) - cap)
    # Build a registry snapshot for every decision in the target day. Its
    # keys use the expected warm-up frame offset; adjust below if history is
    # shorter than the configured warm-up.
    expected_offset = max(0, day_end + 1 - int(_CTX["primary_warmup_bars"]))
    local_pos = {int(g) - expected_offset for g in pos
                 if int(g) >= expected_offset}
    with redirect_stdout(io.StringIO()):
        ctx = prepare_live_context(raw["raw"]["15min"], raw["raw"]["1h"],
                                   raw["raw"]["4h"], raw["raw"]["5min"],
                                   as_of=r15["datetime"].iloc[day_end],
                                   snapshot_bars=local_pos,
                                   state_horizon_bars=max(1, PBARS - 1),
                                   keep_full_frame=True)
    df_full, htf_full = ctx
    reg_full = last_registry()
    # the warm-up cap trims the head; re-derive the offset from the frame and
    # verify it on the timestamps (never assume the cap was reached)
    offset = day_end + 1 - len(df_full)
    _dts = pd.to_datetime(df_full["datetime"]).to_numpy()
    _raw_dts = pd.to_datetime(r15["datetime"]).iloc[offset:day_end + 1].to_numpy()
    assert bool((_dts == _raw_dts).all()), "offset drift"
    recs_full = []
    for j in range(warm, len(df_full)):
        recs_full.append(dict(bar_idx=j, bar_time=df_full["datetime"].iloc[j],
                              main_regime=str(df_full["main_regime"].iloc[j]),
                              sub_classifier=str(df_full["sub_classifier"].iloc[j]),
                              regime_score=float(df_full["regime_score"].iloc[j]),
                              session_label=str(df_full["session_label"].iloc[j])
                                             if "session_label" in df_full.columns else "default"))
    dt_key = pd.to_datetime(r15["datetime"]).dt.strftime("%Y-%m-%d %H:%M").to_numpy()
    memory = MarketMemory()
    rows, phantoms, refusals = [], [], 0
    seen = set()
    for gidx in pos:
        i = int(gidx) - offset
        reg = (reg_full._snapshots or {}).get(i) if reg_full is not None else None
        if reg is None:
            reg = reg_full
        if reg_full is not None and getattr(reg_full, "_snapshots", None):
            reg = reg_full._snapshots.get(i, reg)
        base = max(0, i - (PBARS - 1))
        df = df_full.iloc[base:i + 1]
        htf = htf_full.iloc[base:i + 1]
        i = len(df) - 1
        post = list(range(warm, len(df)))
        if len(post) < 8:
            continue
        recs = [dict(r, bar_idx=r["bar_idx"] - base) for r in recs_full
                if base + warm <= r["bar_idx"] <= i + base]
        med = float(htf.iloc[post[-96:]].median())
        n_def = len(memory.defect_log)
        with redirect_stdout(io.StringIO()):
            trade = select_daily_trade(day_records=recs, df=df, htf_slope_pct=med,
                                       analysis_bar_idx=i, memory=memory, registry=reg)
        new_def = [str(e.get("defect")) for e in memory.defect_log[n_def:]]
        op = memory.open_position()
        if trade is not None:
            sig = str(trade.get("setup_path"))
        else:
            sig = None
        if op is None:
            continue
        # ---- tape truth: was SL/TP hit between the signal bar and now? ----
        try:
            bt = str(op.get("bar_time", ""))[:16]
            ri = int(np.flatnonzero(dt_key == bt)[0]) if bt in dt_key else None
        except Exception:
            ri = None
        truth_live = None
        if ri is not None:
            truth_live = True
            _sl, _tp = float(op["sl"]), float(op["tp"])
            _long = op["direction"] == "LONG"
            for j in range(ri + 1, gidx + 1):
                if _long:
                    if (_sl and L[j] <= _sl) or (_tp and H[j] >= _tp):
                        truth_live = False
                        break
                else:
                    if (_sl and H[j] >= _sl) or (_tp and L[j] <= _tp):
                        truth_live = False
                        break
        book_live = memory.position_live(bar=i, df=df)   # may clear the record
        book_refused = [d for d in new_def if d.startswith(("BOOK:", "SAME-CAMPAIGN STACK"))]
        refusals += len(book_refused)
        row = dict(day=day, t=str(r15["datetime"].iloc[gidx]), signal=sig,
                   book_dir=op.get("direction"), book_path=op.get("path"),
                   book_kind=op.get("execution_type"), book_entry=op.get("entry"),
                   book_sl=op.get("sl"), book_tp=op.get("tp"),
                   book_bar_time=op.get("bar_time"),
                   book_live=book_live, tape_live=truth_live,
                   mismatch=(truth_live is not None and book_live != truth_live),
                   refused=book_refused)
        rows.append(row)
        if row["mismatch"]:
            phantoms.append(row)
    summary = dict(day=day, decisions=len(pos), book_rows=len(rows),
                   mismatches=len(phantoms), book_refusals=refusals,
                   phantom_hours=round(sum(
                       (pd.Timestamp(r["t"]) - pd.Timestamp(r["book_bar_time"])).total_seconds()
                       / 3600 for r in phantoms), 2),
                   examples=[{k: r[k] for k in ("t", "book_dir", "book_path", "book_entry",
                                                "book_live", "tape_live", "refused")}
                             for r in phantoms[:12]])
    return rows, summary


_RAW = None


def probe_load():
    global _RAW
    if _RAW is not None:
        return _RAW
    from probe_replay import _load_raw, _sim_inputs
    raw = _load_raw("cache/recent")
    H, L, C, O, DTS = _sim_inputs(raw)
    r15 = raw["15min"].reset_index(drop=True).assign(
        datetime=lambda d: pd.to_datetime(d["datetime"], utc=True))
    _RAW = dict(raw=raw, H=H, L=L, C=C, O=O, DTS=DTS, r15=r15)
    return _RAW


if __name__ == "__main__":
    days = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2026-12-08"]
    outdir = Path("results") / "book_audit"
    outdir.mkdir(parents=True, exist_ok=True)
    for d in days:
        t0 = time.time()
        rows, summary = run_day(d)
        with (outdir / (d + ".jsonl")).open("w") as fh:
            for r in rows:
                fh.write(json.dumps(r, default=str) + "\n")
        (outdir / (d + ".json")).write_text(json.dumps(summary, indent=1, default=str))
        print(f"{d}: book_rows={summary.get('book_rows')} "
              f"mismatches={summary.get('mismatches')} "
              f"phantom_hours={summary.get('phantom_hours')} "
              f"book_refusals={summary.get('book_refusals')} "
              f"({time.time() - t0:.0f}s)", flush=True)
        for e in summary.get("examples", [])[:6]:
            print("   PHANTOM", e["t"], e["book_dir"], e["book_path"],
                  "entry", e["book_entry"], "book_live", e["book_live"],
                  "tape_live", e["tape_live"], "refused_here", len(e["refused"]))

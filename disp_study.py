"""OCHL study: displacement legs on the real BTC tape, and what a sniper
entry at the wick/pullback would have paid.

Reads the engine's own context (mkt_mode, dir_bias, atr) at each day end,
then measures, bar by bar, every displacement bar and three entry variants:

  A  market at the displacement close (continuation)
  B  limit at the 50% retrace of the displacement bar's RANGE, next 4 bars
  C  limit at the wick zone (25% retrace of the range), next 4 bars

Stop is always structural: the displacement bar's far wick minus 0.10 ATR
(plus for SHORT).  TP = 2.0R, capped by the next 24-bar draw.
"""
from __future__ import annotations
import io, sys, warnings
from contextlib import redirect_stdout
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from probe_replay import _load_raw, _sim_inputs
from trading_engine.live_context import prepare_live_context


def _ctx(raw, day):
    r15 = raw["15min"].reset_index(drop=True)
    pos = np.flatnonzero(r15["datetime"].dt.strftime("%Y-%m-%d") == day)
    gidx = int(pos[-1])
    with redirect_stdout(io.StringIO()):
        df, htf = prepare_live_context(raw["15min"], raw["1h"], raw["4h"],
                                       raw["5min"],
                                       as_of=r15["datetime"].iloc[gidx])
    return df.reset_index(drop=True), r15, gidx


def _walk(df, H, L, C, start_bar, entry, stop, tp, direction, max_bars=32):
    """Return (outcome, bars, mfe_r, mae_r) assuming position from start_bar."""
    r = abs(entry - stop)
    s = 1.0 if direction == "LONG" else -1.0
    mfe = mae = 0.0
    for j in range(start_bar, min(len(C), start_bar + max_bars)):
        mfe = max(mfe, (H[j] - entry) * s / r)
        mae = min(mae, (L[j] - entry) * s / r)
        # stop first (conservative)
        if (L[j] <= stop) if direction == "LONG" else (H[j] >= stop):
            return "SL", j - start_bar + 1, mfe, mae
        if (H[j] >= tp) if direction == "LONG" else (L[j] <= tp):
            return "TP", j - start_bar + 1, mfe, mae
    return "OPEN", max_bars, mfe, mae


def study(day, variants=("A", "B", "C"), body_min=0.8, max_wait=4):
    raw = _load_raw("cache/recent")
    df, r15, gidx = _ctx(raw, day)
    H, L, C, O, DTS = _sim_inputs(raw)
    # local day rows
    day_map = {}
    for j in range(len(df)):
        day_map[str(df["datetime"].iloc[j])[:10] + " " + str(df["datetime"].iloc[j])[11:16]] = j
    keys = [k for k in day_map if k.startswith(day)]
    off = gidx + 1 - len(df)
    rows = []
    for k in sorted(keys):
        i = day_map[k]
        a = float(df["atr"].iloc[i]) if "atr" in df else np.nan
        if not np.isfinite(a) or a <= 0 or i < 30:
            continue
        o, h, l, c = (float(df[x].iloc[i]) for x in ("open", "high", "low", "close"))
        mode = str(df["mkt_mode"].iloc[i]) if "mkt_mode" in df else "?"
        try:
            bias = float(df["dir_bias"].iloc[i])
        except Exception:
            bias = np.nan
        body = c - o
        rng = h - l
        disp = abs(body) >= body_min * a and rng > 0
        close_pos = (c - l) / rng if rng > 0 else 0.5
        ctx_ok = (body > 0 and close_pos >= 0.55 and mode == "TREND_UP") or \
                 (body < 0 and close_pos <= 0.45 and mode == "TREND_DOWN")
        rows.append(dict(day=day, time=k[11:], i=i, gi=i + off, o=o, h=h, l=l, c=c, a=a,
                         body=body, rng=rng, mode=mode, bias=bias,
                         disp=bool(disp), ctx_ok=bool(ctx_ok), cpos=round(close_pos,2)))
    t = pd.DataFrame(rows)
    out = []
    for _, b in t[t.disp].iterrows():
        i = int(b.gi)
        s = 1.0 if b.body > 0 else -1.0
        direction = "LONG" if s > 0 else "SHORT"
        far_wick = b.l if s > 0 else b.h
        stop = far_wick - s * 0.10 * b.a
        # draw: next 24 bars beyond entry
        lo24, hi24 = max(0, i - 23), min(len(C), i + 25)
        draw = (float(np.max(H[lo24:hi24])) if s > 0 else float(np.min(L[lo24:hi24])))
        for v in variants:
            if v == "A":
                entry = b.c
                start = i + 1
            else:
                frac = 0.50 if v == "B" else 0.25
                entry = (b.h - frac * b.rng) if s > 0 else (b.l + frac * b.rng)
                start = None
            # fill check for limits
            filled_at = None
            if v != "A":
                for j in range(i + 1, min(len(C), i + 1 + max_wait)):
                    if (L[j] <= entry) if s > 0 else (H[j] >= entry):
                        filled_at = j
                        break
                if filled_at is None:
                    out.append(dict(day=day, time=b.time, v=v, dir=direction,
                                    entry=round(entry, 2), status="MISSED",
                                    mkt=b.mode, bias=round(b.bias, 2) if np.isfinite(b.bias) else None,
                                    body_atr=round(b.body / b.a, 2), rng_atr=round(b.rng / b.a, 2), cpos=round(b.cpos,2), ctx=bool(b.ctx_ok), pnl=round((tp-entry) if res=="TP" else ((stop-entry) if res=="SL" else 0.0)*(1 if direction=="LONG" else -1),2)))
                    continue
                start = filled_at
            if (entry - stop) * s <= 0:
                continue
            risk = abs(entry - stop)
            reward = (draw - entry) * s
            tp = entry + s * (2.0 * risk if reward < 1.2 * risk else min(reward, 3.0 * risk))
            res, bars, mfe, mae = _walk(df, H, L, C, start, entry, stop, tp, direction)
            out.append(dict(day=day, time=b.time, v=v, dir=direction,
                            entry=round(entry, 2), stop=round(stop, 2), tp=round(tp, 2),
                            risk_atr=round(risk / b.a, 2), rr=round(abs(tp - entry) / risk, 2),
                            status=res, bars=bars, mfe=round(mfe, 2), mae=round(mae, 2),
                            mkt=b.mode, bias=round(b.bias, 2) if np.isfinite(b.bias) else None,
                            body_atr=round(b.body / b.a, 2), rng_atr=round(b.rng / b.a, 2), cpos=round(b.cpos,2), ctx=bool(b.ctx_ok), pnl=round((tp-entry) if res=="TP" else ((stop-entry) if res=="SL" else 0.0)*(1 if direction=="LONG" else -1),2)))
    return pd.DataFrame(out), t


if __name__ == "__main__":
    days = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2026-12-08"]
    allg = []
    for d in days:
        g, t = study(d)
        allg.append(g)
        print("=====", d)
        print(t[t.disp][["time", "mode", "bias", "body", "rng", "ctx_ok"]].round(1).to_string(index=False))
        g.to_csv(f"/tmp/disp_{d}.csv", index=False)
    if allg:
        g = pd.concat(allg)
        print("\nSUMMARY by variant (filled only)")
        f = g[g.status.isin(["TP", "SL", "OPEN"])]
        for v, x in f.groupby("v"):
            miss = ((g.v == v) & (g.status == "MISSED")).sum()
            ctx = x[x.get("ctx") != False] if "ctx" in x else x
            print(v, "n", len(x), "tp", int((x.status=="TP").sum()), "sl", int((x.status=="SL").sum()),
                  "wr", round((x.status=="TP").mean()*100,1), "pnl", round(x.pnl.sum(),1),
                  "missed", int(miss))

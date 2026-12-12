"""Two more measured entries.

A) BREAK_RETEST — the displacement BROKE the prior 24-bar extreme by >= 1.0
   ATR and the pullback retests the broken edge and closes back with trend.
   The R1 dpos<=0.70 cap forbids buying the top of the range, which is exactly
   where a real breakout pulls back to.  This class is only allowed when the
   break itself is measured as real (>= 1.0 ATR beyond the prior extreme).

B) SWEEP_RECLAIM — a bar wicks BEYOND the prior 24-bar extreme and closes back
   inside it with a real body: the stop run that reverses. Entry at that close,
   stop 0.10 ATR beyond the sweep wick, 1.2R target. This is the entry for the
   bars where the join refuses (price at the extreme of its range).

Both are walked on the real OCHL, days split fit (<= Dec 7) / validation.
"""
from __future__ import annotations
import io, sys, warnings
from contextlib import redirect_stdout
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from probe_replay import _load_raw, _sim_inputs
from trading_engine.live_context import prepare_live_context
from leg_study import walk

MAXB = 48


def load_days(days):
    raw = _load_raw("cache/recent")
    H, L, C, O, DTS = _sim_inputs(raw)
    r15 = raw["15min"].reset_index(drop=True)
    r15 = r15.assign(datetime=pd.to_datetime(r15["datetime"], utc=True))
    out = []
    for day in days:
        pos = r15.index[r15["datetime"].dt.strftime("%Y-%m-%d") == day].tolist()
        if not pos:
            continue
        day_end = pos[-1]
        with redirect_stdout(io.StringIO()):
            ctx = prepare_live_context(raw["15min"], raw["1h"], raw["4h"],
                                       raw["5min"],
                                       as_of=r15["datetime"].iloc[day_end])
        if ctx is None:
            continue
        df = ctx[0].reset_index(drop=True)
        out.append((day, day_end + 1 - len(df), df, H, L, C))
    return out


def examine(days):
    rows = []
    for day, off, df, H, L, C in load_days(days):
        o_ = df["open"].to_numpy(float)
        h_ = df["high"].to_numpy(float)
        l_ = df["low"].to_numpy(float)
        c_ = df["close"].to_numpy(float)
        a_ = df["atr"].to_numpy(float)
        dt_ = pd.to_datetime(df["datetime"]).to_numpy()
        for i in range(45, len(df)):
            a = a_[i]
            if not np.isfinite(a) or a <= 0:
                continue
            g = i + off
            # ---------- B) SWEEP_RECLAIM ----------
            w = slice(max(0, i - 24), i)
            prior_lo, prior_hi = float(np.min(l_[w])), float(np.max(h_[w]))
            body = c_[i] - o_[i]
            if abs(body) >= 0.5 * a:
                s = 1.0 if body > 0 else -1.0
                swept = (l_[i] < prior_lo) if s > 0 else (h_[i] > prior_hi)
                back = (c_[i] > prior_lo) if s > 0 else (c_[i] < prior_hi)
                if swept and back:
                    entry = float(c_[i])
                    stop = ((float(l_[i]) - 0.10 * a) if s > 0
                            else (float(h_[i]) + 0.10 * a))
                    risk = abs(entry - stop)
                    if 0.30 * a <= risk <= 1.40 * a:
                        walk.start = g + 1
                        res = walk(H, L, entry, stop, s, (1.2, 2.0))
                        rows.append(dict(
                            cls="SWEEP", day=day, g=g, time=str(dt_[i])[11:16],
                            s=int(s), entry=entry, risk_atr=round(risk / a, 2),
                            body_atr=round(abs(body) / a, 2),
                            sweep_atr=round(((prior_lo - l_[i]) if s > 0
                                             else (h_[i] - prior_hi)) / a, 2),
                            cpos=round(((c_[i] - l_[i]) if s > 0
                                        else (h_[i] - c_[i])) / (h_[i] - l_[i]), 2),
                            hour=int(str(dt_[i])[11:13]),
                            r12=res[1.2][0], st12=res[1.2][1],
                            r20=res[2.0][0], st20=res[2.0][1]))
    return pd.DataFrame(rows)


def cooldown(x, bars=4):
    take, last = [], -10 ** 9
    for _, r in x.sort_values("g").iterrows():
        if r.g - last < bars:
            continue
        take.append(r)
        last = r.g
    return pd.DataFrame(take)


if __name__ == "__main__":
    days = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2026-12-08"]
    sw = examine(days)
    sw.to_csv("/tmp/sweeps.csv", index=False)
    for tag, part in (("FIT", sw[sw.day <= "2026-12-07"]),
                      ("VAL", sw[sw.day >= "2026-12-08"]),
                      ("ALL", sw)):
        x = cooldown(part)
        if not len(x):
            continue
        print(f"\nSWEEP {tag}: n={len(x)} WR1.2={(x.st12=='TP').mean()*100:.1f}% "
              f"sumR={x.r12.sum():+.2f} WR2R={(x.st20=='TP').mean()*100:.1f}% "
              f"sumR2={x.r20.sum():+.2f}")
        print(f"   sweeps/day={len(x)/max(1,part.day.nunique()):.1f}")
        for col in ("sweep_atr", "risk_atr", "body_atr", "cpos", "hour"):
            v = pd.to_numeric(x[col], errors="coerce")
            b = pd.cut(v, [-1, 0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 24] if col in
                       ("sweep_atr", "risk_atr", "body_atr", "cpos") else [0, 6, 12, 16, 20, 24])
            t = x.groupby(b, observed=False).agg(n=("st12", "size"),
                                                 wr=("st12", lambda z: round((z == "TP").mean() * 100, 1)),
                                                 R=("r12", "sum"))
            print(f"  -- {col}")
            print(t[t.n > 0].round(2).to_string())
        print(x.groupby("day").agg(n=("st12", "size"),
                                   wr=("st12", lambda z: round((z == "TP").mean() * 100)),
                                   R=("r12", "sum")).round(2).to_string())

"""The second expression: enter the displacement at its close (no pullback
wait), judged by the SAME structural filters the pullback rule now uses.
This is the coverage lever — it fires ~15x/day, the pullback ~1.2x/day."""
from __future__ import annotations
import io, sys, warnings
from contextlib import redirect_stdout
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from probe_replay import _load_raw, _sim_inputs
from trading_engine.live_context import prepare_live_context
from leg_study import walk


def run(days):
    raw = _load_raw("cache/recent")
    H, L, C, O, DTS = _sim_inputs(raw)
    r15 = raw["15min"].reset_index(drop=True)
    r15 = r15.assign(datetime=pd.to_datetime(r15["datetime"], utc=True))
    rows = []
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
        off = day_end + 1 - len(df)
        o_ = df["open"].to_numpy(float)
        h_ = df["high"].to_numpy(float)
        l_ = df["low"].to_numpy(float)
        c_ = df["close"].to_numpy(float)
        a_ = df["atr"].to_numpy(float)
        dt_ = pd.to_datetime(df["datetime"]).to_numpy()
        for k in range(45, len(df)):
            a = a_[k]
            if not np.isfinite(a) or a <= 0:
                continue
            body = c_[k] - o_[k]
            rg = h_[k] - l_[k]
            if rg <= 0 or abs(body) < 0.8 * a or rg > 2.2 * a:
                continue
            s = 1.0 if body > 0 else -1.0
            cp = (c_[k] - l_[k]) / rg if s > 0 else (h_[k] - c_[k]) / rg
            if cp < 0.55:
                continue
            far = l_[k] if s > 0 else h_[k]
            entry = float(c_[k])
            stop = far - s * 0.10 * a
            risk = abs(entry - stop)
            if risk <= 0 or risk > 1.6 * a:
                continue
            w = slice(max(0, k - 23), k + 1)
            hi24, lo24 = float(np.max(h_[w])), float(np.min(l_[w]))
            pos24 = (entry - lo24) / (hi24 - lo24) if hi24 > lo24 else 0.5
            dpos = pos24 if s > 0 else 1 - pos24
            prior = slice(max(0, k - 24), k)
            brk = float(np.max(h_[prior])) if s > 0 else float(np.min(l_[prior]))
            broke = int((h_[k] > brk) if s > 0 else (l_[k] < brk))
            walk.start = k + 1 + off
            res = walk(H, L, entry, stop, s, (1.2,))
            rows.append(dict(day=day, g=k + off, time=str(dt_[k])[11:16], s=int(s),
                             entry=entry, risk_atr=round(risk / a, 2),
                             body_atr=round(abs(body) / a, 2),
                             rng_atr=round(rg / a, 2), cpos=round(cp, 2),
                             dpos=round(dpos, 2), broke=broke,
                             hour=int(str(dt_[k])[11:13]),
                             r12=res[1.2][0], st12=res[1.2][1]))
    return pd.DataFrame(rows)


def cd(x, bars=4):
    take, last = [], -10 ** 9
    for _, r in x.sort_values("g").iterrows():
        if r.g - last < bars:
            continue
        take.append(r)
        last = r.g
    return pd.DataFrame(take)


def st(x, tag):
    if not len(x):
        print(f"{tag:52s} empty")
        return
    print(f"{tag:52s} n={len(x):4d} WR={(x.st12 == 'TP').mean() * 100:5.1f}% "
          f"sumR={x.r12.sum():+7.2f} avgR={x.r12.mean():+.2f} perday={len(x)/9:.1f}")


if __name__ == "__main__":
    days = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2026-12-08"]
    g = run(days)
    g.to_csv("/tmp/chase.csv", index=False)
    x = cd(g)
    st(x, "CHASE all (body>=0.8 rng<=2.2)")
    b = (x.body_atr >= 1.0) & (x.rng_atr <= 2.0) & (x.risk_atr <= 1.0) & (x.dpos <= 0.80)
    st(x[b], "CHASE body>=1 rng<=2 risk<=1 dpos<=.8")
    st(x[b & (x.broke == 1)], "  + broke structure")
    st(x[b & (x.broke == 0)], "  + no break")
    for lo, hi in ((0.0, 0.3), (0.3, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 1.01)):
        st(x[b & (x.dpos >= lo) & (x.dpos < hi)], f"  dpos {lo}-{hi}")
    for lo, hi in ((0.5, 0.7), (0.7, 0.9), (0.9, 1.1), (1.1, 1.3), (1.3, 1.6)):
        st(x[b & (x.risk_atr >= lo) & (x.risk_atr < hi)], f"  risk {lo}-{hi}")
    for lo, hi in ((1.0, 1.3), (1.3, 1.6), (1.6, 2.0)):
        st(x[b & (x.body_atr >= lo) & (x.body_atr < hi)], f"  body {lo}-{hi}")

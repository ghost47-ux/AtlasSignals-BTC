"""Displacement-leg entry study 2: confirmed-pullback (wick rejection), breakout
stop, and the blind chase, measured in R on the real OCHL.
"""
from __future__ import annotations
import io, sys, warnings
from contextlib import redirect_stdout
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from probe_replay import _load_raw, _sim_inputs
from trading_engine.live_context import prepare_live_context


def load(day):
    raw = _load_raw("cache/recent")
    r15 = raw["15min"].reset_index(drop=True)
    gidx = int(np.flatnonzero(r15["datetime"].dt.strftime("%Y-%m-%d") == day)[-1])
    with redirect_stdout(io.StringIO()):
        df, htf = prepare_live_context(raw["15min"], raw["1h"], raw["4h"],
                                       raw["5min"], as_of=r15["datetime"].iloc[gidx])
    return raw, r15, df.reset_index(drop=True), gidx


def walk(H, L, entry, stop, tp, s, start, max_bars=48):
    r = abs(entry - stop)
    mfe = mae = 0.0
    for j in range(start, min(len(H), start + max_bars)):
        mfe = max(mfe, (H[j] - entry) * s / r)
        mae = min(mae, (L[j] - entry) * s / r)
        if (L[j] <= stop) if s > 0 else (H[j] >= stop):
            return "SL", -1.0, mfe, mae, j
        if (H[j] >= tp) if s > 0 else (L[j] <= tp):
            return "TP", (tp - entry) * s / r, mfe, mae, j
    return "OPEN", (H[min(len(H), start + max_bars) - 1] - entry) * s / r, mfe, mae, None


def study(day):
    raw, r15, df, gidx = load(day)
    H, L, C, O, DTS = _sim_inputs(raw)
    off = gidx + 1 - len(df)
    day_rows = np.flatnonzero(r15["datetime"].dt.strftime("%Y-%m-%d") == day)
    out = []
    n = len(r15)
    for g in day_rows:
        i = int(g)
        if i < 300 or i >= n - 2:
            continue
        a = float(df["atr"].iloc[i - off]) if 0 <= i - off < len(df) else np.nan
        if not np.isfinite(a) or a <= 0:
            continue
        o, h, l, c = O[i], H[i], L[i], C[i]
        body, rng = c - o, h - l
        if rng <= 0 or abs(body) < 0.8 * a:
            continue
        s = 1.0 if body > 0 else -1.0
        d = "LONG" if s > 0 else "SHORT"
        cpos = (c - l) / rng if s > 0 else (h - c) / rng
        if cpos < 0.55:
            continue
        try:
            mode = str(df["mkt_mode"].iloc[i - off])
            bias = float(df["dir_bias"].iloc[i - off])
        except Exception:
            mode, bias = "?", np.nan
        far = l if s > 0 else h
        # ---- F: breakout stop above the displacement extreme, stop at far wick
        eF = h + 0.05 * a if s > 0 else l - 0.05 * a
        stF = far - s * 0.10 * a
        # ---- D/E: wait for a pullback bar that HOLDS the displacement wick and
        # closes back in the trend direction (the reversal point of the pullback)
        for k in range(i + 1, min(n, i + 5)):
            ok_hold = (L[k] > far) if s > 0 else (H[k] < far)
            bar_s = 1.0 if C[k] > O[k] else -1.0
            closes_back = bar_s == s and abs(C[k] - O[k]) >= 0.15 * a
            if not (ok_hold and closes_back):
                continue
            rr_ = (H[k] - L[k]) or 1e-9
            wick = ((O[k] - L[k]) if s > 0 else (H[k] - O[k])) / rr_
            if wick < 0.30:
                continue
            entry = C[k]
            stD = (L[k] - 0.10 * a) if s > 0 else (H[k] + 0.10 * a)
            stE = far - s * 0.10 * a
            lo24, hi24 = max(0, i - 23), min(n, k + 25)
            draw = float(np.max(H[lo24:hi24])) if s > 0 else float(np.min(L[lo24:hi24]))
            for tag, st in (("D_PULLBACK_WICK", stD), ("E_PULLBACK_STRUCT", stE)):
                if (entry - st) * s <= 0:
                    continue
                risk = abs(entry - st)
                if risk > 2.2 * a:
                    continue
                reward = (draw - entry) * s
                for _mult in (1.0, 1.2, 1.5, 2.0):
                    tp = entry + s * _mult * risk
                    res, R, mfe, mae, j = walk(H, L, entry, st, tp, s, k + 1)
                    out.append(dict(day=day, time=str(DTS[i])[11:16], v=tag + f"_{_mult}R", dir=d,
                                mode=mode, bias=round(bias, 2) if np.isfinite(bias) else None,
                                cpos=round(cpos, 2), body_atr=round(body / a, 2),
                                rng_atr=round(rng / a, 2), risk_atr=round(risk / a, 2),
                                    rr=round(abs(tp - entry) / risk, 2), status=res,
                                    R=round(R, 2), mfe=round(mfe, 2), mae=round(mae, 2),
                                    wait=k - i))
                break
        # ---- A: blind chase at the close
        entry, st = c, far - s * 0.10 * a
        lo24, hi24 = max(0, i - 23), min(n, i + 25)
        draw = float(np.max(H[lo24:hi24])) if s > 0 else float(np.min(L[lo24:hi24]))
        reward = (draw - entry) * s
        risk = abs(entry - st)
        tp = entry + s * (2.0 * risk if reward < 1.5 * risk else min(reward, 3.0 * risk))
        res, R, mfe, mae, j = walk(H, L, entry, st, tp, s, i + 1)
        out.append(dict(day=day, time=str(DTS[i])[11:16], v="A_CHASE", dir=d, mode=mode,
                        bias=round(bias, 2) if np.isfinite(bias) else None,
                        cpos=round(cpos, 2), body_atr=round(body / a, 2),
                        rng_atr=round(rng / a, 2), risk_atr=round(risk / a, 2),
                        rr=round(abs(tp - entry) / risk, 2), status=res, R=round(R, 2),
                        mfe=round(mfe, 2), mae=round(mae, 2), wait=0))
        # ---- F: breakout stop
        entry, st = eF, stF
        if (entry - st) * s > 0:
            risk = abs(entry - st)
            reward = (draw - entry) * s
            tp = entry + s * (2.0 * risk if reward < 1.5 * risk else min(reward, 3.0 * risk))
            filled = (H[i + 1] >= entry) if s > 0 else (L[i + 1] <= entry)
            if filled:
                res, R, mfe, mae, j = walk(H, L, entry, st, tp, s, i + 2)
            else:
                res, R, mfe, mae, j = "MISSED", 0.0, 0.0, 0.0, None
            out.append(dict(day=day, time=str(DTS[i])[11:16], v="F_BREAKOUT", dir=d, mode=mode,
                            bias=round(bias, 2) if np.isfinite(bias) else None,
                            cpos=round(cpos, 2), body_atr=round(body / a, 2),
                            rng_atr=round(rng / a, 2), risk_atr=round(risk / a, 2),
                            rr=round(abs(tp - entry) / risk, 2), status=res, R=round(R, 2),
                            mfe=round(mfe, 2), mae=round(mae, 2), wait=0))
    return pd.DataFrame(out)


if __name__ == "__main__":
    days = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2026-12-08"]
    allg = []
    for d in days:
        g = study(d)
        allg.append(g)
        g.to_csv(f"/tmp/s2_{d}.csv", index=False)
    g = pd.concat(allg)
    print("rows", len(g))
    for v, x in g.groupby("v"):
        f = x[x.status.isin(["TP", "SL", "OPEN"])]
        if len(f) == 0:
            continue
        print(f"{v:18s} n={len(f):3d} tp={int((f.status=='TP').sum()):3d} "
              f"sl={int((f.status=='SL').sum()):3d} wr={(f.status=='TP').mean()*100:5.1f} "
              f"sumR={f.R.sum():7.2f} avgR={f.R.mean():5.2f} "
              f"missed={int((x.status=='MISSED').sum())}")
    g.to_csv("/tmp/s2_all.csv", index=False)

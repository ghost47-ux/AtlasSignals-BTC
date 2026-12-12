"""LEG STUDY — every displacement leg on the tape, every pullback entry, with
the structural features that separate wins from losses.

The shipped sniper looks only 4 bars back for the displacement, requires the
close to still hold the displacement close, and requires a >= 0.15 ATR body on
the decision bar. On the 10 days in the cache that cohort is 25 trades at 44%
WR (breakeven at 1.2R) — so the rule needs the features the tape actually
separates on. This script measures, per leg:

  structure   did the displacement bar BREAK the prior 24-bar extreme?
              was it the first break (a fresh leg) or the third?
  geometry    body/rng ATR, where the close sat, distance since the bar
  pullback    how deep (share of the displacement range), did it hold the
              wick, did it close back with trend, wick share
  location    entry position inside the 24-bar range, distance from the
              prior swing that started the leg
  outcome     1.2R and 2R on the real OCHL, plus MFE/MAE

Usage: python leg_study.py 2026-12-02,...,2026-12-10
"""
from __future__ import annotations
import io, sys, warnings
from contextlib import redirect_stdout
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from probe_replay import _load_raw, _sim_inputs
from trading_engine.live_context import prepare_live_context

MAXB = 48


def walk(H, L, entry, stop, s, mults):
    risk = abs(entry - stop)
    out = {}
    open_flags = set(mults)
    for j in range(0, MAXB):
        idx = walk.start + j
        if idx >= len(H):
            break
        h, l = H[idx], L[idx]
        for m in list(open_flags):
            tp = entry + s * m * risk
            if (h >= tp) if s > 0 else (l <= tp):
                out[m] = (round(m, 2), "TP", j)
                open_flags.discard(m)
        if (l <= stop) if s > 0 else (h >= stop):
            for m in open_flags:
                out[m] = (-1.0, "SL", j)
            open_flags.clear()
            break
    for m in open_flags:
        out[m] = (0.0, "OPEN", None)
    return out


def study(days, lookback=6, min_body=0.8, max_rng=2.2, min_body_frac=0.15,
          min_wick=0.30, hold_frac=0.5, need_structure=False):
    raw = _load_raw("cache/recent")
    H, L, C, O, DTS = _sim_inputs(raw)
    r15 = raw["15min"].reset_index(drop=True)
    r15 = r15.assign(datetime=pd.to_datetime(r15["datetime"], utc=True))
    rows = []
    for day in days:
        pos = r15.index[r15["datetime"].dt.strftime("%Y-%m-%d") == day].tolist()
        if not pos:
            continue
        day_end, day_start = pos[-1], pos[0]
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
        bias_ = df["dir_bias"].to_numpy() if "dir_bias" in df.columns else None
        mode_ = df["mkt_mode"].to_numpy() if "mkt_mode" in df.columns else None
        reg_ = df["main_regime"].to_numpy() if "main_regime" in df.columns else None
        d_open = float(C[day_start])
        for i in range(45, len(df)):
            a = a_[i]
            if not np.isfinite(a) or a <= 0:
                continue
            # ---- the displacement bar (relaxed window, capped range) ----
            dk = None
            for k in range(i - 1, max(1, i - lookback), -1):
                body = c_[k] - o_[k]
                rg = h_[k] - l_[k]
                if rg <= 0 or abs(body) < min_body * a or rg > max_rng * a:
                    continue
                s_k = 1.0 if body > 0 else -1.0
                cp = (c_[k] - l_[k]) / rg if s_k > 0 else (h_[k] - c_[k]) / rg
                if cp < 0.55:
                    continue
                dk = k
                break
            if dk is None:
                continue
            body = c_[dk] - o_[dk]
            rg = h_[dk] - l_[dk]
            s = 1.0 if body > 0 else -1.0
            if need_structure:
                w = slice(max(0, dk - 24), dk)
                if s > 0 and not (h_[dk] > float(np.max(h_[w]))):
                    continue
                if s < 0 and not (l_[dk] < float(np.min(l_[w]))):
                    continue
            far = l_[dk] if s > 0 else h_[dk]
            bl, bh = sorted([o_[dk], c_[dk]])
            # ---- the pullback that tests the body and closes back ----
            if s > 0 and l_[i] < far:
                continue
            if s < 0 and h_[i] > far:
                continue
            # leg must still hold `hold_frac` of the displacement body
            if s > 0 and c_[i] < c_[dk] - (1 - hold_frac) * abs(body):
                continue
            if s < 0 and c_[i] > c_[dk] + (1 - hold_frac) * abs(body):
                continue
            bi = c_[i] - o_[i]
            if bi * s < min_body_frac * a:
                continue
            ri = h_[i] - l_[i]
            if ri <= 0:
                continue
            wick = ((min(o_[i], c_[i]) - l_[i]) if s > 0
                    else (h_[i] - max(o_[i], c_[i])))
            if wick < min_wick * ri:
                continue
            if s > 0 and l_[i] > bh:
                continue
            if s < 0 and h_[i] < bl:
                continue
            entry = float(c_[i])
            stop = (float(l_[i]) - 0.10 * a) if s > 0 else (float(h_[i]) + 0.10 * a)
            risk = abs(entry - stop)
            if risk < 0.25 * a or risk > 1.40 * a:
                continue
            g = i + off
            walk.start = g + 1
            res = walk(H, L, entry, stop, s, (1.2, 2.0))
            w = slice(max(0, i - 23), i + 1)
            hi24, lo24 = float(np.max(h_[w])), float(np.min(l_[w]))
            # the swing the displacement left from
            sw = slice(max(0, dk - 24), dk + 1)
            sw_lo, sw_hi = float(np.min(l_[sw])), float(np.max(h_[sw]))
            prior = slice(max(0, dk - 24), dk)
            brk = (float(np.max(h_[prior])) if s > 0 else float(np.min(l_[prior])))
            rows.append(dict(
                day=day, g=g, time=str(dt_[i])[11:16], s=int(s), entry=entry,
                risk_atr=round(risk / a, 2), age=i - dk,
                disp_body_atr=round(abs(body) / a, 2),
                disp_rng_atr=round(rg / a, 2),
                cpos_disp=round(((c_[dk] - l_[dk]) if s > 0
                                 else (h_[dk] - c_[dk])) / rg, 2),
                broke_structure=int((h_[dk] > brk) if s > 0 else (l_[dk] < brk)),
                break_dist_atr=round(((h_[dk] - brk) if s > 0 else (brk - l_[dk])) / a, 2),
                leg_room_atr=round(((sw_hi - entry) / a if s > 0
                                    else (entry - sw_lo) / a), 2),
                retr_share=round(((bh - l_[i]) / abs(body) if s > 0
                                  else (h_[i] - bl) / abs(body)), 2),
                retr_atr=round(((bh - l_[i]) if s > 0 else (h_[i] - bl)) / a, 2),
                wick_share=round(wick / ri, 2),
                body_atr=round(bi / a, 2), rng_atr=round(ri / a, 2),
                cpos_bar=round(((c_[i] - l_[i]) if s > 0 else (h_[i] - c_[i])) / ri, 2),
                pos24=round((entry - lo24) / (hi24 - lo24), 2) if hi24 > lo24 else None,
                gap_from_disp_close_atr=round(abs(entry - c_[dk]) / a, 2),
                day_open_dist_atr=round((entry - d_open) / a, 2),
                hour=int(str(dt_[i])[11:13]),
                bias=round(float(bias_[dk]), 3) if bias_ is not None else None,
                mode=str(mode_[dk]) if mode_ is not None else None,
                regime=str(reg_[dk]) if reg_ is not None else None,
                r12=res[1.2][0], st12=res[1.2][1],
                r20=res[2.0][0], st20=res[2.0][1],
            ))
    return pd.DataFrame(rows)


def report(g, title):
    if not len(g):
        print(title, "EMPTY")
        return
    print(f"\n{title}: n={len(g)}  WR1.2R={(g.st12 == 'TP').mean() * 100:.1f}%  "
          f"sumR={g.r12.sum():+.2f}  avgR={g.r12.mean():+.2f}  "
          f"WR2R={(g.st20 == 'TP').mean() * 100:.1f}% sumR2={g.r20.sum():+.2f}")


def split(g, col, bins=None, labels=None):
    v = pd.to_numeric(g[col], errors="coerce")
    if bins is None:
        bins = [-1e9, 0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 1e9]
    b = pd.cut(v, bins, labels=labels)
    t = g.groupby(b, observed=False).agg(
        n=("st12", "size"), wr=("st12", lambda x: round((x == "TP").mean() * 100, 1)),
        sumR=("r12", "sum"))
    print(f"\n-- {col}")
    print(t[t.n > 0].round(2).to_string())


if __name__ == "__main__":
    days = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2026-12-08"]
    g = study(days)
    g.to_csv("/tmp/legs.csv", index=False)
    report(g, "BASELINE (shipped rule, 4-bar lookback)")
    g2 = study(days, lookback=8)
    g2.to_csv("/tmp/legs_lb8.csv", index=False)
    report(g2, "LOOKBACK 8")
    for c in ("broke_structure", "break_dist_atr", "retr_share", "age",
              "leg_room_atr", "pos24", "gap_from_disp_close_atr", "risk_atr",
              "disp_rng_atr", "cpos_bar", "wick_share", "day_open_dist_atr",
              "hour", "disp_body_atr"):
        split(g2, c)
    print("\n-- mode/regime/bias of 2R winners vs losers (lookback 8)")
    for c in ("mode", "regime"):
        print(g2.groupby([c, g2.st20 == "TP"]).size().to_string())
    g2["biasq"] = pd.cut(pd.to_numeric(g2.bias, errors="coerce"),
                         [0, .3, .4, .5, .6, .7, .8, 1])
    print(g2.groupby(["biasq", g2.st20 == "TP"]).size().to_string())

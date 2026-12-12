"""What the sniper cohort actually is on every day in the cache.

For every 15-min bar it runs the REAL builder (`sniper_join`) and the REAL
gate (`sniper_gate`) against a stub memory that records the refusal, then
walks the real OCHL to the 1.2R target / wick stop.  Every row carries the
features we need to separate the losing class from the winning class:

  displacement bar: body/rng in ATR, close position, distance
  decision bar:     wick share, body in ATR, how deep it retraced, close pos
  location:         entry vs the 24-bar range, vs the displacement close,
                    vs the day open, time of day
  context:          dir_bias, mkt_mode, main_regime

Usage:  python sniper_study.py 2026-12-08,2026-12-09
"""
from __future__ import annotations
import io, sys, warnings
from contextlib import redirect_stdout
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from probe_replay import _load_raw, _sim_inputs
from trading_engine.live_context import prepare_live_context
import trading_engine.sniper_join as SJ

MAXB = 48


class Stub:
    """Memory stub: keeps the refusal text and the per-leg / churn clocks."""

    def __init__(self):
        self.msgs = []
        self._sniper_leg = None
        self._sniper_last_ts = None

    def log_defect(self, msg, ctx=None):
        self.msgs.append(str(msg))

    def last(self):
        return self.msgs[-1] if self.msgs else ""


def walk(H, L, entry, stop, tp, s, start):
    r = abs(entry - stop)
    mfe = mae = 0.0
    for j in range(start, min(len(H), start + MAXB)):
        mfe = max(mfe, (H[j] - entry) * s / r)
        mae = min(mae, (L[j] - entry) * s / r)
        if (L[j] <= stop) if s > 0 else (H[j] >= stop):
            return "SL", -1.0, mfe, mae, j
        if (H[j] >= tp) if s > 0 else (L[j] <= tp):
            return "TP", (tp - entry) * s / r, mfe, mae, j
    last = min(len(H), start + MAXB) - 1
    return "OPEN", (H[last] - entry) * s / r, mfe, mae, None


def study_day(day, raw, H, L, C, O, DTS, r15):
    pos = r15.index[r15["datetime"].dt.strftime("%Y-%m-%d") == day].tolist()
    if not pos:
        return pd.DataFrame()
    day_end = pos[-1]
    with redirect_stdout(io.StringIO()):
        ctx = prepare_live_context(raw["15min"], raw["1h"], raw["4h"],
                                   raw["5min"], as_of=r15["datetime"].iloc[day_end])
    if ctx is None:
        return pd.DataFrame()
    df = ctx[0].reset_index(drop=True)
    off = day_end + 1 - len(df)
    atr_all = df["atr"].to_numpy(float)
    dt_all = pd.to_datetime(df["datetime"]).to_numpy()
    cols = {}
    for c in ("dir_bias", "mkt_mode", "main_regime", "sub_classifier"):
        if c in df.columns:
            cols[c] = df[c].to_numpy()
    d_open = float(O[day_end - len(pos) + 1])
    rows = []
    for g in pos:
        i = g - off
        if i < 45 or i >= len(df):
            continue
        a = atr_all[i] if np.isfinite(atr_all[i]) else None
        if not a or a <= 0:
            continue
        st = Stub()
        tr = SJ.sniper_join(df, i, st)
        verdict = "REFUSED"
        reason = st.last()
        if tr is not None:
            tr2 = SJ.sniper_gate(tr, df, i, st)
            if tr2 is None:
                reason = st.last()
                tr = None
            else:
                verdict = "ACCEPTED"
                tr = tr2
                reason = ""
        s = 1.0 if (tr and tr["direction"] == "LONG") else -1.0
        # features from the tape around the bar (independent of the verdict)
        win = slice(max(0, i - 24), i + 1)
        hi24 = float(np.max(df["high"].to_numpy(float)[win]))
        lo24 = float(np.min(df["low"].to_numpy(float)[win]))
        h, l, c, o = H[g], L[g], C[g], O[g]
        rng = h - l
        body = c - o
        bar_s = 1.0 if body >= 0 else -1.0
        # the displacement bar the builder would have used
        dk = None
        for k in range(i - 1, max(1, i - 5), -1):
            b = df["close"].iloc[k] - df["open"].iloc[k]
            rg = df["high"].iloc[k] - df["low"].iloc[k]
            if rg <= 0 or abs(b) < 0.8 * a or rg > 2.2 * a:
                continue
            sk = 1.0 if b > 0 else -1.0
            cp = ((df["close"].iloc[k] - df["low"].iloc[k]) / rg if sk > 0
                  else (df["high"].iloc[k] - df["close"].iloc[k]) / rg)
            if cp < 0.55:
                continue
            dk = k
            break
        row = dict(day=day, time=str(dt_all[i])[11:16], atr=round(a, 2),
                   verdict=verdict, reason=reason[:120],
                   o=o, h=h, l=l, c=c, body_atr=round(body / a, 2),
                   rng_atr=round(rng / a, 2), cpos=round((c - l) / rng, 2) if rng > 0 else None,
                   pos_in_24=round((c - lo24) / (hi24 - lo24), 2) if hi24 > lo24 else None,
                   dist_day_open_atr=round((c - d_open) / a, 2),
                   hour=int(str(dt_all[i])[11:13]))
        for name, arr in cols.items():
            try:
                v = arr[i]
                row[name] = (round(float(v), 3) if isinstance(v, (int, float, np.floating))
                             else str(v))
            except Exception:
                row[name] = None
        if dk is not None:
            b = df["close"].iloc[dk] - df["open"].iloc[dk]
            rg = df["high"].iloc[dk] - df["low"].iloc[dk]
            sk = 1.0 if b > 0 else -1.0
            far = df["low"].iloc[dk] if sk > 0 else df["high"].iloc[dk]
            bl, bh = sorted([df["open"].iloc[dk], df["close"].iloc[dk]])
            row.update(disp_age=i - dk, disp_body_atr=round(abs(b) / a, 2),
                       disp_rng_atr=round(rg / a, 2),
                       disp_same_dir=int(sk == bar_s),
                       retrace_atr=round(((bh - l) if sk > 0 else (h - bl)) / a, 2),
                       disp_close_dist_atr=round(abs(c - df["close"].iloc[dk]) / a, 2))
            # did the retrace give back more than the displacement body half?
            row["gave_back_half"] = int(((bh - l) if sk > 0 else (h - bl)) >
                                        0.5 * abs(b))
        if tr is not None:
            ep, sl, tp = float(tr["entry_price"]), float(tr["stop_loss"]), float(tr["take_profit"])
            risk = abs(ep - sl)
            res, R, mfe, mae, j = walk(H, L, ep, sl, tp, s, g + 1)
            row.update(entry=ep, stop=sl, target=tp,
                       risk_atr=round(risk / a, 2),
                       risk_dist_pct=round(risk / ep * 100, 2),
                       above_disp_hi=int(ep > df["high"].iloc[dk]) if dk is not None else None,
                       status=res, R=round(R, 2), mfe=round(mfe, 2),
                       mae=round(mae, 2), bars_to_exit=(None if j is None else j - g))
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    days = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2026-12-08"]
    raw = _load_raw("cache/recent")
    H, L, C, O, DTS = _sim_inputs(raw)
    r15 = raw["15min"].reset_index(drop=True)
    r15 = r15.assign(datetime=pd.to_datetime(r15["datetime"], utc=True))
    allg = []
    for d in days:
        g = study_day(d, raw, H, L, C, O, DTS, r15)
        if len(g):
            allg.append(g)
            print(f"  {d}: {len(g)} bars, {int((g.verdict=='ACCEPTED').sum())} accepted",
                  flush=True)
    if not allg:
        return
    g = pd.concat(allg, ignore_index=True)
    g.to_csv("/tmp/sn_study.csv", index=False)
    acc = g[g.verdict == "ACCEPTED"]
    done = acc[acc.status.isin(["TP", "SL", "OPEN"])]
    print("\nACCEPTED", len(acc), "resolved", len(done),
          "WR", round((done.status == "TP").mean() * 100, 1) if len(done) else None,
          "sumR", round(done.R.sum(), 2) if len(done) else None)
    if len(done):
        for _, r in done.iterrows():
            print(f"  {r.day} {r.time} {r.get('dir_bias')} risk={r.risk_atr} "
                  f"disp_rng={r.get('disp_rng_atr')} retr={r.get('retrace_atr')} "
                  f"pos24={r.pos_in_24} hour={r.hour} -> {r.status} {r.R}")
    ref = g[g.verdict == "REFUSED"]
    print("\nREFUSAL REASONS")
    base = ref.reason.str.replace(r"[-0-9.]+", "#", regex=True).str.slice(0, 60)
    for k, v in base.value_counts().head(20).items():
        print(f"  {v:4d}  {k}")


if __name__ == "__main__":
    main()

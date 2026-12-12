"""SILENT-SPOT AUDIT — where the tape displaced and the bot said nothing.

For every day it finds the real displacement legs on the raw OCHL (a move of
>= 1.5 ATR inside <= 4 bars), then asks the replay rows whether the bot shipped
anything inside that leg. A leg with nothing shipped is a SILENT SPOT.

For every silent spot it reports:
  * the leg (time, direction, ATR travelled, what it broke: prior swing, day
    open, prior session extreme) -> the logic of the move
  * the gates that fired at those bars, grouped, with the setup path each gate
    named -> which path should have taken it and why it did not
  * whether the position book was holding a trade at that bar

Usage: python silence_audit.py results/btc_final 2026-12-08,2026-12-09
"""
from __future__ import annotations
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import pandas as pd

PATHS = None


def path_literals():
    """Every setup_path literal the engine can emit."""
    global PATHS
    if PATHS is not None:
        return PATHS
    names = set()
    for f in Path("trading_engine").glob("*.py"):
        try:
            txt = f.read_text(errors="ignore")
        except Exception:
            continue
        for m in re.finditer(r'setup_path\s*[=:]\s*"([A-Z][A-Z0-9_]+)"', txt):
            names.add(m.group(1))
        for m in re.finditer(r'setup_scenario\s*[=:]\s*"([A-Z][A-Z0-9_]+)"', txt):
            names.add(m.group(1))
    PATHS = sorted(names)
    return PATHS


def legs_for_day(raw, day, atr_np, move_atr=1.5, max_bars=4):
    r15 = raw["15min"]
    idx = np.flatnonzero(r15["datetime"].dt.strftime("%Y-%m-%d").to_numpy() == day)
    if not len(idx):
        return []
    C = r15["close"].to_numpy(float)
    O = r15["open"].to_numpy(float)
    H = r15["high"].to_numpy(float)
    L = r15["low"].to_numpy(float)
    dts = r15["datetime"]
    a0 = float(np.nanmedian(atr_np[idx])) if np.isfinite(atr_np[idx]).any() else np.nan
    if not np.isfinite(a0) or a0 <= 0:
        return []
    # greedy: a leg starts at a bar and grows while the move keeps going
    legs, k = [], 0
    first = int(idx[0])
    while k < len(idx):
        g0 = int(idx[k])
        a = float(atr_np[g0]) if np.isfinite(atr_np[g0]) else a0
        best = None
        for n in range(1, max_bars + 1):
            j = k + n
            if j >= len(idx):
                break
            g1 = int(idx[j])
            move = C[g1] - C[g0]
            if abs(move) >= move_atr * a:
                best = (j, g1, move)
                break
        if best is None:
            k += 1
            continue
        j, g1, move = best
        s = 1 if move > 0 else -1
        # extend while price keeps making progress in the same direction
        while j + 1 < len(idx):
            g2 = int(idx[j + 1])
            if (C[g2] - C[int(idx[j])]) * s > 0:
                g1, j = g2, j + 1
            else:
                break
        w = slice(max(0, g0 - 24), g0)
        prior_hi, prior_lo = float(np.max(H[w])), float(np.min(L[w]))
        legs.append(dict(
            day=day, start=str(dts.iloc[g0]), end=str(dts.iloc[g1]),
            start_g=g0, end_g=g1, s=s,
            atr=round(a, 2),
            move_atr=round(abs(C[g1] - C[g0]) / a, 2),
            range_atr=round((max(H[g0:g1 + 1]) - min(L[g0:g1 + 1])) / a, 2),
            bars=j - k + 1,
            broke_prior_high=int(float(np.max(H[g0:g1 + 1])) > prior_hi),
            broke_prior_low=int(float(np.min(L[g0:g1 + 1])) < prior_lo),
            broke_swing=int((s > 0 and float(np.max(H[g0:g1 + 1])) > prior_hi)
                            or (s < 0 and float(np.min(L[g0:g1 + 1])) < prior_lo)),
            gave_back=int(((C[g1] - C[g0]) * s) <
                          0.5 * abs(float(np.max(H[g0:g1 + 1]) - np.min(L[g0:g1 + 1])))),
        ))
        k = j + 1
    # merge legs that overlap
    merged = []
    for lg in legs:
        if merged and lg["start_g"] <= merged[-1]["end_g"] + 2:
            m = merged[-1]
            m["end"], m["end_g"] = lg["end"], lg["end_g"]
            continue
        merged.append(dict(lg))
    return merged


def main():
    resdir = sys.argv[1] if len(sys.argv) > 1 else "results/btc_final"
    days = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    sys.path.insert(0, ".")
    from probe_replay import _load_raw, _sim_inputs
    raw = _load_raw("cache/recent")
    Hh, Ll, Cc, Oo, DTS = _sim_inputs(raw)
    r15 = raw["15min"].reset_index(drop=True).assign(
        datetime=lambda d: pd.to_datetime(d["datetime"], utc=True))
    raw = dict(raw)
    raw["15min"] = r15
    # engine ATR: read the atr column off a day-end context (one build per day)
    import io
    from contextlib import redirect_stdout
    from trading_engine.live_context import prepare_live_context
    atr_np = np.full(len(r15), np.nan)
    for day in sorted({d[:10] for d in r15["datetime"].dt.strftime("%Y-%m-%d")}):
        idx = np.flatnonzero(r15["datetime"].dt.strftime("%Y-%m-%d").to_numpy() == day)
        if not len(idx):
            continue
        with redirect_stdout(io.StringIO()):
            ctx = prepare_live_context(raw["15min"], raw["1h"], raw["4h"],
                                       raw["5min"],
                                       as_of=r15["datetime"].iloc[idx[-1]])
        if ctx is None:
            continue
        df = ctx[0].reset_index(drop=True)
        off = idx[-1] + 1 - len(df)
        atr_np[off:idx[-1] + 1] = df["atr"].to_numpy(float)[:len(df)]

    paths = set(path_literals())
    all_legs, silent, gate_rows = [], [], []
    for f in sorted(Path(resdir).glob("*.jsonl")):
        day = f.stem
        if days and day not in days:
            continue
        rows = [json.loads(l) for l in f.open()]
        sig_times = [pd.Timestamp(r["t"]) for r in rows if r.get("decision") == "SIGNAL"]
        legs = legs_for_day(raw, day, atr_np)
        for lg in legs:
            t0, t1 = pd.Timestamp(lg["start"]), pd.Timestamp(lg["end"])
            hit = [t for t in sig_times if t0 - pd.Timedelta(minutes=30) <= t <= t1 + pd.Timedelta(minutes=30)]
            lg["signals"] = [str(t) for t in hit]
            lg["silent"] = not hit
            all_legs.append(lg)
            if hit:
                continue
            silent.append(lg)
            win = [r for r in rows
                   if t0 - pd.Timedelta(minutes=30) <= pd.Timestamp(r["t"]) <= t1 + pd.Timedelta(minutes=30)]
            gates = Counter()
            book_refs = Counter()
            path_of = defaultdict(Counter)
            # fast_replay stores a rolling tail of all earlier defects on each
            # row. Count distinct messages inside this time window, not each
            # repeated snapshot of the same old message.
            seen_defects = set()
            for r in win:
                for d in r.get("defects", []) or []:
                    if d in seen_defects:
                        continue
                    seen_defects.add(d)
                    if d.startswith(("BOOK:", "BOOK OVERRIDE", "SAME-CAMPAIGN STACK")):
                        book_refs[d.split(":")[0][:40]] += 1
                    g = re.sub(r"[-0-9.]+", "#", d)
                    g = re.sub(r"#[#.:]*", "#", g)
                    head = g.split(":")[0][:48].strip()
                    gates[head] += 1
                    for p in paths:
                        if p in d:
                            path_of[head][p] += 1
            lg["gates"] = gates.most_common(8)
            lg["book_refusals"] = book_refs.most_common()
            lg["gate_paths"] = {k: v.most_common(3) for k, v in
                                sorted(path_of.items(), key=lambda kv: -sum(kv[1].values()))[:6]}
            gate_rows.append(lg)
    Path("results").mkdir(exist_ok=True)
    (Path("results") / "silence_audit.json").write_text(
        json.dumps(dict(legs=all_legs, silent=silent), indent=1, default=str))
    print(f"legs found: {len(all_legs)}  silent: {len(silent)}  "
          f"paths known: {len(paths)}")
    for lg in silent:
        print(f"\n{lg['day']} {lg['start'][11:16]}-{lg['end'][11:16]} "
              f"{'UP' if lg['s'] > 0 else 'DOWN'} {lg['move_atr']} ATR in "
              f"{lg['bars']} bars, range {lg['range_atr']} ATR, "
              f"broke_swing={lg['broke_swing']} gave_back={lg['gave_back']}")
        for g, n in lg["gates"]:
            print(f"    {n:3d}x {g}   {lg['gate_paths'].get(g, '')}")
        print(f"    position-book refusals: {lg.get('book_refusals', [])}")
    print("\nSILENT-SPOT GATE CENSUS")
    tot = Counter()
    for lg in silent:
        for g, n in lg["gates"]:
            tot[g] += n
    for g, n in tot.most_common(15):
        print(f"  {n:4d}  {g}")


if __name__ == "__main__":
    main()

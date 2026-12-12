"""Run the fast replay day-by-day in ONE process (low memory, no pool).

The 9-day run needs the same code path as `fast_replay.py`, but the shared VM
has 4 GB and the pool workers were killed. Days are independent, so running
them in sequence in one process gives the same result with one copy of the raw
data and one context at a time.

Usage: python run_serial.py 2026-12-02,...,2026-12-10 [--out results --label X]
"""
from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path

import fast_replay as fr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("days")
    ap.add_argument("--out", default="results")
    ap.add_argument("--label", default="btc_tight")
    ap.add_argument("--data-root", default="cache/recent")
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--ledger-window", type=int, default=8)
    a = ap.parse_args()
    from fast_parity import metrics
    # Enable fast_replay's measured one-context-per-day path; without this
    # env flag the worker rebuilds context for every bar and takes minutes.
    os.environ.setdefault("ATLAS_FAST_DAY", "1")
    out = Path(a.out) / a.label
    out.mkdir(parents=True, exist_ok=True)
    fr._init(a.data_root)
    all_sig = []
    t0 = time.time()
    for d in a.days.split(","):
        s = time.time()
        day, rows, signals, secs = fr._day_worker((d, a.stride, a.ledger_window))
        with (out / (day + ".jsonl")).open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, default=str) + "\n")
        m = metrics(signals)
        (out / (day + ".json")).write_text(
            json.dumps(dict(day=day, decisions=len(rows), signals=signals,
                            metrics=m, seconds=round(secs, 1)), indent=1,
                       default=str))
        all_sig.extend(signals)
        print(f"  [{day}] decisions={len(rows)} signals={len(signals)} "
              f"metrics={json.dumps(m, default=str)} ({secs:.0f}s, "
              f"{time.time() - t0:.0f}s total)", flush=True)
    m = metrics(all_sig)
    (out / "summary.json").write_text(json.dumps(
        dict(label=a.label, days=a.days.split(","), stride=a.stride, metrics=m,
             elapsed_s=round(time.time() - t0, 1)), indent=1, default=str))
    print("TOTAL", json.dumps(m, default=str), flush=True)


if __name__ == "__main__":
    main()

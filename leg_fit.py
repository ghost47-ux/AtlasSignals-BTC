"""Fit the sniper's refusal rule on Dec 2-7, validate on Dec 8-10."""
from __future__ import annotations
import itertools
import pandas as pd
import numpy as np

g = pd.read_csv("/tmp/legs_lb8.csv")
g["dpos"] = np.where(g.s > 0, g.pos24, 1 - g.pos24)
g["room"] = np.where(g.s > 0, g.leg_room_atr, g.leg_room_atr)


def stats(x):
    n = len(x)
    if n == 0:
        return n, 0.0, 0.0
    return n, round((x.st12 == "TP").mean() * 100, 1), round(x.r12.sum(), 2)


fit = g[g.day <= "2026-12-07"]
val = g[g.day >= "2026-12-08"]
print("FIT", stats(fit))
print("VAL", stats(val))

conds = {
    "body>=1.0": lambda x: x.disp_body_atr >= 1.0,
    "body>=1.2": lambda x: x.disp_body_atr >= 1.2,
    "rng<=2.0": lambda x: x.disp_rng_atr <= 2.0,
    "rng<=1.8": lambda x: x.disp_rng_atr <= 1.8,
    "age>=2": lambda x: x.age >= 2,
    "age>=3": lambda x: x.age >= 3,
    "risk<=1.0": lambda x: x.risk_atr <= 1.0,
    "risk<=0.9": lambda x: x.risk_atr <= 0.9,
    "dpos<=0.75": lambda x: x.dpos <= 0.75,
    "dpos<=0.7": lambda x: x.dpos <= 0.70,
    "dpos>=0.25": lambda x: x.dpos >= 0.25,
    "gap<=0.4": lambda x: x.gap_from_disp_close_atr <= 0.40,
    "retr<=0.6": lambda x: x.retr_share <= 0.60,
    "struct": lambda x: x.broke_structure == 1,
    "wick<=0.5": lambda x: x.wick_share <= 0.50,
    "room>=0.5": lambda x: x.room >= 0.50,
    "room<=2.5": lambda x: x.room <= 2.5,
}

keys = list(conds)
res = []
for r in (1, 2, 3):
    for combo in itertools.combinations(keys, r):
        f = fit.copy()
        v = val.copy()
        for c in combo:
            f = f[conds[c](f)]
            v = v[conds[c](v)]
        fn, fw, fr = stats(f)
        vn, vw, vr = stats(v)
        if fn < 8:
            continue
        res.append((fn, fw, fr, vn, vw, vr, combo))
res.sort(key=lambda x: (-(x[1] + (x[4] if x[3] else 0)), -x[3]))
print("\nFIT n, FIT WR, FIT sumR | VAL n, VAL WR, VAL sumR | rule")
for fn, fw, fr, vn, vw, vr, combo in res[:25]:
    print(f"{fn:4d} {fw:5.1f} {fr:+7.2f} | {vn:3d} {vw:5.1f} {vr:+7.2f} | {' & '.join(combo)}")

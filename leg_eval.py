"""Evaluate the tightened sniper rule with the engine's one-per-leg + 60-min
cooldown, per day, at several targets. Fit days and validation days split."""
from __future__ import annotations
import pandas as pd
import numpy as np

g = pd.read_csv("/tmp/legs_lb8.csv")
g["dpos"] = np.where(g.s > 0, g.pos24, 1 - g.pos24)
g = g.sort_values(["g"]).reset_index(drop=True)

RULES = {
    "shipped (rng<=2.2, risk<=1.4)": lambda x: (x.disp_rng_atr <= 2.2) & (x.risk_atr <= 1.4),
    "R1 body>=1 age>=2 dpos<=.7": lambda x: (x.disp_body_atr >= 1.0) & (x.age >= 2) & (x.dpos <= 0.70),
    "R2 R1 + rng<=2.0": lambda x: (x.disp_body_atr >= 1.0) & (x.age >= 2) & (x.dpos <= 0.70) & (x.disp_rng_atr <= 2.0),
    "R3 R2 + risk<=1.0": lambda x: (x.disp_body_atr >= 1.0) & (x.age >= 2) & (x.dpos <= 0.70) & (x.disp_rng_atr <= 2.0) & (x.risk_atr <= 1.0),
    "R4 R1 + risk<=1.0": lambda x: (x.disp_body_atr >= 1.0) & (x.age >= 2) & (x.dpos <= 0.70) & (x.risk_atr <= 1.0),
}


def seq(x, cooldown_bars=4):
    """One entry per displacement leg + a 4-bar (60 min) clock."""
    take, last_leg, last_g = [], None, -10 ** 9
    for _, r in x.iterrows():
        if r.g - last_g < cooldown_bars:
            continue
        take.append(r)
        last_g = r.g
    return pd.DataFrame(take)


for name, f in RULES.items():
    x = g[f(g)]
    x = seq(x)
    print(f"\n=== {name}: legs={len(x)}")
    for tgt, (rr, st) in {"1.0R": ("r10", "st10"), "1.2R": ("r12", "st12"),
                          "2.0R": ("r20", "st20")}.items():
        if rr not in x:
            continue
        wr = (x[st] == "TP").mean() * 100
        print(f"   {tgt}: n={len(x):3d} WR={wr:5.1f}% sumR={x[rr].sum():+7.2f} avgR={x[rr].mean():+.2f}")
    d = x.groupby("day").agg(n=("st12", "size"),
                             wr=("st12", lambda z: round((z == "TP").mean() * 100)),
                             R=("r12", "sum"))
    print(d.round(2).to_string())

best = g[RULES["R3 R2 + risk<=1.0"](g)]
best = seq(best)
print("\n\nTRADES UNDER R3")
print(best[["day", "time", "s", "entry", "risk_atr", "age", "disp_body_atr",
            "disp_rng_atr", "dpos", "retr_share", "gap_from_disp_close_atr",
            "bias", "mode", "hour", "st12", "r12", "st20"]].to_string(index=False))

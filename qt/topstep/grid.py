"""Phase 2/3 grids for the Topstep 50K readiness study. python -m qt.topstep.grid -> data/topstep/*.csv
Selection on 2017-22 starts (DEV); headline numbers are 2023-26 starts (CONF); every config also re-run with all trade
$ x 0.875 (real-MNQ check) as a sensitivity."""
from __future__ import annotations

import itertools
import json

import pandas as pd

from . import sim
from .study import OUT, PRICES, eval_stats, fsplit, funded, funded_stats, load, run_eval, split


def eval_configs():
    C = []
    for n in range(1, 7):
        for dps in (0, 300, 450):
            for dll in (0, 1000):
                C.append((f"fixed {n} MNQ" + (f", day stop +${dps}/MNQ" if dps else "") + (", firm DLL" if dll else ""),
                          "fixed", dict(n=n, dps=dps * n, firm_dll=dll)))
    for R in (300, 450, 600, 900, 1200, 1500):
        for skip in (False, True):
            for dll in (0, 1000):
                C.append((f"risk ${R}/trade" + (" skip-if-0" if skip else "") + (", firm DLL" if dll else ""), "vol-adjusted risk",
                          dict(mode="risk", R=R, skip0=skip, max_n=6, dps=1350, firm_dll=dll)))
    for f in (0.2, 0.3, 0.4, 0.5):
        for dll in (0, 1000):
            C.append((f"{int(f*100)}% of remaining drawdown per trade" + (", firm DLL" if dll else ""), "remaining-drawdown",
                      dict(mode="dd", f=f, max_n=6, dps=1350, firm_dll=dll)))
    for D in (500, 750, 1000, 1500):
        for dll in (0, 1000):
            C.append((f"remaining target / ${D}" + (", firm DLL" if dll else ""), "profit-target",
                      dict(mode="target", D=D, max_n=6, dps=1350, firm_dll=dll)))
    for n in (2, 3, 4):
        for L, m in ((2, 0.5), (3, 0.5), (2, 0.34)):
            C.append((f"fixed {n} + after {L} losing days x{m}", "consecutive-loss",
                      dict(n=n, consec_L=L, consec_mult=m, dps=450 * n, firm_dll=1000)))
        for x, nn in ((500, 1), (1000, 1), (1000, 2)):
            C.append((f"fixed {n} + <= {nn} MNQ when < ${x} to target", "near-target",
                      dict(n=n, near_x=x, near_n=nn, dps=450 * n, firm_dll=1000)))
        for c in (0.30, 0.45):
            C.append((f"fixed {n} + stop day at {int(c*100)}% of target", "consistency-aware",
                      dict(n=n, cons_c=c, firm_dll=1000)))
        for dl in (500, 750):
            C.append((f"fixed {n} + personal day loss cap ${dl}", "daily-loss",
                      dict(n=n, dlc=dl, dps=450 * n, firm_dll=1000)))
        C.append((f"fixed {n} + skip if room < 1.25x stop", "room-guard", dict(n=n, min_room_r=1.25, dps=450 * n, firm_dll=1000)))
    return C


def run_evals():
    rows = []
    H = {"noise": load("noise"), "orb": load("orb")}
    for strat in ("noise", "orb"):
        cfgs = eval_configs() if strat == "noise" else [(f"fixed {n} MNQ", "fixed", dict(n=n)) for n in range(1, 7)]
        for name, fam, kw in cfgs:
            for hc in (1.0, 0.875):
                p = sim.policy(haircut=hc, **kw)
                R = run_eval(H[strat], p)
                dv, cf = split(R)
                price = PRICES["nofee_dll"] if kw.get("firm_dll") else PRICES["standard"]
                rows.append(dict(strategy=strat, family=fam, config=name, haircut=hc,
                                 **{f"dev_{k}": v for k, v in eval_stats(dv, price).items()},
                                 **{f"conf_{k}": v for k, v in eval_stats(cf, price).items()},
                                 params=json.dumps(kw)))
        print("evals", strat, len(rows), flush=True)
    return pd.DataFrame(rows)


def run_funded():
    H = load("noise")
    rows = []
    for n, dll, path, cush, dps, dlc in itertools.product((1, 2), (0, 1000), (0, 1), (1000, 1500, 2000, 2500, 3000),
                                                       (0, 600), (0, 500)):
        if n == 2 and (dps or dlc):
            continue
        cap = (2000 if path == 0 else 3000) * (2 if dll else 1)
        for hc in (1.0, 0.875):
            p = sim.policy(n=n, firm_dll=dll, dps=dps, dlc=dlc, haircut=hc)
            F = funded(H, p, path, cap, cush)
            dv, cf = fsplit(F)
            rows.append(dict(n=n, dll=dll, path="standard" if path == 0 else "consistency", cap=cap, cushion=cush,
                             day_profit_stop=dps, day_loss_cap=dlc, haircut=hc,
                             **{f"dev_{k}": v for k, v in funded_stats(dv).items()},
                             **{f"conf_{k}": v for k, v in funded_stats(cf).items()}))
    print("funded", len(rows), flush=True)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    E = run_evals(); E.to_csv(OUT / "eval_grid.csv", index=False)
    F = run_funded(); F.to_csv(OUT / "funded_grid.csv", index=False)
    print("done")

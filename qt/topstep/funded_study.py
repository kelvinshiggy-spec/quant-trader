"""Express Funded: Standard vs Consistency payout path x withdrawal policy x funded size (Dec 6 master brief).

    python -m qt.topstep.funded_study     -> data/topstep/funded/funded_study.json + .csv

Rules (help.topstep.com Payout Policy + Consistency articles, read 2026-12-06):
  Standard: 5 winning days >= $150, positive net since the last payout (first exempt), up to 50% of balance,
            cap $4,000 per request with the DLL bought at checkout (ours); Consistency: >= 3 trading days, largest day
            <= 40% of net profit since the last payout, up to 50% of balance, cap $6,000 with DLL. Both: 90/10 split,
            minimum $125, MLL $0 after the first payout (balance itself is the floor), counts restart after a payout.
Funded trading uses only sessions after the start (each start date is a fresh XFA; no evaluation profit carried).
Choice made on 2017-22 starts (DEV); 2023-26 (CONF) reported. One XFA, 250-session horizon (about a year).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import sim
from .study import CONF, DEV, PLAN, load

OUT = Path("data/topstep/funded")
HZ = 250
CAPS = {0: 4000.0, 1: 6000.0}


def run_one(H, pf, path, cap, cushion, idx, hz=HZ):
    pay = np.zeros(hz)
    rows = []
    for s in idx:
        pay[:] = 0
        b, bal = sim.funded_run(pf, int(s), hz, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["mdd"], path, cap, cushion,
                                pay, H["ncap"])
        if b == -2:
            continue                                   # horizon ran past the data: outcome unknown
        k = np.nonzero(pay)[0]
        rows.append(dict(breach=b, n_pay=len(k), first_k=int(k[0]) if len(k) else -1,
                         first_amt=float(pay[k[0]]) if len(k) else 0.0, total=float(pay.sum()),
                         alive120=(b < 0 or b >= 120), end_bal=bal))
    R = pd.DataFrame(rows)
    if R.empty:
        return {}
    fk = R.loc[R.first_k >= 0, "first_k"]
    return dict(starts=len(R), alive120=round(R.alive120.mean(), 3), lost_within_year=round((R.breach >= 0).mean(), 3),
                p_first=round((R.n_pay >= 1).mean(), 3), p_second=round((R.n_pay >= 2).mean(), 3),
                p_third=round((R.n_pay >= 3).mean(), 3), p_fifth=round((R.n_pay >= 5).mean(), 3),
                median_days_to_first=float(fk.median()) if len(fk) else None,
                median_first_net=round(float(R.loc[R.n_pay >= 1, "first_amt"].median()), 0) if (R.n_pay >= 1).any() else 0,
                net_per_year_mean=round(R.total.mean(), 0), net_per_year_median=round(R.total.median(), 0),
                net_per_month_mean=round(R.total.mean() / 12, 0))


def main():
    H = load("noise")
    d = pd.to_datetime(pd.Series(H["dates"]))
    dev = np.nonzero(((d >= DEV[0]) & (d <= DEV[1])).to_numpy())[0]
    conf = np.nonzero((d >= CONF[0]).to_numpy())[0]
    rows = []
    for n in (1, 2, 3):
        for path in (0, 1):
            for cushion in (0.0, 1000.0, 2000.0, 2500.0, 3500.0):
                for wcap in ("max", 1000.0, 500.0):
                    cap = CAPS[path] if wcap == "max" else min(CAPS[path], wcap)
                    pf = sim.policy(n=n, firm_dll=1000)
                    for lab, idx in (("DEV", dev), ("CONF", conf)):
                        r = run_one(H, pf, path, cap, cushion, idx)
                        rows.append(dict(size=n, path=("Standard", "Consistency")[path], cushion=cushion,
                                         withdraw=("max" if wcap == "max" else f"<= {int(wcap)}"), sample=lab, **r))
    R = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    R.to_csv(OUT / "funded_study.csv", index=False)
    dv = R[R["sample"] == "DEV"]
    ok = dv[dv.alive120 >= 0.60]
    best = ok.sort_values("net_per_year_mean", ascending=False).iloc[0]
    # survival-first tie-break: within $300/yr of the best DEV net -> highest alive120
    near = ok[ok.net_per_year_mean >= best.net_per_year_mean - 300].sort_values("alive120", ascending=False).iloc[0]
    key = ["size", "path", "cushion", "withdraw"]
    pick = {k: near[k] for k in key}
    conf_row = R[(R["sample"] == "CONF") & (R[key] == pd.Series(pick)).all(axis=1)].iloc[0].to_dict()
    cur = R[(R["size"] == 1) & (R.path == "Standard") & (R.cushion == 2500.0) & (R.withdraw == "max")]
    res = dict(rule="DEV (2017-22 starts) max mean net payouts/yr with alive120 >= 60%; ties within $300 -> higher alive120",
               pick=pick, pick_dev=near.to_dict(), pick_conf=conf_row,
               current_config=cur.to_dict("records"),
               path_compare={lab: R[(R["sample"] == lab) & (R["size"] == 1) & (R.withdraw == "max") & (R.cushion == 2500.0)]
                             .to_dict("records") for lab in ("DEV", "CONF")})
    (OUT / "funded_study.json").write_text(json.dumps(res, indent=1, default=str))
    show = R[(R.withdraw == "max") & (R.cushion.isin([0.0, 2500.0]))][["sample", "size", "path", "cushion", "alive120",
                                                                         "p_first", "p_second", "p_third",
                                                                         "median_days_to_first", "median_first_net",
                                                                         "net_per_month_mean"]]
    print(show.to_string(index=False))
    print("PICK", json.dumps(pick, default=str), "DEV", near[["alive120", "net_per_year_mean"]].to_dict(),
          "CONF", {k: conf_row[k] for k in ("alive120", "net_per_year_mean", "p_first", "median_days_to_first")})


if __name__ == "__main__":
    main()

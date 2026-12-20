"""Five-account lifecycle (Phase 5): 5 slots, staggered starts, each slot runs a 50K Combine (No Activation Fee + DLL,
$85/month) -> XFA (1 MNQ, Standard payouts, retained cushion) -> on breach a new Combine. All slots trade the same
signal on the same days (fully correlated). Live call-up scenarios end the automated programme: Topstep closes ALL
XFAs on call-up and the API may not trade Live accounts.

python -m qt.topstep.lifecycle"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import sim
from .study import OUT, PLAN, load

MONTHLY, API = 85.0, 14.5
EVAL = dict(n=3, dps=1350, firm_dll=1000, consec_L=2, consec_mult=0.5, near_x=1000, near_n=1)
FUND = dict(n=1, firm_dll=1000)
CUSHION, CAP = 2500.0, 4000.0


def precompute(H, ev, fu, hz=260, haircut=1.0):
    pe, pf = sim.policy(haircut=haircut, **ev), sim.policy(haircut=haircut, **fu)
    N = len(H["dates"])
    E = np.zeros((N, 2), int)
    Fb = np.full(N, -1)
    Fp = {}
    pay = np.zeros(hz)
    for s in range(N):
        st, u, _, _ = sim.eval_run(pe, s, hz, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["target"], PLAN["mdd"],
                                   PLAN["cons"], PLAN["min_days"], H["ncap"])
        E[s] = st, u
        pay[:] = 0
        b, _ = sim.funded_run(pf, s, hz, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["mdd"], 0, CAP, CUSHION, pay, H["ncap"])
        Fb[s] = b
        nz = np.nonzero(pay)[0]
        Fp[s] = list(zip(nz.tolist(), pay[nz].tolist()))
    return E, Fb, Fp


def programme(P, E, Fb, Fp, hz=250, slots=5, stagger=5, callup_after=None):
    end = P + hz
    events, fees, evals, funded_at = [], [], 0, []
    for i in range(slots):
        t = P + i * stagger
        while t < end:
            st, u = E[t]
            evals += 1
            fees.append((t, MONTHLY * np.ceil(max(min(u, end - t), 1) / 21.0)))
            if st == 1 and t + u < end:
                f = t + u
                funded_at.append((f, i, +1))
                for k, a in Fp[f]:
                    if f + k < end and (Fb[f] < 0 or k <= Fb[f]):
                        events.append((f + k, a))
                b = Fb[f]
                if b >= 0 and f + b < end:
                    funded_at.append((f + b, i, -1))
                    t = f + b + 1
                else:
                    t = end
            elif st == 0:
                t = t + u
            else:
                t = end
    events.sort()
    cut = end
    if callup_after and len(events) >= callup_after:
        cut = events[callup_after - 1][0] + 1
    paid = sum(a for d, a in events if d < cut)
    fee = sum(x for d, x in fees if d < cut) + API * np.ceil((cut - P) / 21.0)
    alive, t5 = 0, None
    for d, i, s in sorted(funded_at):
        if d >= cut:
            break
        alive += s
        if alive >= 5 and t5 is None:
            t5 = d - P
    return dict(paid=paid, fees=fee, net=paid - fee, evals=evals, to5=t5, n_pay=sum(1 for d, a in events if d < cut),
                ended=cut - P, first_pay=(events[0][0] - P) if events else None)


def summarise(rows):
    R = pd.DataFrame(rows)
    return dict(starts=len(R), reach5=round(float(R["to5"].notna().mean()), 3),
                median_to5=float(R["to5"].median()) if R["to5"].notna().any() else None,
                payouts_mean=round(float(R["paid"].mean())), payouts_median=round(float(R["paid"].median())),
                fees_mean=round(float(R["fees"].mean())), net_mean=round(float(R["net"].mean())),
                net_median=round(float(R["net"].median())), net_p10=round(float(R["net"].quantile(0.1))),
                net_p90=round(float(R["net"].quantile(0.9))), p_loss=round(float((R["net"] < 0).mean()), 3),
                evals_mean=round(float(R["evals"].mean()), 1), payout_count=round(float(R["n_pay"].mean()), 1),
                first_payout_median=float(R["first_pay"].median()) if R["first_pay"].notna().any() else None)


def run(haircut=1.0):
    H = load("noise")
    D = H["dates"]
    E, Fb, Fp = precompute(H, EVAL, FUND, haircut=haircut)
    out = {}
    for label, lo, hi in (("DEV 2017-22", "2017-01-01", "2022-12-31"), ("CONF 2023-25", "2023-01-01", "2025-11-28")):
        idx = [i for i, d in enumerate(D) if pd.Timestamp(lo).date() <= d <= pd.Timestamp(hi).date() and i + 260 < len(D)]
        for slots, stg in ((1, 0), (5, 5), (5, 0)):
            for cu in (None, 5, 10):
                key = f"{label} | {slots} acct{'s' if slots > 1 else ''}{' staggered weekly' if slots > 1 and stg else (' same day' if slots > 1 else '')} | call-up {'never' if cu is None else f'after payout #{cu}'}"
                out[key] = summarise([programme(P, E, Fb, Fp, slots=slots, stagger=stg, callup_after=cu) for P in idx])
    return out


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"base": run(1.0), "haircut_0.875": run(0.875),
           "config": dict(eval=EVAL, funded=FUND, cushion=CUSHION, cap=CAP, monthly=MONTHLY, api=API)}
    (OUT / "lifecycle.json").write_text(json.dumps(res, indent=1, default=float))
    for k, v in res["base"].items():
        print(k, v)

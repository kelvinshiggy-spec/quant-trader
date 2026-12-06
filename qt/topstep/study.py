"""Topstep 50K readiness study (Dec 6 2026). Existing strategies only; Noise champion entries/exits unchanged.

python -m qt.topstep.study [--quick]

Selection on attempts started 2017-2022 (DEV); every headline number is attempts started 2023-2026 (CONF).
Trade $ = today's MNQ value of each trade (usd_now); sensitivity x0.875 = the real-MNQ check (49 recent trades: real
MNQ $3,559 vs QQQ-proxy $4,069)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import sim

OUT = Path("data/topstep")
DEV = ("2017-01-01", "2022-12-31")
CONF = ("2023-01-01", "2026-12-31")
WITHIN = (2, 3, 5, 10, 15, 20, 30)
SRC = {"noise": "data/mb/trades_A_noise.csv", "orb": "data/mb/trades_B_orb.csv"}
PLAN = dict(target=3000.0, mdd=2000.0, cons=0.55, min_days=2)
PRICES = {  # 50K, help.topstep.com pricing article read 2026-12-06
    "standard": dict(monthly=49.0, reset=49.0, activation=149.0),
    "nofee": dict(monthly=95.0, reset=95.0, activation=0.0),
    "nofee_dll": dict(monthly=85.0, reset=85.0, activation=0.0),
    "standard_dll": dict(monthly=49.0, reset=49.0, activation=149.0),
}
API_MONTHLY = 14.5


def sessions():
    import exchange_calendars as xc
    c = xc.get_calendar("XNYS")
    s = c.sessions_in_range("2016-01-04", "2026-12-04")
    return [d.date() for d in s]


def load(name="noise"):
    X = pd.read_csv(SRC[name])
    T = pd.DataFrame(dict(date=X["date"], pnl=X["usd_now"], mae=X["mae_usd_now"], risk=X["risk_usd_now"],
                          entry_min=X["entry_min"]))
    return sim.prepare(T, sessions())


def run_eval(H, p, horizon=250):
    D = H["dates"]
    s0 = int(np.searchsorted(D, pd.Timestamp(DEV[0]).date()))
    rows = []
    for s in range(s0, len(D)):
        st, u, days, nm = sim.eval_run(p, s, horizon, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["target"],
                                       PLAN["mdd"], PLAN["cons"], PLAN["min_days"], H["ncap"])
        if st == 2 and s + u >= len(D):
            continue                         # ran out of data: not counted
        rows.append((D[s], st, u, nm))
    return pd.DataFrame(rows, columns=["start", "st", "used", "nmax"])


def split(R):
    st = pd.to_datetime(R["start"])
    return R[(st >= DEV[0]) & (st <= DEV[1])], R[st >= CONF[0]]


def attempt_cost(u, price, failed):
    months = np.ceil(np.maximum(u, 1) / 21.0)
    return price["monthly"] * months + (price["reset"] - price["monthly"]) * 0  # reset modelled at the attempt level


def eval_stats(R, price=PRICES["standard"]):
    if not len(R):
        return {}
    p = (R["st"] == 1).to_numpy()
    f = (R["st"] == 0).to_numpy()
    u = R["used"].to_numpy()
    pr = float(p.mean())
    # each attempt: first one billed monthly; a failure is followed by a reset (same price) -> cost per attempt
    months = np.ceil(np.maximum(u, 1) / 21.0)
    fee = price["monthly"] * months
    o = dict(n=len(R), pass_rate=round(pr, 3), fail_rate=round(float(f.mean()), 3),
             median_days=float(np.median(u[p])) if p.any() else None,
             p25_days=float(np.percentile(u[p], 25)) if p.any() else None,
             attempts_per_pass=round(1 / pr, 2) if pr else None,
             eval_cost_per_pass=round(float(fee.mean()) / pr + price["activation"], 0) if pr else None,
             sessions_per_pass=round(float(u.mean()) / pr, 1) if pr else None)
    for k in WITHIN:
        o[f"in_{k}"] = round(float((p & (u <= k)).mean()), 4)
    return o


def funded(H, p, path, cap, cushion, horizon=250, start_from=None):
    D = H["dates"]
    s0 = int(np.searchsorted(D, pd.Timestamp(start_from or DEV[0]).date()))
    rows = []
    pay = np.zeros(horizon)
    for s in range(s0, len(D)):
        pay[:] = 0.0
        b, bal = sim.funded_run(p, s, horizon, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["mdd"], path, cap, cushion, pay, H["ncap"])
        if b == -2:
            continue
        nz = np.nonzero(pay)[0]
        rows.append(dict(start=D[s], breach=int(b), end_bal=bal, n_pay=len(nz), paid=float(pay.sum()),
                         first=int(nz[0]) if len(nz) else -1, paid120=float(pay[:120].sum()),
                         pay_idx=nz.tolist(), pay_amt=pay[nz].round(2).tolist()))
    return pd.DataFrame(rows)


def funded_stats(F):
    if not len(F):
        return {}
    alive = lambda k: float(((F["breach"] < 0) | (F["breach"] >= k)).mean())
    return dict(n=len(F), alive_60=round(alive(60), 3), alive_120=round(alive(120), 3), alive_250=round(alive(250), 3),
                p_first_payout=round(float((F["n_pay"] >= 1).mean()), 3), p_2nd=round(float((F["n_pay"] >= 2).mean()), 3),
                p_3rd=round(float((F["n_pay"] >= 3).mean()), 3), payouts_mean=round(float(F["n_pay"].mean()), 2),
                paid_year=round(float(F["paid"].mean()), 0), paid_120=round(float(F["paid120"].mean()), 0),
                paid_median=round(float(F["paid"].median()), 0),
                days_to_first_median=float(F.loc[F["first"] >= 0, "first"].median() + 1) if (F["first"] >= 0).any() else None,
                end_balance_mean=round(float(F["end_bal"].mean()), 0))


def fsplit(F):
    st = pd.to_datetime(F["start"])
    return F[(st >= DEV[0]) & (st <= DEV[1])], F[st >= CONF[0]]


if __name__ == "__main__":
    print("use qt.topstep.grid")

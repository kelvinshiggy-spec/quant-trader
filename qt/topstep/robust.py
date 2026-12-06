"""Robustness for the Dec 6 master brief: 10,000-path block-bootstrap Monte Carlo of the Combine plan + 1-5 account
programme with cash reserve and correlated-failure statistics.

    python -m qt.topstep.robust   -> data/topstep/robust/robust.json

Monte Carlo: paths of 260 sessions built from 20-session blocks drawn (with replacement) from the 2017-2026 session
history of the frozen champion's trades (today's MNQ $). Blocks keep streaks, volatility clusters and within-day trade
order. It measures path luck given the historical edge; it is not new market data and cannot validate the edge.
Accounts: the pre-registered Combine plan -> XFA 1 MNQ Standard ($2,500 cushion) on every slot, slots started one week
apart, all trading the same signal (fully correlated), $85/month per Combine + $14.50/month API, one-year horizon.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import sim
from .lifecycle import API, CAP, CUSHION, EVAL, FUND, MONTHLY, precompute
from .study import PLAN, load

OUT = Path("data/topstep/robust")


def bootstrap_paths(H, B=10000, L=260, block=20, seed=11):
    rng = np.random.default_rng(seed)
    N = len(H["dates"])
    nb = L // block
    res = np.zeros((B, 3))
    pe = sim.policy(**EVAL)
    ptr, pnl, mae, risk = H["ptr"], H["pnl"], H["mae"], H["risk"]
    for b in range(B):
        st = rng.integers(0, N - block, nb)
        sess = (st[:, None] + np.arange(block)).ravel()
        cnt = ptr[sess + 1] - ptr[sess]
        idx = np.concatenate([np.arange(ptr[s], ptr[s + 1]) for s in sess]) if cnt.sum() else np.zeros(0, int)
        p2 = np.r_[0, np.cumsum(cnt)]
        r = sim.eval_run(pe, 0, L, p2, pnl[idx], mae[idx], risk[idx], PLAN["target"], PLAN["mdd"], PLAN["cons"],
                         PLAN["min_days"], np.full(L, -1.0))
        res[b] = (r[0], r[1], r[2])
    st = res[:, 0]
    days = res[st == 1, 2]
    out = dict(paths=B, block=block, pass_rate=round(float((st == 1).mean()), 3), fail_rate=round(float((st == 0).mean()), 3),
               open_after_260=round(float((st == 2).mean()), 3),
               pass_rate_5_95=None, median_trading_days=float(np.median(days)), mean_trading_days=round(float(days.mean()), 1))
    for w in (1, 2, 3, 5, 10, 15, 20):
        out[f"within_{w}d"] = round(float((days <= w).sum() / B), 4)
    # sampling spread of the pass rate across 20 independent 500-path batches
    br = [(st[i::20] == 1).mean() for i in range(20)]
    out["pass_rate_5_95"] = [round(float(np.quantile(br, 0.05)), 3), round(float(np.quantile(br, 0.95)), 3)]
    return out


def programme_tl(P, E, Fb, Fp, hz=250, slots=1, stagger=5):
    """lifecycle.programme with a cash timeline (fees out, payouts in) and per-slot breach days."""
    end = P + hz
    cash = np.zeros(hz)
    breaches, payouts, alive_days = [], 0, np.zeros(hz)
    for i in range(slots):
        t = P + i * stagger
        cash[0] -= 0
        while t < end:
            st, u = E[t]
            months = int(np.ceil(max(min(u, end - t), 1) / 21.0))
            for m in range(months):
                if t + 21 * m < end:
                    cash[t + 21 * m - P] -= MONTHLY
            if st == 1 and t + u < end:
                f = t + u
                b = Fb[f]
                last = f + b if b >= 0 else end
                alive_days[f - P:min(last, end) - P] += 1
                for k, a in Fp[f]:
                    if f + k < end and (b < 0 or k <= b):
                        cash[f + k - P] += a
                        payouts += 1
                if b >= 0 and f + b < end:
                    breaches.append(f + b - P)
                    t = f + b + 1
                else:
                    t = end
            elif st == 0:
                t = t + u
            else:
                t = end
    for m in range(0, hz, 21):
        cash[m] -= API
    cum = np.cumsum(cash)
    return dict(net=float(cum[-1]), reserve=float(-min(cum.min(), 0.0)), payouts=payouts, breaches=breaches,
                all_lost_same_day=int(slots > 1 and any(breaches.count(d) >= slots for d in set(breaches))),
                max_alive=int(alive_days.max()), peak_month_fees=float(-cash.min()))


def accounts(H):
    E, Fb, Fp = precompute(H, EVAL, FUND)
    D = H["dates"]
    out = {}
    for label, lo, hi in (("DEV 2017-22", "2017-01-01", "2022-12-31"), ("CONF 2023-25", "2023-01-01", "2025-11-28")):
        idx = [i for i, d in enumerate(D) if pd.Timestamp(lo).date() <= d <= pd.Timestamp(hi).date() and i + 260 < len(D)]
        for slots in (1, 2, 3, 4, 5):
            R = pd.DataFrame([programme_tl(P, E, Fb, Fp, slots=slots) for P in idx])
            nb = R.breaches.map(len)
            same = R.breaches.map(lambda b: sum(1 for d in set(b) if b.count(d) >= 2))
            out[f"{label} | {slots}"] = dict(
                net_mean_yr=round(R.net.mean()), net_median_yr=round(R.net.median()), net_per_month=round(R.net.mean() / 12),
                p_loss=round(float((R.net < 0).mean()), 3), net_p10=round(R.net.quantile(0.1)),
                reserve_median=round(R.reserve.median()), reserve_p90=round(R.reserve.quantile(0.9)),
                funded_breaches_mean=round(float(nb.mean()), 2),
                p_two_or_more_lost_same_day=round(float((same > 0).mean()), 3),
                p_reach_all_funded_at_once=round(float((R.max_alive >= slots).mean()), 3))
    return out


def main():
    H = load("noise")
    OUT.mkdir(parents=True, exist_ok=True)
    res = dict(note=__doc__, monte_carlo=bootstrap_paths(H), accounts=accounts(H),
               config=dict(eval=EVAL, funded=FUND, cushion=CUSHION, cap=CAP, monthly=MONTHLY, api=API))
    (OUT / "robust.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res["monte_carlo"]))
    for k, v in res["accounts"].items():
        print(k, v)


if __name__ == "__main__":
    main()

"""Section 6 of qt/complement/PROTOCOL.md: $1k / $2.5k / $5k / $10k per month with five COPIED Topstep accounts.

Every slot trades the same signals on the same historical days (losses fully correlated). Rolling ladder: slot k starts
its first Combine on day s + k*stagger; a failed Combine is replaced the next session (new fee); a passed Combine becomes
an XFA that trades until it breaches or the year ends; a breached XFA is replaced by a new Combine. Topstep caps at
5 XFAs. Fees: Combine monthly price per started 21 sessions, API subscription once. Payouts: qt/dual/sim.funded_run
(Standard path: 5 winning days >= $150, 50% of balance up to the cap, keep the cushion, 90% split).
Income is pre-tax. One year = 250 sessions; a start every 5 sessions."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from qt.dual import sim as S

COMBINE_MONTHLY = 85.0      # 50K Buying Power DLL, No Activation Fee (Kelvin's plan, price as of 2026-12-06)
API_MONTHLY = 14.50


def year(H, pe, pf, s, slots=5, stagger=5, Hz=250, cap=4000.0, cushion=2500.0):
    ptr, pnl, mae, eng, risk = H['ptr'], H['pnl'], H['mae'], H['eng'], H['risk']
    N = len(ptr) - 1
    end = min(N, s + Hz)
    fees = API_MONTHLY * math.ceil(Hz / 21); paid = 0.0; evals = 0; breaches = 0
    funded_days = np.zeros(Hz, np.int16)
    for k in range(slots):
        t = s + k * stagger
        while t < end:
            st, u = S.eval_run(pe, t, end - t, ptr, pnl, mae, eng, risk)
            evals += 1
            fees += COMBINE_MONTHLY * math.ceil(max(u, 1) / 21)
            if st != 1:
                t += max(u, 1)
                continue
            f0 = t + u
            if f0 >= end:
                break
            b, npay, pd_ = S.funded_run(pf, f0, end - f0, ptr, pnl, mae, eng, risk, cap, cushion)
            paid += pd_
            if b >= 0:
                breaches += 1
                funded_days[f0 - s:f0 - s + b] += 1
                t = f0 + b + 1
            else:
                funded_days[f0 - s:end - s] += 1
                break
    return dict(fees=fees, paid=paid, net=paid - fees, evals=evals, breaches=breaches,
                avg_funded=float(funded_days[:end - s].mean()), max_funded=int(funded_days.max()))


def study(T, sessions, eval_units=3, fund_units=1, slots=5, a='2017-01-01', b='2025-11-30'):
    H = S.prepare(T, sessions)
    pe = S.pol(eval_units, 0)
    pf = S.pol(fund_units, 0, dps=0.0, consec_L=0, near_x=0.0)
    D = H['dates']
    s0 = int(np.searchsorted(D, pd.Timestamp(a).date())); s1 = int(np.searchsorted(D, pd.Timestamp(b).date()))
    rows = []
    for s in range(s0, min(s1, len(D) - 250), 5):
        r = year(H, pe, pf, s, slots=slots); r['start'] = D[s]; rows.append(r)
    return pd.DataFrame(rows)


def summarize(Y, targets=(1000, 2500, 5000, 10000)):
    net = Y['net']
    out = dict(years=int(len(Y)), net_mean=round(float(net.mean()), 0), net_p10=round(float(net.quantile(.1)), 0),
               net_p50=round(float(net.median()), 0), net_p90=round(float(net.quantile(.9)), 0),
               p_losing_year=round(float((net < 0).mean()), 3), fees_mean=round(float(Y['fees'].mean()), 0),
               evals_mean=round(float(Y['evals'].mean()), 1), xfa_breaches_mean=round(float(Y['breaches'].mean()), 1),
               avg_funded_accounts=round(float(Y['avg_funded'].mean()), 2))
    for t in targets:
        out[f'p_{t}_per_month'] = round(float((net >= 12 * t).mean()), 3)
    return out

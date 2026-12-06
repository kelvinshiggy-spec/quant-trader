"""Topstep Trading Combine + Express Funded Account simulator with per-trade, state-aware sizing (spec sections 9,
10, 21). Rules come from qt/core/config/firms/topstep.json (official help centre, read 2026-12-06).

Per trade inputs ($ per ONE micro contract, after costs): pnl, risk (stop distance incl. costs), mae (worst open
P&L, <= 0). Sizing modes:
  ('fixed', n)          n micros every trade
  ('usd', x)            floor(x / risk) micros, trade skipped if even 1 micro risks more than x
  ('mll', f)            floor(f x remaining loss allowance / risk) micros (allowance = balance - floor, live)
capped at the plan's max micros. Evaluation: EOD-trailing max loss that locks at the start balance, real-time breach
(open loss counts), optional daily loss limit (stops the day, does not fail), 55% consistency (target rises to
best day / 0.55), 2 minimum trading days, 250-session horizon. Funded (Standard XFA): same max loss locking at start,
payout after 5 winning days >= $150, 50% of balance up to the cap, 90% split, the max loss floor moves to the start
balance after the first payout; policy: withdraw only what keeps `cushion` above that floor."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

FIRM = Path(__file__).resolve().parents[1] / 'core' / 'config' / 'firms' / 'topstep.json'
PLANS = {'50K': 'combine_50k', '100K': 'combine_100k', '150K': 'combine_150k'}
SURV = (30, 60, 90, 120, 180)


def plan(size: str) -> dict:
    p = json.loads(FIRM.read_text())['plans'][PLANS[size]]
    return p


@njit(cache=True)
def _size(mode, x, risk, allowance, cap):
    if mode == 0:
        n = int(x)
    elif mode == 1:
        n = int(math.floor(x / risk)) if risk > 0 else 0
    else:
        n = int(math.floor(x * allowance / risk)) if risk > 0 and allowance > 0 else 0
    return min(n, cap)


@njit(cache=True)
def _eval(day0, nd, tday, pnl, risk, mae, tstart, mode, x, cap, target, mdd, dll, cons, min_days, hz):
    """Returns (status 1 pass / 0 fail / 2 open, sessions used, trading days)."""
    b = 0.0; pk = 0.0; best = 0.0; traded = 0
    j = tstart
    while j < len(tday) and tday[j] < day0:
        j += 1
    for d in range(day0, min(nd, day0 + hz)):
        floor = min(pk - mdd, 0.0)
        cum = 0.0; any_t = False; stopped = False
        while j < len(tday) and tday[j] == d:
            if not stopped:
                n = _size(mode, x, risk[j], b + cum - floor, cap)
                if n > 0:
                    any_t = True
                    if b + cum + n * mae[j] <= floor:
                        return 0, d - day0 + 1, traded + 1
                    cum += n * pnl[j]
                    if dll > 0 and cum <= -dll:
                        stopped = True
            j += 1
        b += cum
        if any_t:
            traded += 1
            if cum > best:
                best = cum
        if b <= floor:
            return 0, d - day0 + 1, traded
        pk = max(pk, b)
        need = target
        if cons > 0 and best / cons > need:
            need = best / cons
        if b >= need and traded >= min_days:
            return 1, d - day0 + 1, traded
    return 2, min(nd, day0 + hz) - day0, traded


@njit(cache=True)
def _funded(day0, nd, tday, pnl, risk, mae, mode, x, cap, mdd, dll, win_days, win_usd, pct, pay_cap, min_pay, split,
            cushion, hz):
    """Returns (fail_day or -1, sessions observed, total paid to trader, payouts, first payout day or -1)."""
    b = 0.0; pk = 0.0; wins = 0; paid = 0.0; npay = 0; first = -1; after_pay = False
    j = 0
    while j < len(tday) and tday[j] < day0:
        j += 1
    end = min(nd, day0 + hz)
    for d in range(day0, end):
        floor = 0.0 if after_pay else min(pk - mdd, 0.0)
        cum = 0.0; stopped = False
        while j < len(tday) and tday[j] == d:
            if not stopped:
                n = _size(mode, x, risk[j], b + cum - floor, cap)
                if n > 0:
                    if b + cum + n * mae[j] <= floor:
                        return d - day0 + 1, d - day0 + 1, paid, npay, first
                    cum += n * pnl[j]
                    if dll > 0 and cum <= -dll:
                        stopped = True
            j += 1
        b += cum
        if b <= floor:
            return d - day0 + 1, d - day0 + 1, paid, npay, first
        pk = max(pk, b)
        if cum >= win_usd:
            wins += 1
        if wins >= win_days:
            amt = min(pct * b, pay_cap, b - cushion)
            if amt >= min_pay:
                b -= amt; paid += amt * split; npay += 1; wins = 0; after_pay = True
                if first < 0:
                    first = d - day0 + 1
                pk = b
    return -1, end - day0, paid, npay, first


def prepare(T: pd.DataFrame, days, pnl='usd_now', risk='risk_usd_now', mae='mae_usd_now'):
    di = {pd.Timestamp(d): i for i, d in enumerate(pd.to_datetime(pd.Series(days)))}
    T = T.sort_values(['date', 'eb'] if 'eb' in T else ['date'])
    tday = np.array([di[pd.Timestamp(d)] for d in T['date']], np.int64)
    return dict(tday=tday, pnl=T[pnl].to_numpy(float), risk=T[risk].to_numpy(float),
                mae=np.minimum(T[mae].to_numpy(float), np.minimum(T[pnl].to_numpy(float), 0)), nd=len(days),
                dates=pd.to_datetime(pd.Series(days)).values)


def simulate(A: dict, size: str, sizing=('fixed', 1), start_from='2017-01-01', step=1, dll=None, cushion=None,
             fund_hz=250, start_to=None, return_rows=False, fund_sizing=None):
    p = plan(size); e, f = p['eval'], p['funded']
    mode = {'fixed': 0, 'usd': 1, 'mll': 2}[sizing[0]]; x = float(sizing[1])
    fs = fund_sizing or sizing
    fmode = {'fixed': 0, 'usd': 1, 'mll': 2}[fs[0]]; fx = float(fs[1])
    cap = int(e['max_micros'])
    fcap = int(f['scaling'][0][1]) if f.get('scaling') else cap
    cushion = float(f['mdd']) if cushion is None else float(cushion)
    s0 = int(np.searchsorted(A['dates'], np.datetime64(start_from)))
    hz = int(p['eval'].get('horizon_days') or 250)
    s1 = A['nd'] if start_to is None else int(np.searchsorted(A['dates'], np.datetime64(start_to)))
    rows = []
    for s in range(s0, s1, step):
        st, used, traded = _eval(s, A['nd'], A['tday'], A['pnl'], A['risk'], A['mae'], 0, mode, x, cap,
                                 float(e['target']), float(e['mdd']), float(dll or 0.0), float(e['consistency'] or 0),
                                 int(e['min_days']), hz)
        if st == 2 and s + used >= A['nd']:
            continue                                             # censored by the end of the data
        r = dict(start=A['dates'][s], status=int(st), days=int(used))
        live = used
        if st == 1:
            fd, obs, paid, npay, first = _funded(s + used, A['nd'], A['tday'], A['pnl'], A['risk'], A['mae'], fmode, fx,
                                                 fcap, float(f['mdd']), float(dll or 0.0), int(f['win_days']),
                                                 float(f['win_usd']), float(f['pct']), float(f['caps'][0]),
                                                 float(f['min_payout']), float(f['split']), cushion, fund_hz)
            r.update(fail_day=int(fd), observed=int(obs), paid=float(paid), payouts=int(npay), first_payout=int(first))
            live += (fd if fd > 0 else obs)
        months = lambda d: math.ceil(max(int(d), 1) / 21)
        r['fees'] = float(p.get('monthly_usd') or 0) * months(used) + (float(p.get('activation_usd') or 0) if st == 1 else 0.0) \
            + float(p.get('platform_monthly_usd') or 0) * months(live)
        rows.append(r)
    if return_rows:
        return pd.DataFrame(rows)
    return summarise(pd.DataFrame(rows), p, size, sizing, cushion)


def summarise(R: pd.DataFrame, p, size, sizing, cushion) -> dict:
    n = len(R)
    if n == 0:
        return dict(size=size, sizing=list(sizing), starts=0)
    ps = R['status'] == 1
    F = R[ps]
    pr = float(ps.mean())
    out = dict(size=size, sizing=list(sizing), starts=n, pass_rate=round(pr, 4), fail_rate=round(float((R['status'] == 0).mean()), 4),
               timeout_rate=round(float((R['status'] == 2).mean()), 4),
               mean_days_to_pass=round(float(F['days'].mean()), 1) if len(F) else None,
               median_days_to_pass=float(F['days'].median()) if len(F) else None,
               attempts_per_pass=round(1 / pr, 2) if pr > 0 else None,
               fees_per_attempt=round(float(R['fees'].mean()), 0),
               eval_cost_per_pass=round(float(R['fees'].mean()) / pr, 0) if pr > 0 else None)
    for k in SURV:
        ok = F[(F['fail_day'] > 0) | (F['observed'] >= k)] if len(F) else F
        out[f'funded_survival_{k}d'] = round(float(((ok['fail_day'] < 0) | (ok['fail_day'] > k)).mean()), 4) if len(ok) else None
    if len(F):
        out['p_first_payout_given_funded'] = round(float((F['payouts'] >= 1).mean()), 4)
        out['p_2plus_payouts_given_funded'] = round(float((F['payouts'] >= 2).mean()), 4)
        out['p_first_payout_per_attempt'] = round(pr * float((F['payouts'] >= 1).mean()), 4)
        out['mean_paid_per_funded'] = round(float(F['paid'].mean()), 0)
        out['median_days_to_first_payout'] = float(F.loc[F['first_payout'] > 0, 'first_payout'].median()) if (F['first_payout'] > 0).any() else None
    else:
        out.update(p_first_payout_given_funded=0.0, p_2plus_payouts_given_funded=0.0, p_first_payout_per_attempt=0.0,
                   mean_paid_per_funded=0.0, median_days_to_first_payout=None)
    paid = R['paid'].fillna(0.0) if 'paid' in R else pd.Series(0.0, index=R.index)
    out['ev_per_attempt'] = round(float((paid - R['fees']).mean()), 0)
    out['ev_ci90_starts'] = [round(float(np.quantile(paid - R['fees'], q)), 0) for q in (0.05, 0.95)]
    out['p_net_positive_attempt'] = round(float(((paid - R['fees']) > 0).mean()), 4)
    out['pass_rate_by_year'] = {int(k): round(float(v), 3) for k, v in R.assign(y=pd.to_datetime(R['start']).dt.year).groupby('y')['status'].apply(lambda s: (s == 1).mean()).items()}
    return out


def flip(T: pd.DataFrame, rng, comm: float = 1.22) -> pd.DataFrame:
    """Random-direction benchmark: same trades and times, coin-flip side, same costs (MFE becomes the flipped MAE)."""
    T = T.copy()
    fl = rng.random(len(T)) < 0.5
    g = T['usd_now'] + comm
    mae_g, mfe_g = T['mae_usd_now'] + comm, T['mfe_usd_now'] + comm
    T.loc[fl, 'usd_now'] = -g[fl] - comm
    T.loc[fl, 'mae_usd_now'] = -mfe_g[fl].clip(lower=0) - comm
    T.loc[fl, 'mfe_usd_now'] = -mae_g[fl].clip(upper=0) - comm
    return T


def block_boot(T: pd.DataFrame, days, rng, block=20) -> pd.DataFrame:
    """Rebuilds a history of the same length from 20-session blocks of real sessions (trades move with their day)."""
    days = pd.to_datetime(pd.Series(days)).values
    n = len(days)
    idx = []
    while len(idx) < n:
        s = int(rng.integers(0, n - block)); idx.extend(range(s, s + block))
    idx = idx[:n]
    g = {d: x for d, x in T.groupby('date')}
    parts = []
    for new_i, old_i in enumerate(idx):
        x = g.get(pd.Timestamp(days[old_i]))
        if x is not None:
            parts.append(x.assign(date=days[new_i]))
    return pd.concat(parts) if parts else T.iloc[:0]

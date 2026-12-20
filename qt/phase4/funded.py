"""Phase 4 sections 7-8 and 11: Combine vs Express Funded (XFA) separately, and a five-account model.

python -m qt.phase4.funded   -> data/phase4/funded.json

All accounts take the SAME Noise trades (copy trading), so they are not independent. Rules from topstep_rules.json:
XFA 50K starts at $0, MLL $2,000 trailing the highest end-of-day balance and locked at $0, MLL = $0 after the first
payout, DLL $1,000 (Kelvin bought a DLL Combine), standard payout = 5 winning days of >= $150 since the last payout,
up to 50% of the balance, minimum $125, 90% to the trader, per-request cap scenario $2,000 / $4,000 / $5,000 (pages
conflict). Consistency payout path shown as an alternative (3 days, best day <= 40% of the profit since last payout,
cap $3,000 / $6,000). Costs on Kelvin's path: Combine $85/month + reset $95, API $14.50/month for the whole time.
Live Funded call-up ends the bot (no API on Live): reported as a scenario only, since its timing is Topstep's choice."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from qt.complement import prop as P
from qt.dual import sim as S
from qt.complement import phase3 as P3

OUT = Path('data/phase4')
MONTH, RESET, API = 85.0, 95.0, 14.50
DLL = 1000.0


def day_result(H, s, n, bal, floor_):
    """One account, one session: returns (day P&L, breached). floor_ = balance level that ends the account."""
    ptr, pnl, mae = H['ptr'], H['pnl'], H['mae']
    day = 0.0
    for j in range(ptr[s], ptr[s + 1]):
        room = bal + day - floor_
        if -n * mae[j] >= room and room <= DLL + day:
            return day - room, True
        if -n * mae[j] >= DLL + day:
            return -DLL - n, False
        day += n * pnl[j]
    return day, (bal + day <= floor_)


class XFA:
    def __init__(self, cap, path='standard', n=1, keep=0.0):
        self.bal = 0.0; self.peak = 0.0; self.paid = 0.0; self.npay = 0; self.wins = 0; self.alive = True
        self.cap, self.path, self.n, self.keep = cap, path, n, keep
        self.since = 0.0; self.best = 0.0; self.days = 0; self.first_paid = False

    def floor(self):
        return 0.0 if self.first_paid else min(self.peak - 2000.0, 0.0)

    def step(self, H, s):
        d, broke = day_result(H, s, self.n, self.bal, self.floor())
        traded = H['ptr'][s + 1] > H['ptr'][s]
        self.bal += d
        if broke or self.bal <= self.floor():
            self.alive = False
            return 0.0, True
        self.peak = max(self.peak, self.bal)
        if traded:
            self.days += 1; self.since += d; self.best = max(self.best, d)
            if d >= 150:
                self.wins += 1
        ok = False
        if self.path == 'standard':
            ok = self.wins >= 5 and (self.npay == 0 or self.since > 0)
        else:
            ok = self.days >= 3 and self.since > 0 and self.best <= 0.4 * self.since
        if ok and self.bal >= self.keep:
            amt = min(0.5 * self.bal, self.cap)
            if amt >= 125:
                self.bal -= amt; self.paid += 0.9 * amt; self.npay += 1; self.first_paid = True
                self.wins = 0; self.since = 0.0; self.best = 0.0; self.days = 0
                return 0.9 * amt, False
        return 0.0, False


def xfa_stats(H, starts, horizon, **kw):
    alive120, alive250, paid, npay, ploss, first_pay = [], [], [], [], [], []
    for s0 in starts:
        a = XFA(**kw); tot = 0.0; fp = None
        for k in range(horizon):
            got, dead = a.step(H, s0 + k)
            tot += got
            if got > 0 and fp is None:
                fp = k + 1
            if k == 119:
                alive120.append(a.alive)
            if dead:
                break
        if len(alive120) < len(paid) + 1:
            alive120.append(False)
        alive250.append(a.alive); paid.append(tot); npay.append(a.npay)
        cost = API * horizon / 21.0
        ploss.append(tot - cost < 0); first_pay.append(fp if fp else np.nan)
    paid = np.array(paid)
    return dict(alive_120=float(np.mean(alive120)), alive_250=float(np.mean(alive250)),
                p_any_payout=float(np.mean(np.array(npay) > 0)), payouts_mean=float(np.mean(npay)),
                net_paid_mean=float(paid.mean()), net_paid_p10=float(np.percentile(paid, 10)),
                net_paid_p50=float(np.percentile(paid, 50)), net_paid_p90=float(np.percentile(paid, 90)),
                p_loss_after_api=float(np.mean(ploss)), median_days_to_first_payout=float(np.nanmedian(first_pay)))


def combine_attempt(H, s0, n=1, horizon=250):
    """Fresh Combine from session s0: returns (outcome 1 pass / 0 fail / 2 stall, sessions used)."""
    from qt.phase4.timetopass import run_one
    r = run_one(H, s0, dict(n=n), 0.0, 0.0, 0, 0.0)
    return int(r[0]), int(r[1])


def five_accounts(H, starts, horizon=504, cap=2000.0, mode='parallel', target=5, keep=2500.0):
    """mode 'parallel': keep (5 - XFAs) Combines running at once, all copying the same trades.
    mode 'serial': one Combine at a time until 5 XFAs."""
    res = []
    for s0 in starts:
        xfas = []; combines = []          # combine = [start session]
        cost = 0.0; paid = 0.0; t5 = None; month_pay = np.zeros(horizon // 21 + 1)
        multi_fail_days = 0; ever = 0
        for k in range(horizon):
            s = s0 + k
            want = target - len([x for x in xfas if x.alive]) - len(combines)
            if mode == 'serial':
                want = min(want, 1 - len(combines))
            for _ in range(max(want, 0)):
                combines.append(dict(bal=0.0, peak=0.0, days=0, best=0.0, start=k, target=3000.0))
                cost += MONTH
            fails_today = 0
            for c in list(combines):
                mll = min(c['peak'] - 2000.0, 0.0)
                d, broke = day_result(H, s, 1, c['bal'], mll)
                c['bal'] += d
                if H['ptr'][s + 1] > H['ptr'][s]:
                    c['days'] += 1
                if d > c['best']:
                    c['best'] = d; c['target'] = max(3000.0, d / 0.55)
                c['peak'] = max(c['peak'], c['bal'])
                if (k - c['start']) % 21 == 20:
                    cost += MONTH
                if broke or c['bal'] <= mll:
                    combines.remove(c); cost += RESET - MONTH; fails_today += 1   # reset replaces the new month fee
                elif c['bal'] >= c['target'] and c['days'] >= 2:
                    combines.remove(c); xfas.append(XFA(cap, keep=keep)); ever += 1
            for x in xfas:
                if x.alive:
                    got, dead = x.step(H, s)
                    paid += got; month_pay[k // 21] += got
                    fails_today += int(dead)
            multi_fail_days += int(fails_today >= 2)
            if t5 is None and len([x for x in xfas if x.alive]) >= target:
                t5 = k + 1
        cost += API * horizon / 21.0
        res.append(dict(t5=t5, cost=cost, paid=paid, net=paid - cost, xfas_ever=ever,
                        multi_fail_days=multi_fail_days, month_mean=float(month_pay[:-1].mean())))
    R = pd.DataFrame(res)
    q = lambda c, p: float(np.percentile(R[c], p))
    R['net_month'] = R['net'] / (horizon / 21.0)
    return dict(starts=len(R), p_reach_target=float(R['t5'].notna().mean()),
                median_sessions_to_target=float(R['t5'].median()) if R['t5'].notna().any() else None,
                cost_mean=float(R['cost'].mean()), paid_p5=q('paid', 5), paid_p50=q('paid', 50), paid_p95=q('paid', 95),
                net_p5=q('net', 5), net_p50=q('net', 50), net_p95=q('net', 95), p_net_loss=float((R['net'] < 0).mean()),
                net_per_month_p50=float(np.percentile(R['net'], 50) / (horizon / 21.0)),
                p_net_month_ge_1000=float((R['net_month'] >= 1000).mean()),
                p_net_month_ge_2500=float((R['net_month'] >= 2500).mean()),
                p_net_month_ge_5000=float((R['net_month'] >= 5000).mean()),
                xfas_ever_mean=float(R['xfas_ever'].mean()), multi_fail_days_mean=float(R['multi_fail_days'].mean()))


def main(haircut=0.0):
    X = P.load_trades('MNQ', 'N', 'noise')
    H = S.prepare(P.to_stream(X, 1.0, 'noise'), P.sessions_all())
    H['pnl'] = H['pnl'] - haircut
    D = pd.to_datetime(pd.Series(H['dates']))
    res = dict(haircut=haircut)
    nS = len(D)
    # XFA alone (per-account funded objective), starts every 3 sessions with a full 250-session horizon
    periods = dict(dev=('2016-03-01', '2021-12-31'), val=('2022-01-01', '2023-12-31'), test=('2024-01-01', '2026-12-18'))
    res['xfa'] = {}
    for lab, (a, b) in periods.items():
        idx = np.flatnonzero(((D >= a) & (D <= b)).to_numpy())
        st = [i for i in idx[::3] if i + 250 < nS]
        if not st:
            continue
        rows = {}
        for name, kw in {'1 MNQ standard cap $2,000': dict(cap=2000.0),
                         '1 MNQ standard cap $4,000': dict(cap=4000.0),
                         '1 MNQ standard cap $5,000': dict(cap=5000.0),
                         '1 MNQ standard cap $2,000, keep $2,500': dict(cap=2000.0, keep=2500.0),
                         '1 MNQ consistency cap $3,000': dict(cap=3000.0, path='consistency'),
                         '2 MNQ standard cap $2,000': dict(cap=2000.0, n=2)}.items():
            rows[name] = xfa_stats(H, st, 250, **kw)
        res['xfa'][lab] = rows
        print(lab, pd.DataFrame(rows).T[['alive_120', 'alive_250', 'p_any_payout', 'net_paid_p50', 'p_loss_after_api']].round(3).to_string(), flush=True)
    # five accounts: 2-year horizon, starts every 5 sessions 2016-03.. (needs 504 sessions after)
    idx = np.flatnonzero((D >= '2016-03-01').to_numpy())
    st = [i for i in idx[::5] if i + 504 < nS]
    res['five'] = {}
    for name, kw in {'5 parallel, keep $2,500, cap $2,000': dict(cap=2000.0),
                     '5 parallel, keep $2,500, cap $4,000': dict(cap=4000.0),
                     '5 parallel, pay ASAP, cap $2,000': dict(cap=2000.0, keep=0.0),
                     '5 serial (one Combine at a time)': dict(cap=2000.0, mode='serial'),
                     '1 account only': dict(cap=2000.0, mode='serial', target=1)}.items():
        res['five'][name] = five_accounts(H, st, **kw)
        res['five'][name]['since_2022'] = five_accounts(
            H, [i for i in np.flatnonzero((D >= '2022-01-01').to_numpy())[::5] if i + 504 < nS], **kw)
        print(name, {k: round(v, 3) if isinstance(v, float) else v for k, v in res['five'][name].items()
                     if k != 'since_2022'}, flush=True)
        print('   since 2022:', {k: round(v, 3) if isinstance(v, float) else v
                                 for k, v in res['five'][name]['since_2022'].items()}, flush=True)
    name = 'funded.json' if haircut == 0 else f'funded_h{int(haircut)}.json'
    (OUT / name).write_text(json.dumps(res, indent=1, default=float))
    return res


if __name__ == '__main__':
    import sys
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 0.0)

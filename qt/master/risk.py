"""Risk / account layer for the master run (PROTOCOL.md section C). Topstep rules from the official help center."""
from __future__ import annotations
import itertools, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.prop import challenge as ch_nb

TOPSTEP = {  # official help-center figures read 2026-12-02
    50: dict(target=3000, mdd=2000, dll=1000, cons=0.55, min_days=2, maxc=50, fee=49, act=149, cap=2000),
    100: dict(target=6000, mdd=3000, dll=2000, cons=0.55, min_days=2, maxc=100, fee=99, act=149, cap=3000),
    150: dict(target=9000, mdd=4500, dll=3000, cons=0.55, min_days=2, maxc=150, fee=199, act=149, cap=5000),
}
HZ = 250


def arrays(S):
    P = S['usd'].to_numpy(float); W = S['usd_worst'].to_numpy(float); B = S['usd_best'].to_numpy(float)
    tr = pd.Series(P)[S['legs'].to_numpy() > 0]
    U = tr.rolling(20, min_periods=10).std().shift(1).reindex(range(len(P))).ffill().to_numpy()
    return P, W, B, U


def ncon(f, mdd, u, maxc):
    if not (u > 0) or not np.isfinite(u):
        return 1
    return int(max(1, min(int(np.floor(f * mdd / u + 0.5)), maxc)))


def funded(P, W, U, s, end, R, f, cushion, use_dll, days=180):
    """Topstep XFA: MLL trails EOD from -mdd until it reaches 0; after any payout the floor is 0 for good.
    Payout when >= 5 days of >= $150 since the last payout: min(50% of balance, cap, balance - cushion), >= $125."""
    bal = peak = 0.0; floor = -R['mdd']; locked = False; wins = 0; paid = 0.0; alive = {}
    for k in range(days):
        i = s + k
        if i >= end:
            return 'cut', paid, alive
        p, w = P[i], W[i]
        if p or w:
            n = ncon(f, R['mdd'], U[i], R['maxc'])
            dp, dw = n * p, n * w
            if use_dll and dw <= -R['dll']:
                dp = dw = -R['dll']
            if bal + min(dp, dw) <= floor:
                return 'fail', paid, alive
            bal += dp; wins += dp >= 150; peak = max(peak, bal)
            if not locked:
                floor = min(max(floor, peak - R['mdd']), 0.0)
            if wins >= 5:
                amt = min(0.5 * bal, R['cap'], bal - cushion)
                if amt >= 125:
                    bal -= amt; paid += 0.9 * amt; wins = 0; floor = 0.0; locked = True
        for m in (30, 60, 90, 120, 180):
            if k + 1 == m:
                alive[m] = True
    return 'alive', paid, alive


def evaluate(S, size, f, use_dll=False, f_fund=None, cushion=0.0, window=None, coin=False, seed=1, funded_on=True):
    R = TOPSTEP[size]
    P, W, B, U = arrays(S)
    d = S['date'].dt.date.to_numpy()
    idx = np.arange(len(P)) if window is None else np.where((d >= window[0]) & (d <= window[1]))[0]
    end = len(P)                                  # challenges may run past the window end (real later days)
    rng = np.random.default_rng(seed)
    starts = idx[: max(1, len(idx) - 20)]
    st_l, days_l, fees_l, pay_l, alive_l = [], [], [], [], []
    for s in starts:
        flip = rng.random(HZ) < 0.5 if coin else np.zeros(HZ, bool)
        st, nd, _ = ch_nb(P, W, B, U, s, end, flip, HZ, R['target'], R['mdd'], R['dll'] if use_dll else 0.0,
                          R['cons'], R['min_days'], R['maxc'], True, False, f)
        if st == 2 and s + nd >= end and nd < HZ:
            continue                               # ran out of data: unknown outcome, excluded
        fees = R['fee'] * np.ceil(max(nd, 1) / 21) + (R['act'] if st == 1 else 0)
        paid, alive = 0.0, {}
        if st == 1 and funded_on:
            fs = s + nd
            res, paid, alive = funded(P, W, U, fs, end, R, f_fund or f, cushion, use_dll)
            if res == 'cut':
                alive = None
        st_l.append(st); days_l.append(nd); fees_l.append(fees); pay_l.append(paid); alive_l.append(alive)
    st = np.array(st_l); n = len(st)
    out = dict(size=size, f=f, dll=use_dll, f_fund=f_fund or f, cushion=cushion, starts=n,
               pass_rate=float((st == 1).mean()), fail_rate=float((st == 0).mean()), timeout_rate=float((st == 2).mean()),
               med_days_pass=float(np.median(np.array(days_l)[st == 1])) if (st == 1).any() else None,
               mean_days=float(np.mean(days_l)), fees=float(np.mean(fees_l)))
    if funded_on and (st == 1).any():
        al = [a for a, s_ in zip(alive_l, st) if s_ == 1 and a is not None]
        for m in (30, 60, 90, 120, 180):
            out[f'surv{m}'] = float(np.mean([a.get(m, False) for a in al])) if al else None
        pp = np.array(pay_l)[st == 1]
        out['payout_per_pass'] = float(pp.mean())
        out['ev_per_attempt'] = float((np.array(pay_l) - np.array(fees_l)).mean())
        out['eff_n'] = round(len(np.unique(np.array(S['date'].dt.date.to_numpy())[starts])) / max(np.mean(days_l), 1), 1)
    return out


if __name__ == '__main__':
    from qt.master.engine import run
    S = run('QQQ')
    DEV = (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2022-12-31').date())
    rows = []
    for size, f, dll in itertools.product((50, 100, 150), (0.05, 0.075, 0.10, 0.15, 0.20, 0.30), (False, True)):
        r = evaluate(S, size, f, dll, window=DEV); rows.append(r)
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}, flush=True)
    pd.DataFrame(rows).to_csv('data/fl/risk_dev_grid.csv', index=False)

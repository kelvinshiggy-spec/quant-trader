"""Prop-firm challenge simulation for the two strategies (CRT+FVG, ORB+retest) on index/gold micro futures.

ETF 1-minute signals are used as proxies for the futures (SPY->MES, QQQ->MNQ, IWM->M2K, DIA->MYM, GLD->MGC);
intraday the futures track the ETFs closely. Each trade is sized in whole micro contracts so that the stop
risks at most `risk$`; trades that cannot be sized with >= 1 micro are skipped. Costs per micro round turn:
commission + 1 tick slippage per side.

Variants used: the best DEV variant of each strategy (chosen on 2024-2025 only):
  ORB  = orb_retest|or=15m|stop=mid|tgt=2R      CRT = crt_fvg|60m/5m|tgt=2R

Two test modes
  oos  : every challenge starts on a real 2026 trading day and replays the real 2026 sequence (out-of-sample).
  boot : 3000 challenges built by resampling whole trading days (with their real trades) from 2024-2026.
Baseline 'coin': same trades with randomly flipped direction (zero-edge reference).

Rule sets (see RULES; sources in the report). Simplifications: drawdown trails on end-of-day balance (the EOD
account type), intraday unrealized swings are not modelled beyond each trade's stop, concurrent-position contract
caps are applied per trade.
"""
from __future__ import annotations
import json
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.crt_orb import ROOT

MICRO = {'SPY': (50, 1.25), 'QQQ': (82, 0.50), 'IWM': (50, 0.50), 'DIA': (50, 0.50), 'GLD': (109, 1.00)}
COMM = 1.50
VARIANTS = {'ORB+retest': 'orb_retest|or=15m|stop=mid|tgt=2R', 'CRT+FVG': 'crt_fvg|60m/5m|tgt=2R'}

# size: (target, max_dd, daily_loss or None, consistency best-day share or None, max micros)
RULES = {   # secondary sources read 2026-12-01 (firm help centers not fetched; verify on the firm's site)
    'Topstep': {50: (3000, 2000, 1000, 0.55, 50), 100: (6000, 3000, 2000, 0.55, 100), 150: (9000, 4500, 3000, 0.55, 150)},
    'Lucid Pro': {50: (3000, 2000, None, None, 40), 100: (6000, 3000, None, None, 60), 150: (9000, 4500, None, None, 100)},
}
FUNDED_DAYS = 60       # how long we follow a funded account
CHALLENGE_DAYS = 60    # give up (fees keep running) after this many trading days
MIN_DAYS = 2


def load(variant, syms=tuple(MICRO)):
    T = pd.read_parquet(ROOT / 'trades.parquet')
    T = T[(T['variant'] == variant) & T['symbol'].isin(syms)].copy()
    T['date'] = pd.to_datetime(T['date'])
    k = T['symbol'].map(lambda s: MICRO[s][0]); tick = T['symbol'].map(lambda s: MICRO[s][1])
    T['notional'] = T['price'] * k
    T['risk_micro'] = T['risk'] * T['notional']          # $ at risk per micro
    T['pnl_micro'] = T['gross'] * T['notional'] - (COMM + 2 * tick)
    return T.sort_values(['date', 'entry_m'])


def day_lists(T, all_days):
    g = {d: (x['risk_micro'].to_numpy(), x['pnl_micro'].to_numpy()) for d, x in T.groupby('date')}
    e = (np.zeros(0), np.zeros(0))
    return [g.get(d, e) for d in all_days]


def run_account(days, risk_usd, rule, funded=False, flip=None):
    """Returns (status, n_days, max_dd_usd). status: 'pass', 'fail', 'timeout' (challenge) or 'alive'/'fail' (funded)."""
    target, mdd, dll, cons, maxc = rule
    bal, peak, floor = 0.0, 0.0, -mdd
    best, ndays, worst_dd = 0.0, 0, 0.0
    horizon = FUNDED_DAYS if funded else CHALLENGE_DAYS
    for i, (rk, pn) in enumerate(days[:horizon]):
        dp = 0.0
        for j in range(len(rk)):
            n = min(int(risk_usd // rk[j]), maxc) if rk[j] > 0 else 0
            if n <= 0:
                continue
            p = n * pn[j] * (flip[i][j] if flip is not None else 1)
            if dll is not None and dp + p <= -dll:
                dp = -dll                       # trading stopped for the day at the daily limit
                break
            dp += p
            if bal + dp <= floor:               # intraday breach of the max loss level
                return 'fail', i + 1, -(peak - (bal + dp))
        bal += dp
        ndays += 1 if len(rk) else 0
        best = max(best, dp)
        peak = max(peak, bal)
        floor = min(max(floor, peak - mdd), 0.0)   # EOD trailing, locks at the starting balance
        worst_dd = min(worst_dd, bal - peak)
        if not funded and bal >= target and ndays >= MIN_DAYS and (cons is None or best <= cons * bal):
            return 'pass', i + 1, worst_dd
    return ('alive' if funded else 'timeout'), min(len(days), horizon), worst_dd


def simulate(name, size, firm, risk_usd, mode, n_boot=3000, coin=False, seed=11):
    T = load(VARIANTS[name])
    all_days = sorted(pd.to_datetime(pd.read_parquet(ROOT / 'trades.parquet', columns=['date'])['date'].unique()))
    rule = RULES[firm][size]
    L = day_lists(T, all_days)
    rng = np.random.default_rng(seed)
    out = []
    if mode == 'oos':
        idx = [i for i, d in enumerate(all_days) if d >= pd.Timestamp('2026-01-01')]
        starts = idx[:-(CHALLENGE_DAYS // 2)]
        seqs = [L[s:] for s in starts]
    else:
        seqs = [[L[k] for k in rng.integers(0, len(L), CHALLENGE_DAYS + FUNDED_DAYS)] for _ in range(n_boot)]
    for seq in seqs:
        flip = [rng.choice([-1, 1], len(r)) for r, _ in seq] if coin else None
        st, nd, dd = run_account(seq, risk_usd, rule, flip=flip)
        f = None
        if st == 'pass':
            rest = seq[nd:]
            ff = flip[nd:] if flip is not None else None
            if len(rest) >= 20:
                f = run_account(rest, risk_usd, rule, funded=True, flip=ff)[0]
        out.append((st, nd, dd, f))
    R = pd.DataFrame(out, columns=['status', 'days', 'dd', 'funded'])
    p = R[R['status'] == 'pass']
    fr = R['funded'].dropna()
    return dict(strategy=name, size=size, firm=firm, risk=risk_usd, mode=mode + ('-coin' if coin else ''), n=len(R),
                pass_rate=round(float((R['status'] == 'pass').mean()), 3),
                fail_rate=round(float((R['status'] == 'fail').mean()), 3),
                timeout=round(float((R['status'] == 'timeout').mean()), 3),
                avg_days_to_pass=round(float(p['days'].mean()), 1) if len(p) else None,
                worst_dd=round(float(R['dd'].min()), 0),
                funded_survive_60d=round(float((fr == 'alive').mean()), 3) if len(fr) else None)


if __name__ == '__main__':
    rows = []
    for name in VARIANTS:
        for firm in RULES:
            for size in (50, 100, 150):
                mdd = RULES[firm][size][1]
                for frac in (0.05, 0.10, 0.15, 0.25):
                    r = round(mdd * frac)
                    for mode in ('oos', 'boot'):
                        rows.append(simulate(name, size, firm, r, mode))
                    rows.append(simulate(name, size, firm, r, 'boot', coin=True))
                print(name, firm, size, flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(ROOT / 'prop_sim.csv', index=False)
    pd.set_option('display.width', 250)
    print(R.to_string(index=False))

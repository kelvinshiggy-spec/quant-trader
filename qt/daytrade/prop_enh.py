"""Prop-challenge re-run for original vs enhanced (setup-score) versions, with and without drawdown protection.
Enhanced = logistic setup score fit on 2024 futures-proxy trades, top fraction chosen on 2025 (enh_score.py fut);
judged here on 2026 replays (oos) and on day-bootstrap across 2024-2026 (boot).
Drawdown protection ('guard'): stop for the day after 2 losing trades or after losing 40% of the daily limit /
25% of the max drawdown; halve risk while the cushion above the drawdown floor is below 50% of the max drawdown;
stop trading for the rest of the challenge day once the day's profit reaches 50% of... (none: no profit cap,
because Topstep's consistency rule is handled by continuing to trade on later days)."""
from __future__ import annotations
import json
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.crt_orb import ROOT
from qt.daytrade.prop_sim import MICRO, COMM, RULES, CHALLENGE_DAYS, FUNDED_DAYS, MIN_DAYS
from qt.daytrade.enh_score import FEATS, logit_fit

PROXY = list(MICRO)


def trades(config, enhanced):
    T = pd.read_parquet(ROOT / 'enh_trades.parquet')
    T = T[(T['config'] == config) & (~T['missed']) & T['symbol'].isin(PROXY)].copy()
    T['date'] = pd.to_datetime(T['date'])
    T['cost_R'] = 1.4e-4 / T['risk']
    if enhanced:
        q = json.loads((ROOT / 'enh_scores_fut.json').read_text())[config]['score']['top_fraction']
        X = T[FEATS].astype(float)
        tr = (T['date'].dt.year == 2024).to_numpy()
        mu, sd = X[tr].mean(), X[tr].std().replace(0, 1)
        Z = ((X - mu) / sd).fillna(0).clip(-4, 4).to_numpy()
        w = logit_fit(Z[tr], ((T['gross'] - 1.4e-4).to_numpy()[tr] > 0).astype(float), l2=10.0)
        sc = np.c_[np.ones(len(Z)), Z] @ w
        T = T[sc >= np.quantile(sc[tr], 1 - q)]
    k = T['symbol'].map(lambda s: MICRO[s][0]); tick = T['symbol'].map(lambda s: MICRO[s][1])
    T['notional'] = T['price'] * k
    T['risk_micro'] = T['risk'] * T['notional']
    T['pnl_micro'] = T['gross'] * T['notional'] - (COMM + 2 * tick)
    return T.sort_values(['date', 'entry_m'])


def run(days, risk_usd, rule, funded=False, guard=False):
    target, mdd, dll, cons, maxc = rule
    bal, peak, floor, best, nd, worst = 0.0, 0.0, -mdd, 0.0, 0, 0.0
    for i, (rk, pn) in enumerate(days[:FUNDED_DAYS if funded else CHALLENGE_DAYS]):
        dp, losses = 0.0, 0
        r_usd = risk_usd * (0.5 if guard and (bal - floor) < 0.5 * mdd else 1.0)
        for j in range(len(rk)):
            if guard and (losses >= 2 or dp <= -min(0.4 * (dll or 1e9), 0.25 * mdd)):
                break
            n = min(int(r_usd // rk[j]), maxc) if rk[j] > 0 else 0
            if n <= 0:
                continue
            p = n * pn[j]
            if dll is not None and dp + p <= -dll:
                dp = -dll
                break
            dp += p
            losses += p < 0
            if bal + dp <= floor:
                return 'fail', i + 1, -(peak - (bal + dp))
        bal += dp
        nd += 1 if len(rk) else 0
        best = max(best, dp)
        peak = max(peak, bal)
        floor = min(max(floor, peak - mdd), 0.0)
        worst = min(worst, bal - peak)
        if not funded and bal >= target and nd >= MIN_DAYS and (cons is None or best <= cons * bal):
            return 'pass', i + 1, worst
    return ('alive' if funded else 'timeout'), i + 1, worst


def sim(T, all_days, size, risk, mode, guard, firm='Topstep', n_boot=3000, seed=5):
    rule = RULES[firm][size]
    g = {d: (x['risk_micro'].to_numpy(), x['pnl_micro'].to_numpy()) for d, x in T.groupby('date')}
    e = (np.zeros(0), np.zeros(0))
    L = [g.get(d, e) for d in all_days]
    rng = np.random.default_rng(seed)
    if mode == 'oos':
        idx = [i for i, d in enumerate(all_days) if d >= pd.Timestamp('2026-01-01')]
        seqs = [L[s:] for s in idx[:-(CHALLENGE_DAYS // 2)]]
    else:
        seqs = [[L[k] for k in rng.integers(0, len(L), CHALLENGE_DAYS + FUNDED_DAYS)] for _ in range(n_boot)]
    out = []
    for s in seqs:
        st, nd, dd = run(s, risk, rule, guard=guard)
        f = run(s[nd:], risk, rule, funded=True, guard=guard)[0] if st == 'pass' and len(s) - nd >= 20 else None
        out.append((st, nd, dd, f))
    R = pd.DataFrame(out, columns=['st', 'nd', 'dd', 'f'])
    fr = R['f'].dropna()
    return dict(pass_rate=round(float((R['st'] == 'pass').mean()), 3), fail=round(float((R['st'] == 'fail').mean()), 3),
                days=round(float(R.loc[R['st'] == 'pass', 'nd'].mean()), 1) if (R['st'] == 'pass').any() else None,
                funded_60d=round(float((fr == 'alive').mean()), 3) if len(fr) else None, worst_dd=float(R['dd'].min()))


if __name__ == '__main__':
    all_days = sorted(pd.to_datetime(pd.read_parquet(ROOT / 'enh_trades.parquet', columns=['date'])['date'].unique()))
    rows = []
    for cfg in ('ORB', 'CRT60'):
        for enh in (False, True):
            T = trades(cfg, enh)
            for size in (50, 100, 150):
                mdd = RULES['Topstep'][size][1]
                for frac in (0.05, 0.10, 0.15, 0.25):
                    for guard in (False, True):
                        for mode in ('boot', 'oos'):
                            rows.append(dict(strategy=cfg, version='enhanced' if enh else 'original', size=size,
                                             risk=round(mdd * frac), guard=guard, mode=mode, trades=len(T),
                                             **sim(T, all_days, size, round(mdd * frac), mode, guard)))
            print(cfg, enh, flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(ROOT / 'prop_enh.csv', index=False)
    pd.set_option('display.width', 250)
    print(R.to_string(index=False))

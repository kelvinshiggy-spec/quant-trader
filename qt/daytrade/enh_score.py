"""Evaluate the qualification engine (see enhance.py protocol). Writes data/crt/enh_scores.json."""
from __future__ import annotations
import json
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.crt_orb import ROOT

FILTERS = {
    'rvol>=1.5': lambda t: t['rvol'] >= 1.5,
    'mom15+': lambda t: t['mom15'] > 0, 'mom15-': lambda t: t['mom15'] < 0,
    'dayfollow+': lambda t: t['dayfollow'] > 0, 'dayfollow-': lambda t: t['dayfollow'] < 0,
    'vwap+': lambda t: t['vwap'] > 0, 'vwap-': lambda t: t['vwap'] < 0,
    'struct+': lambda t: t['struct'] > 0, 'struct-': lambda t: t['struct'] < 0,
    'sweep': lambda t: t['sweep'] == 1,
    'press+': lambda t: t['press'] > 0, 'press-': lambda t: t['press'] < 0,
    'spy_mom+': lambda t: t['spy_mom'] > 0, 'spy_mom-': lambda t: t['spy_mom'] < 0,
    'volreg_high': lambda t: t['volreg'] > 1, 'volreg_low': lambda t: t['volreg'] <= 1,
    'orexp_high': lambda t: t['orexp'] > 0.4, 'orexp_low': lambda t: t['orexp'] <= 0.4,
    'cost_R<=0.15': lambda t: t['cost_R'] <= 0.15,
}
FEATS = ['rvol', 'mom15', 'dayfollow', 'vwap', 'struct', 'sweep', 'press', 'spy_mom', 'volreg', 'orexp', 'cost_R', 'minute']
PERIODS = {'2024': ('2024-01-01', '2024-12-31'), '2025': ('2025-01-01', '2025-12-31'), '2026': ('2026-01-01', '2026-12-31')}
BASES = {'ORB': ['ORB|exit=floor', 'ORB|exit=vol', 'ORB|entry=limit'],
         'CRT60': ['CRT60|exit=floor', 'CRT60|exit=vol', 'CRT60|entry=ce'],
         'CRT15': ['CRT15|exit=floor', 'CRT15|exit=vol', 'CRT15|entry=ce']}


def st(g, col='net'):
    x = g[col]
    if len(x) == 0:
        return dict(n=0, mean_bps=np.nan, pf=np.nan, win=np.nan, R=np.nan)
    l = -x[x < 0].sum()
    return dict(n=int(len(x)), mean_bps=round(float(x.mean() * 1e4), 2), pf=round(float(x[x > 0].sum() / l), 3) if l > 0 else np.inf,
                win=round(float((x > 0).mean()), 3), R=round(float((x / g['risk']).mean()), 3))


def per(T, p):
    a, b = PERIODS[p]
    return T[(T['date'] >= pd.Timestamp(a)) & (T['date'] <= pd.Timestamp(b))]


def better(f, b):
    return f['n'] >= 0.25 * b['n'] and f['mean_bps'] > b['mean_bps'] and f['pf'] > b['pf']


def logit_fit(X, y, l2=1.0, it=300):
    """Plain-numpy L2 logistic regression (Newton)."""
    X = np.c_[np.ones(len(X)), X]
    w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (p - y) + l2 * np.r_[0, w[1:]]
        H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.diag(np.r_[0, np.ones(len(w) - 1)])
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def main():
    T = pd.read_parquet(ROOT / 'enh_trades.parquet')
    T['date'] = pd.to_datetime(T['date'])
    fut = len(sys.argv) > 1 and sys.argv[1] == 'fut'
    if fut:   # index/gold micro futures proxies, futures costs (~1.4 bps round trip)
        T = T[T['symbol'].isin(['SPY', 'QQQ', 'IWM', 'DIA', 'GLD'])].copy()
        T['net'] = T['gross'] - 1.4e-4
        T['cost_R'] = 1.4e-4 / T['risk']
    fills = T[~T['missed']].copy()
    out = {}
    for base, alts in BASES.items():
        B = fills[fills['config'] == base]
        res = {'base': {p: st(per(B, p)) for p in PERIODS}}
        # execution / exit alternatives
        res['alternatives'] = {}
        for a in alts:
            A_ = fills[fills['config'] == a]
            r = {p: st(per(A_, p)) for p in PERIODS}
            allr = T[T['config'] == a]
            r['missed_fill_rate'] = round(float(allr['missed'].mean()), 3)
            r['kept'] = all(better(r[p], res['base'][p]) or (r[p]['mean_bps'] > res['base'][p]['mean_bps'] and r[p]['pf'] > res['base'][p]['pf']) for p in ('2024', '2025'))
            res['alternatives'][a] = r
        # filters, one at a time
        res['filters'] = {}
        kept = []
        for name, fn in FILTERS.items():
            F = B[fn(B).fillna(False).astype(bool)]
            r = {p: st(per(F, p)) for p in PERIODS}
            r['kept'] = all(better(r[p], res['base'][p]) for p in ('2024', '2025'))
            res['filters'][name] = r
            if r['kept']:
                kept.append(name)
        res['kept_filters'] = kept
        # combined (AND) of kept filters
        if kept:
            m = np.ones(len(B), bool)
            for k in kept:
                m &= FILTERS[k](B).fillna(False).astype(bool).to_numpy()
            C = B[m]
            res['combined'] = {p: st(per(C, p)) for p in PERIODS}
        # setup score: logistic regression fit on 2024, threshold chosen on 2025, applied to 2026
        X = B[FEATS].astype(float)
        mu, sd = X[B['date'].dt.year == 2024].mean(), X[B['date'].dt.year == 2024].std().replace(0, 1)
        Z = ((X - mu) / sd).fillna(0).clip(-4, 4).to_numpy()
        tr = (B['date'].dt.year == 2024).to_numpy()
        w = logit_fit(Z[tr], (B['net'].to_numpy()[tr] > 0).astype(float), l2=10.0)
        sc = np.c_[np.ones(len(Z)), Z] @ w
        B2 = B.assign(score=sc)
        b25 = per(B2, '2025')
        best = None
        for q in (0.5, 0.3, 0.15):
            thr = float(np.quantile(B2[tr]['score'], 1 - q))
            s25 = st(b25[b25['score'] >= thr])
            if best is None or (s25['pf'] > best[2]['pf']):
                best = (q, thr, s25)
        q, thr, _ = best
        S = B2[B2['score'] >= thr]
        res['score'] = dict(weights=dict(zip(['const'] + FEATS, np.round(w, 3).tolist())), top_fraction=q,
                            **{p: st(per(S, p)) for p in PERIODS})
        out[base] = res
    (ROOT / ('enh_scores_fut.json' if fut else 'enh_scores.json')).write_text(json.dumps(out, indent=1, default=float))
    for base, res in out.items():
        print('=' * 20, base)
        rows = [('BASE', *[res['base'][p][k] for p in PERIODS for k in ('n', 'mean_bps', 'pf')], '')]
        for a, r in res['alternatives'].items():
            rows.append((a + f" (miss {r['missed_fill_rate']})", *[r[p][k] for p in PERIODS for k in ('n', 'mean_bps', 'pf')], r['kept']))
        for a, r in res['filters'].items():
            rows.append((a, *[r[p][k] for p in PERIODS for k in ('n', 'mean_bps', 'pf')], r['kept']))
        if 'combined' in res:
            rows.append(('COMBINED ' + '+'.join(res['kept_filters']), *[res['combined'][p][k] for p in PERIODS for k in ('n', 'mean_bps', 'pf')], ''))
        rows.append((f"SCORE top {res['score']['top_fraction']}", *[res['score'][p][k] for p in PERIODS for k in ('n', 'mean_bps', 'pf')], ''))
        cols = ['variant'] + [f'{p}_{k}' for p in PERIODS for k in ('n', 'bps', 'pf')] + ['kept']
        pd.set_option('display.width', 250)
        print(pd.DataFrame(rows, columns=cols).to_string(index=False))


if __name__ == '__main__':
    main()

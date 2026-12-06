"""Run the study on data that cannot be copied to the cloud (Binance + HistData files on Kelvin's Mac) and print a
small JSON digest that is sent back as text.

    python -m qt.ictlab.remote dev  > dev_digest.json      # DEV only (never touches 2023+ bars)
    python -m qt.ictlab.remote hold SELECTION.json > hold_digest.json

Digest = test count, every test with p_rand < 0.01 or meeting the non-BH DEV rules (enough for an exact global BH:
the BH threshold here is far below 0.01), family summaries, pooled default-variant stats and the order-flow proxy
check (BVC delta vs true Binance taker delta)."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from .run import OUT, available, dev_symbol
from .select import asset_group, pooled


def proxy_check():
    from .panel import _bvc, load
    res = {}
    for sym in ('BTCUSDT', 'ETHUSDT', 'SOLUSDT'):
        try:
            P = load(sym)
        except FileNotFoundError:
            continue
        a = P.a
        dev = P.s['year'][a['sess']] <= 2022
        true = a['delta'][dev]; prox = _bvc(a['c'], a['v'], a['sess'])[dev]
        sgn = np.mean(np.sign(true) == np.sign(prox))
        # 15-minute aggregates (what the CVD / VWAP-delta rules use)
        k = np.arange(dev.sum()) // 15
        t15 = np.bincount(k, true); p15 = np.bincount(k, prox)
        res[sym] = dict(corr_1m=float(np.corrcoef(true, prox)[0, 1]), sign_agree_1m=float(sgn),
                        corr_15m=float(np.corrcoef(t15, p15)[0, 1]))
    return res


def dev():
    syms = [s for s in available() if s.endswith('USDT') or s in
            ('EURUSD', 'GBPUSD', 'USDJPY', 'XAUUSD', 'NSXUSD', 'SPXUSD', 'WTIUSD')]
    with ProcessPoolExecutor(2) as ex:
        for s, msg in ex.map(dev_symbol, syms):
            print(s, msg, file=sys.stderr, flush=True)
    D = pd.concat([pd.read_parquet(OUT / 'dev' / f'{s}.parquet') for s in syms], ignore_index=True)
    D['asset_group'] = [asset_group(s, k) for s, k in zip(D['sym'], D['kind'])]
    T = D[D['n'] > 0].copy()
    T['p_rand'] = T['p_rand'].fillna(1.0)
    need = np.where(T['yrs'] >= 6, 4, np.ceil(0.6 * T['yrs']))
    T['dev_pass_no_bh'] = ((T['n'] >= 100) & (T['meanR'] > 0) & (T['pf'] >= 1.10) & (T['t'] >= 2.0) &
                           (T['yrs_pos'] >= need) & (T['p_rand'] < 0.05))
    keep = T[T['dev_pass_no_bh']].sort_values('t', ascending=False).head(30)
    small = sorted(round(float(x), 7) for x in T.loc[T['p_rand'] < 0.01, 'p_rand'])
    cols = ['sym', 'kind', 'family', 'cfg', 'params', 'n', 'meanR', 'gross_meanR', 'meanR_fut', 'pf', 't', 'yrs',
            'yrs_pos', 'p_rand', 'asset_group', 'dev_pass_no_bh', 'true_delta']
    fam = T.groupby(['asset_group', 'family']).agg(
        cfgs=('cfg', 'size'), med_meanR=('meanR', 'median'), med_grossR=('gross_meanR', 'median'),
        share_pos=('meanR', lambda x: float((x > 0).mean())), best_t=('t', 'max')).reset_index()
    out = dict(n_tests=int(len(T)), symbols=syms, n_dev_pass_no_bh=int(T['dev_pass_no_bh'].sum()),
               pvals_below_001=small, kept=keep[cols].round(5).to_dict('records'),
               families=fam.round(4).to_dict('records'), pooled=pooled(D).round(4).to_dict('records'),
               proxy_check=proxy_check())
    print(json.dumps(out, default=float))


def hold(sel_path):
    from . import hold as H
    sel = json.load(open(sel_path))
    cache = {}
    rows = []
    for c in sel.get('candidates', []) + sel.get('secondary', []):
        st, df = H.evaluate(c['sym'], c['family'], c['params'], cache)
        st.update(c)
        rows.append(st)
    print(json.dumps(rows, default=float))


if __name__ == '__main__':
    if sys.argv[1] == 'dev':
        dev()
    else:
        hold(sys.argv[2])

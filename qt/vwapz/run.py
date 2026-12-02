"""DEV selection, single HOLDOUT run, and the integration test with Noise Area (see PROTOCOL.md)."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load
from qt.propsys.stage1 import stats
from qt.vwapz.sim import INST, COMM, variants, name, simulate

DEV = (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2022-12-31').date())
HOLD = (pd.Timestamp('2023-01-01').date(), pd.Timestamp('2026-12-31').date())
PLAIN = dict(z_in=2.0, z_out=0.0, k_stop=2.0, regime=False, tod=(29, 359), volf=False, volu=False)


def usd(S, sym):
    return S['pnl'] * INST[sym][1] - COMM * S['legs']


def win(S, w):
    return S[(S['date'] >= w[0]) & (S['date'] <= w[1])]


if __name__ == '__main__':
    out, keep = [], {}
    for sym in ('QQQ', 'SPY', 'GLD'):
        D = load(sym)
        rows, sims = [], {}
        for p in variants():
            S = simulate(D, p, sym); sims[name(p)] = (p, S)
            d = win(S, DEV)
            rows.append(dict(sym=sym, variant=name(p), trades=int(d['legs'].sum()), **stats(usd(d, sym), d['legs'] > 0)))
        R = pd.DataFrame(rows).sort_values('sharpe', ascending=False)
        R.to_csv(f'data/fl/vwapz_dev_{sym}.csv', index=False)
        print(sym, 'DEV positive Sharpe:', int((R['sharpe'] > 0).sum()), 'of', len(R), '| best', R.iloc[0][['variant', 'sharpe', 'pf', 'net', 'trades']].to_dict(), flush=True)
        top = R[R['trades'] >= 300].head(3)['variant'].tolist()
        for v in top + [name(PLAIN)]:
            p, S = sims[v]
            for wn, w in (('DEV', DEV), ('HOLDOUT', HOLD)):
                d = win(S, w)
                out.append(dict(sym=sym, micro=INST[sym][0], variant=v, plain=v == name(PLAIN), window=wn,
                                trades=int(d['legs'].sum()), **stats(usd(d, sym), d['legs'] > 0)))
        keep[sym] = top[0] if len(top) else None
        pd.concat({v: sims[v][1] for v in set(top + [name(PLAIN)])}, names=['variant']).reset_index(level=0).to_parquet(f'data/fl/vwapz_days_{sym}.parquet')
    O = pd.DataFrame(out)
    O.to_csv('data/fl/vwapz_holdout.csv', index=False)
    json.dump(keep, open('data/fl/vwapz_best.json', 'w'))
    print(O[['sym', 'variant', 'window', 'trades', 'net', 'pf', 'sharpe', 'maxdd', 't']].to_string(index=False))

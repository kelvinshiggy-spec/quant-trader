"""Stage 1 (DEV only): standalone stats of the 108 variants at 1 MNQ, net of MNQ costs + commission."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate, variants, name, USD, COMM

DEV = (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2022-12-31').date())
HOLD = (pd.Timestamp('2023-01-01').date(), pd.Timestamp('2026-12-31').date())


def usd(S):
    return S['pnl'] * USD - COMM * S['legs']


def stats(x, traded):
    pos, neg = x[x > 0].sum(), -x[x < 0].sum()
    eq = x.cumsum(); dd = (eq - eq.cummax()).min()
    return dict(days=int(len(x)), traded=int(traded.sum()), net=round(float(x.sum())), per_day=round(float(x.mean()), 2),
                sharpe=round(float(x.mean() / x.std() * np.sqrt(252)), 2) if x.std() > 0 else 0.0,
                pf=round(float(pos / max(neg, 1e-9)), 3), maxdd=round(float(dd)),
                t=round(float(x.mean() / x.std() * np.sqrt(len(x))), 2) if x.std() > 0 else 0.0)


if __name__ == '__main__':
    D = load()
    rows, allres = [], {}
    for p in variants():
        S = simulate(D, p)
        S['usd'] = usd(S)
        allres[name(p)] = S
        d = S[(S['date'] >= DEV[0]) & (S['date'] <= DEV[1])]
        rows.append(dict(variant=name(p), **p, **stats(d['usd'], d['legs'] > 0)))
    R = pd.DataFrame(rows).sort_values('sharpe', ascending=False)
    pd.concat({k: v for k, v in allres.items()}, names=['variant']).reset_index(level=0).to_parquet('data/fl/propsys_days.parquet')
    R.to_csv('data/fl/stage1_dev.csv', index=False)
    print(R.head(15).to_string(index=False))
    print(R[R['variant'] == 'stop0_tgt0_ent0_vol0_confnone'].to_string(index=False))
    keep = R[R['traded'] >= 300].head(3)['variant'].tolist()
    json.dump({'selected': keep, 'base': 'stop0_tgt0_ent0_vol0_confnone'}, open('data/fl/stage1_selected.json', 'w'))
    print('SELECTED', keep)

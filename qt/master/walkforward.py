"""Nested yearly walk-forward of signal/exit switches (PROTOCOL.md section B)."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.master.engine import run, CANDS

CACHE = {}


def series(flt, sym='QQQ'):
    k = (sym, tuple(sorted(flt)))
    if k not in CACHE:
        CACHE[k] = run(sym, flt)
    return CACHE[k]


def sharpe(x):
    return float(x.mean() / x.std() * np.sqrt(252)) if x.std() > 0 else 0.0


def wf(sym='QQQ', years=range(2019, 2027), step=0.10):
    folds, oos = [], []
    for y in years:
        def tr(flt):
            S = series(flt, sym); return sharpe(S.loc[S['date'].dt.year < y, 'usd'])
        cur = []; cur_s = tr(cur); trail = []
        while True:
            best = None
            for cnd in CANDS:
                if cnd in cur or (cnd == 'F11' and 'F12' in cur) or (cnd == 'F12' and 'F11' in cur):
                    continue
                s = tr(cur + [cnd])
                if s >= cur_s + step and (best is None or s > best[1]):
                    best = (cnd, s)
            if not best:
                break
            cur.append(best[0]); cur_s = best[1]; trail.append(best)
        S = series(cur, sym)
        t = S[S['date'].dt.year == y].copy(); t['fold_filters'] = '+'.join(cur) or 'champion'
        oos.append(t)
        folds.append(dict(year=y, selected=cur, train_sharpe=round(cur_s, 2), test_sharpe=round(sharpe(t['usd']), 2),
                          champion_test_sharpe=round(sharpe(series([], sym).query('date.dt.year == @y')['usd']), 2)))
        print(folds[-1], flush=True)
    return pd.concat(oos, ignore_index=True), folds


if __name__ == '__main__':
    W, folds = wf()
    W.to_parquet('data/fl/wf_oos_QQQ.parquet')
    C = series([]); C = C[C['date'].dt.year >= 2019]
    # single-switch contributions on 2017-2022 (descriptive) and 2019-26
    rows = []
    for cnd in CANDS:
        S = series([cnd]); a = S[S['date'].dt.year <= 2022]; b = S[S['date'].dt.year >= 2023]
        rows.append(dict(switch=cnd, sharpe_17_22=round(sharpe(a['usd']), 2), sharpe_23_26=round(sharpe(b['usd']), 2),
                         traded_days_17_26=int((S['legs'] > 0).sum()), net_17_26=round(float(S['usd'].sum()))))
    base = series([])
    rows.insert(0, dict(switch='champion', sharpe_17_22=round(sharpe(base[base['date'].dt.year <= 2022]['usd']), 2),
                        sharpe_23_26=round(sharpe(base[base['date'].dt.year >= 2023]['usd']), 2),
                        traded_days_17_26=int((base['legs'] > 0).sum()), net_17_26=round(float(base['usd'].sum()))))
    R = pd.DataFrame(rows); R.to_csv('data/fl/switch_contrib.csv', index=False); print(R.to_string(index=False))
    out = dict(folds=folds, wf_sharpe_2019_26=round(sharpe(W['usd']), 2), champion_sharpe_2019_26=round(sharpe(C['usd']), 2),
               wf_net=round(float(W['usd'].sum())), champion_net=round(float(C['usd'].sum())))
    json.dump(out, open('data/fl/wf_summary.json', 'w'), indent=1, default=str)
    print(out)

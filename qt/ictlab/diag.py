"""Diagnostic (not part of the verdict): how did EVERY DEV-passing config do on the holdout? Measures whether DEV
selection generalises at all. Run only after the frozen selection was judged (holdout.json written)."""
from __future__ import annotations

import json

import pandas as pd

from .panel import load
from .run import OUT, extras, is_limit, run_one, split_range, stats, trade_frame


def main():
    T = pd.read_parquet(OUT / 'dev_all.parquet')
    P = T[T['dev_pass'] & T['kind'].isin(['equity', 'crypto_alpaca'])]
    rows = []
    for sym, g in P.groupby('sym'):
        Pn = load(sym); X = extras(Pn); lo, hi = split_range(Pn, 'hold')
        for r in g.itertuples():
            prm = json.loads(r.params)
            st = stats(trade_frame(Pn, run_one(Pn, X, r.family, prm, lo, hi), is_limit(r.family, prm)))
            rows.append(dict(sym=sym, family=r.family, cfg=r.cfg, dev_t=r.t, dev_meanR=r.meanR,
                             hold_n=st.get('n', 0), hold_meanR=st.get('meanR'), hold_pf=st.get('pf'),
                             hold_t=st.get('t'), hold_meanR_fut=st.get('meanR_fut')))
    D = pd.DataFrame(rows)
    D.to_csv(OUT / 'diag_all_dev_passers_holdout.csv', index=False)
    print(len(D), 'configs; holdout meanR>0:', round((D.hold_meanR > 0).mean(), 3), 'median holdout meanR',
          round(D.hold_meanR.median(), 4), 'median DEV meanR', round(D.dev_meanR.median(), 4))
    print(D.groupby('sym').agg(n=('cfg', 'size'), dev=('dev_meanR', 'median'), hold=('hold_meanR', 'median'),
                               pos=('hold_meanR', lambda x: (x > 0).mean()), best_t=('hold_t', 'max')).round(3))


if __name__ == '__main__':
    main()

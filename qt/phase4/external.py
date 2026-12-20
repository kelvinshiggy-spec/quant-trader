"""Phase 4 section 5: Davey K6 (30-min ADX stop-and-reverse) re-assessed on the Phase 4 split (exploratory only).

python -m qt.phase4.external   -> data/phase4/k6_newsplit.json
The K6 family (48 cells, qt/extalgo/families.py) is graded on DEV 2016-03..2021-12 with the Phase 4 gates (BH q 0.10
over its 48 cells, >= 100 trades, PF >= 1.10, day-clustered t >= 2); the best DEV cell is checked on VAL and TEST
regardless, labelled exploratory, because K6 already failed the Dec 19 pre-registered IS rule."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from qt.extalgo import families as F
from qt.extalgo import run as RN
from qt.extalgo import bars as BR

DEV = ('2016-03-01', '2021-12-31'); VAL = ('2022-01-01', '2023-12-31'); TEST = ('2024-01-01', '2026-12-18')
OUT = Path('data/phase4')


# Davey "My 5 Favorite Algo Trading Strategy Entries" (YouTube D_P_XqB5nHs; title confirmed via YouTube oEmbed
# 2026-12-20). The video itself could not be read; the rules come from a secondary write-up of a Davey seminar with the
# same five entries (prorealcode.com/topic/5-entries-from-kevin-davey). Entry 4 (highest/lowest close) = K7, already
# rejected Dec 19; entry 2 (break of a fixed-time bar's range "after a regular report") = an opening-range breakout,
# rejected Dec 13 -> not re-run. Entries 1, 3, 5 are new here. Davey gives entries only; exits follow the Dec 19 Davey
# convention: stop-and-reverse, flat at the session close (day trading only), no other stop.
def davey5_configs():
    C = []
    for tf in (30, 60):
        for xr in (10, 20):
            for db in (5, 10):
                C.append(dict(fam='E1', tf=tf, xr=xr, db=db))
        for sl in (3, 5):
            for slx in (20, 40):
                C.append(dict(fam='E5', tf=tf, sl=sl, slx=slx))
    for tf in (15, 30, 60):
        for ln in (5, 10, 20):
            C.append(dict(fam='E3', tf=tf, len=ln))
    return C


def davey5_trades(c, B):
    from qt.extalgo import sim as SM
    cl = B['c']
    if c['fam'] == 'E1':        # momentum + big range
        r = B['h'] - B['l']
        big = r > pd.Series(r).rolling(c['xr']).mean().to_numpy() + 2 * pd.Series(r).rolling(c['xr']).std().to_numpy()
        lb = BR.lag(cl, c['db'])
        sig = F._sig(big & (cl > lb), big & (cl < lb))
    elif c['fam'] == 'E3':      # low-volume reversal
        lowv = B['v'] < pd.Series(B['v']).rolling(5).mean().to_numpy()
        sig = F._sig(lowv & (cl <= BR.lowest(cl, c['len'])), lowv & (cl >= BR.highest(cl, c['len'])))
    else:                       # dueling momentum
        a, b = BR.lag(cl, c['sl']), BR.lag(cl, c['slx'])
        sig = F._sig((cl > a) & (cl < b), (cl < a) & (cl > b))
    return SM.trades(B, sig, reverse=1)


def davey5():
    rows = []
    B = {tf: BR.bars(tf) for tf in (15, 30, 60)}
    for c in davey5_configs():
        T = davey5_trades(c, B[c['tf']]); T['date'] = pd.to_datetime(T['date'])
        r = dict(cfg=' '.join(f'{k}={v}' for k, v in c.items()))
        for nm, (a, b) in dict(dev=DEV, val=VAL, test=TEST).items():
            s = RN.stats(T, pd.Timestamp(a), pd.Timestamp(b))
            r.update({f'{nm}_{k}': s[k] for k in ('n', 'mean', 'pf', 't', 'p')})
        rows.append(r)
    G = pd.DataFrame(rows)
    G['bh'] = RN.bh(G['dev_p'].fillna(1).to_numpy())
    G['dev_pass'] = G['bh'] & (G['dev_n'] >= 100) & (G['dev_pf'] >= 1.10) & (G['dev_t'] >= 2)
    G.to_csv(OUT / 'davey5_newsplit.csv', index=False)
    surv = G[G['dev_pass']]
    out = dict(cells=len(G), dev_pass=int(G['dev_pass'].sum()), dev_positive=int((G['dev_mean'] > 0).sum()),
               best_dev=G.sort_values('dev_t', ascending=False).iloc[0].to_dict(),
               survivors_val=surv[['cfg', 'val_n', 'val_mean', 'val_pf']].to_dict('records'))
    (OUT / 'davey5_newsplit.json').write_text(json.dumps(out, indent=1, default=float))
    print(G[['cfg', 'dev_n', 'dev_mean', 'dev_t', 'bh', 'dev_pass']].to_string())
    print(json.dumps(out, indent=1, default=float))


def main():
    rows = []
    B = {tf: BR.bars(tf) for tf in (15, 30)}
    for c in [c for c in F.configs() if c['fam'] == 'K6']:
        T = F.bar_trades(c, B[c['tf']])
        T['date'] = pd.to_datetime(T['date'])
        r = dict(cfg=F.label(c))
        for nm, (a, b) in dict(dev=DEV, val=VAL, test=TEST).items():
            s = RN.stats(T, pd.Timestamp(a), pd.Timestamp(b))
            r.update({f'{nm}_{k}': s[k] for k in ('n', 'mean', 'pf', 't', 'p')})
        rows.append(r)
    G = pd.DataFrame(rows)
    G['bh'] = RN.bh(G['dev_p'].fillna(1).to_numpy())
    G['dev_pass'] = G['bh'] & (G['dev_n'] >= 100) & (G['dev_pf'] >= 1.10) & (G['dev_t'] >= 2)
    best = G.sort_values('dev_t', ascending=False).iloc[0]
    out = dict(cells=len(G), dev_pass=int(G['dev_pass'].sum()), dev_positive=int((G['dev_mean'] > 0).sum()),
               best_dev=best.to_dict(), val_positive=int((G['val_mean'] > 0).sum()),
               test_positive=int((G['test_mean'] > 0).sum()),
               family_mean={k: round(float(G[f'{k}_mean'].mean()), 2) for k in ('dev', 'val', 'test')})
    G.to_csv(OUT / 'k6_newsplit.csv', index=False)
    (OUT / 'k6_newsplit.json').write_text(json.dumps(out, indent=1, default=float))
    print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    import sys
    davey5() if len(sys.argv) > 1 and sys.argv[1] == 'davey5' else main()

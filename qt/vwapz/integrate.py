"""Integration test (HOLDOUT): Noise Area improved alone vs + the DEV-best VWAP-z MR on MNQ (only MR that passed the
DEV Sharpe > 0.5 gate). Sizing/rules as chosen on DEV in qt/propsys (Topstep fixed 0.2, Tradeify fixed 0.3)."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate as nsim
from qt.propsys.stage2 import PARSE
from qt.propsys.stage1 import stats
from qt.propsys.prop import replay, DEV, HOLD
from qt.vwapz.sim import name, simulate as zsim, variants

if __name__ == '__main__':
    D = load('QQQ')
    N = nsim(D, PARSE('stop2_tgt3_ent0_vol0_confvwap'))
    zv = 'z2.5_out0.5_stop2_reg1_todall_vol1_volu0'
    p = [q for q in variants() if name(q) == zv][0]
    Z = zsim(D, p, 'QQQ')
    C = N.copy()
    C['pnl'] = N['pnl'] + Z['pnl']; C['legs'] = N['legs'] + Z['legs']
    C['worst'] = N['worst'] + Z['worst']; C['best'] = N['best'] + Z['best']
    rows = []
    for lab, S in (('Noise Area improved', N), ('VWAP-z MR (QQQ best)', Z), ('Noise + MR', C)):
        for wn, w in (('DEV', DEV), ('HOLDOUT', HOLD)):
            d = S[(S['date'] >= w[0]) & (S['date'] <= w[1])]
            st = stats(d['pnl'] * 82 - 1.24 * d['legs'], d['legs'] > 0)
            r = dict(book=lab, window=wn, net=st['net'], pf=st['pf'], sharpe=st['sharpe'], maxdd=st['maxdd'])
            if lab != 'VWAP-z MR (QQQ best)':
                for firm, sz in (('Topstep50K', ('fixed', 0.2)), ('Tradeify50K', ('fixed', 0.3))):
                    a = replay(S, w, firm, sz)
                    r[f'{firm}_pass'] = a['pass_rate']; r[f'{firm}_funded120'] = a.get('funded_survive_120d'); r[f'{firm}_ev'] = a.get('ev_per_attempt')
            rows.append(r)
    R = pd.DataFrame(rows); R.to_csv('data/fl/vwapz_integration.csv', index=False)
    print(R.to_string(index=False))

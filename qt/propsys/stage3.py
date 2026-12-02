"""Stage 3: funded-account sizing chosen on DEV (by EV per attempt), then the single HOLDOUT run."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate, USD, COMM
from qt.propsys.prop import FIRMS, DEV, HOLD, replay
from qt.propsys.stage2 import PARSE
from qt.propsys.stage1 import stats

FSZ = [None, ('adaptive', 0.15), ('adaptive', 0.25), ('fixed', 0.2)]

if __name__ == '__main__':
    ch = pd.read_csv('data/fl/stage2_chosen.csv')
    base = json.load(open('data/fl/stage1_selected.json'))['base']
    D = load(); cache = {}
    rows = []
    for firm in FIRMS:
        c = ch[ch['firm'] == firm].sort_values('pass_rate', ascending=False)
        top = c.iloc[0]
        b = c[(c['config'] == base) & (c['cut'] == 0.0)].iloc[0]
        for label, r in (('original', b), ('improved', top)):
            key = (r['config'], r['cut'])
            if key not in cache:
                cache[key] = simulate(D, PARSE(r['config']), cut_k=r['cut'])
            S = cache[key]
            sz = tuple([r['sizing'].split()[0], float(r['sizing'].split()[1])])
            dev_f = [(fs, replay(S, DEV, firm, sz, f_sizing=fs)) for fs in FSZ]
            fs, _ = max(dev_f, key=lambda x: x[1].get('ev_per_attempt', -1e9))
            for win_name, win in (('DEV 2017-22', DEV), ('HOLDOUT 2023-26', HOLD)):
                d = S[(S['date'] >= win[0]) & (S['date'] <= win[1])]
                x = d['pnl'] * USD - COMM * d['legs']
                st = stats(x, d['legs'] > 0)
                a = replay(S, win, firm, sz, f_sizing=fs)
                z = replay(S, win, firm, sz, f_sizing=fs, coin=True)
                nl = replay(S, win, firm, sz, f_sizing=fs, ch_days=250)
                rows.append(dict(firm=firm, version=label, config=r['config'], day_cut=r['cut'], sizing=a['sizing'],
                                 funded_sizing=a['funded_sizing'], window=win_name, net_1mnq=st['net'], pf=st['pf'],
                                 sharpe=st['sharpe'], maxdd_1mnq=st['maxdd'], pass_60d=a['pass_rate'],
                                 pass_no_limit=nl['pass_rate'], coin_pass=z['pass_rate'], fail=a['fail_rate'],
                                 med_days=a['med_days'], funded_survive_120d=a.get('funded_survive_120d'),
                                 got_payout=a.get('got_a_payout'), payouts_per_pass=a.get('payouts_per_pass'),
                                 ev_per_attempt=a.get('ev_per_attempt'), coin_ev=z.get('ev_per_attempt')))
                print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv('data/fl/stage3_holdout.csv', index=False)

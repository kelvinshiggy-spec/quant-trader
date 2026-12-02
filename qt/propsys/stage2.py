"""Stage 2 (DEV only): pick sizing per (strategy config, firm) by DEV pass rate; then rank configs per firm."""
from __future__ import annotations
import json, sys
import pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate
from qt.propsys.prop import FIRMS, SIZING, DEV, replay

PARSE = lambda v: dict(stop_k=float(v.split('_')[0][4:]), tgt_k=float(v.split('_')[1][3:]), max_ent=int(v.split('_')[2][3:]),
                       volf=bool(int(v.split('_')[3][3:])), confirm=['none', 'vwap', 'orb'].index(v.split('_')[4][4:]))

if __name__ == '__main__':
    sel = json.load(open('data/fl/stage1_selected.json'))
    D = load()
    rows = []
    for v in [sel['base']] + sel['selected']:
        for cut in (0.0, 1.0):
            S = simulate(D, PARSE(v), cut_k=cut)
            for firm in FIRMS:
                for sz in SIZING:
                    r = replay(S, DEV, firm, sz)
                    rows.append(dict(config=v, cut=cut, **r)); print(rows[-1], flush=True)
    R = pd.DataFrame(rows)
    R.to_csv('data/fl/stage2_dev.csv', index=False)
    best = R.sort_values('pass_rate', ascending=False).groupby(['config', 'cut', 'firm']).head(1)
    best.to_csv('data/fl/stage2_chosen.csv', index=False)
    print(best.sort_values(['firm', 'pass_rate'], ascending=[True, False]).to_string(index=False))

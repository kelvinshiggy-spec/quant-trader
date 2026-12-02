"""Where does the gross edge go? Re-price the same setups step by step, adding one execution assumption at a time.
python -m qt.audit.decompose <min1 dir> <start> <end> SYM..."""
from __future__ import annotations
import json
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.audit.validate import etf_days, COST_JSON
from qt.audit.run import run_day
from qt.audit.execution import BotModel, FutModel


def main(root, start, end, syms):
    costs = json.loads(COST_JSON.read_text())
    steps = [('1 bot (bar prices)', None, 0, 0, 0, False),
             ('2 cent grid, limits/targets fill at price', 'grid', 0, 0, 0, False),
             ('3 + entry/EOD cross measured spread', 'grid', 1, 0, 0, False),
             ('4 + stop slips 1 tick', 'grid', 1, 1, 0, False),
             ('5 + limits/targets need 1c trade-through', 'grid', 1, 1, 1, False)]
    rows = []
    for s in syms:
        c = costs.get(s, costs['default'])
        for d, A, atr in etf_days(root, s):
            if not (pd.Timestamp(start).date() <= d <= pd.Timestamp(end).date()):
                continue
            o, h, l, cl = A[:, 0], A[:, 1], A[:, 2], A[:, 3]
            for name, kind, spr, slip, thr, _ in steps:
                if kind is None:
                    rr = run_day(dict(sym=s, date=d, o=o, h=h, l=l, c=cl, atr=atr), BotModel())
                else:
                    half = c['half_spread'] * spr
                    qb = np.r_[o[0], cl] - half if spr else np.r_[o, cl[-1]]
                    qa = np.r_[o[0], cl] + half if spr else np.r_[o, cl[-1]]
                    m = FutModel(0.01, slip_ticks=slip, through_ticks=thr)
                    rr = run_day(dict(sym=s, date=d, o=o, h=h, l=l, c=cl, atr=atr, qb=qb, qa=qa), m)
                for r in rr:
                    rows.append((name, s, r['variant'], r['pts'] / r['risk_pts']))
    T = pd.DataFrame(rows, columns=['step', 'sym', 'variant', 'R'])
    P = T.pivot_table(index='variant', columns='step', values='R', aggfunc='mean').round(3)
    N = T.pivot_table(index='variant', columns='step', values='R', aggfunc='size')
    pd.set_option('display.width', 250)
    print(P.to_string())
    print(N.iloc[:, [0, -1]].to_string())
    return P


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])

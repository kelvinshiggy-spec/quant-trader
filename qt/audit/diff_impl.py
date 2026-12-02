"""Trade-by-trade comparison: the bot's code (qt/daytrade/crt_orb.py) vs the independent re-implementation
(qt/audit, BotModel = same execution assumptions) on identical minute arrays. Any mismatch = an implementation
difference in one of the two."""
from __future__ import annotations
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade import crt_orb as B
from qt.audit.run import run_day
from qt.audit.execution import BotModel


def bot_rows(sym, d, A, atr):
    rows = []
    for strat, grid, fn in (('crt', B.CRT_GRID, B.crt_day), ('orb', B.ORB_GRID, B.orb_day)):
        for p in grid:
            for side, px, ex, risk, j, xj in fn(A, atr, p):
                rows.append(dict(sym=sym, date=d, variant=B.vname(strat, p), side=side, entry_m=j, entry=px,
                                 exit_m=xj, exit=ex))
    return rows


def compare(sym, root=None):
    if root:
        B.ROOT = root
    days = B.load_days(sym)
    bot, mine = [], []
    model = BotModel()
    for d, A, atr in days:
        bot += bot_rows(sym, d, A, atr)
        mine += run_day(dict(sym=sym, date=d, o=A[:, 0], h=A[:, 1], l=A[:, 2], c=A[:, 3], atr=atr), model)
    X, Y = pd.DataFrame(bot), pd.DataFrame(mine)
    k = ['sym', 'date', 'variant', 'entry_m']
    M = X.merge(Y, on=k, how='outer', suffixes=('_bot', '_aud'), indicator=True)
    both = M[M['_merge'] == 'both']
    same = (both['side_bot'] == both['side_aud']) & np.isclose(both['entry_bot'], both['entry_aud']) & \
           (both['exit_m_bot'] == both['exit_m_aud']) & np.isclose(both['exit_bot'], both['exit_aud'])
    return M, dict(sym=sym, days=len(days), bot=len(X), audit=len(Y), matched=int(same.sum()),
                   only_bot=int((M['_merge'] == 'left_only').sum()), only_audit=int((M['_merge'] == 'right_only').sum()),
                   differ=int((~same).sum()))


if __name__ == '__main__':
    out = []
    for s in sys.argv[1:]:
        M, r = compare(s)
        print(r, flush=True)
        bad = M[(M['_merge'] != 'both')]
        if len(bad):
            print(bad.head(10).to_string())

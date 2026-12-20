import numpy as np
import pandas as pd

from qt.complement import data as CD
from qt.masterbot import data as MD
from qt.phase4.noise_audit import trades
from qt.phase5 import qc_noise as Q


def test_qc_core_matches_engine_on_qqq():
    N = CD.load('MNQ')
    X = trades(N, cost_mult=0.0)
    rows = []
    for i in np.flatnonzero(N['ok']):
        for t in Q.session_sim(*(list(N[k][i]) for k in ('o', 'h', 'l', 'c', 'v', 'tp')), list(N['sig'][i]),
                               N['prev_ref'][i], tick=0.0):
            rows.append((i, t[0], t[1], t[3], t[5]))
    assert np.array_equal(np.array(rows), X[['sess', 'side', 'eb', 'xb', 'why']].to_numpy())


def test_book_feed_matches_engine_2019():
    """Feed raw QQQ minute bars as one 'contract' through Book (as QuantConnect would) for 2019."""
    D = MD.rth('QQQ')
    days = pd.to_datetime(pd.Series(D['days']))
    idx = np.flatnonzero(((days >= '2018-11-01') & (days <= '2019-12-31')).to_numpy())
    B = Q.Book('X', tick=0.0)
    recs = {}
    for i in idx:
        full_i = bool(D['full'][i])
        orig = Q.build_session
        Q.build_session = lambda rows, f=full_i, g=orig: (lambda r: r[:6] + (f,) if r else r)(g(rows))
        for m in range(390):
            B.add_bar('QQQ', m, D['o'][i, m], D['h'][i, m], D['l'][i, m], D['c'][i, m], D['v'][i, m])
        B.prev_vol = B.prev_vol or {'QQQ': 1.0}
        r = B.finish_day(days[i].strftime('%Y%m%d'))
        Q.build_session = orig
        if r:
            recs[days[i].strftime('%Y%m%d')] = r.split('|')[0].split(',') + ['|', r]
    N = CD.load('MNQ')
    X = trades(N, cost_mult=0.0)
    X = X[(pd.to_datetime(X['date']) >= '2019-01-01') & (pd.to_datetime(X['date']) <= '2019-12-31')]
    got = []
    for d, f in recs.items():
        if d < '20190101' or f[3] != '1':
            continue
        n = int(f[10])
        for k in range(n):
            t = f[11 + 9 * k: 20 + 9 * k]
            got.append((d, int(t[0]), int(t[1]), int(t[3]), int(t[5])))
    exp = [(pd.Timestamp(r.date).strftime('%Y%m%d'), r.side, r.eb, r.xb, r.why) for r in X.itertuples()]
    assert got == exp


def test_variant_champion_cell_equals_record():
    N = CD.load('MNQ')
    i = int(np.flatnonzero(N['ok'])[500])
    args = [list(N[k][i]) for k in ('o', 'h', 'l', 'c', 'v', 'tp')] + [list(N['sig'][i]), N['prev_ref'][i]]
    base = Q.session_sim(*args, tick=1e-5)
    cell = Q.GRID.index((2.0, 3.0, 1))
    assert Q.gross_points(base, 1e-5) == Q.gross_points(Q.session_sim(*args, tick=1e-5, stop_k=2.0, tgt_k=3.0, vwap=True), 1e-5)
    assert cell == 9

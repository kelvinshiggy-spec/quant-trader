import numpy as np
import pandas as pd

from qt.phase4 import forward_log as FL
from qt.phase4 import complements as C


def test_reconcile_flags():
    live = pd.DataFrame(dict(date=['2026-12-21', '2026-12-22'], side=[1, -1], entry_m=[33, 60], exit_m=[389, 90],
                             usd=[100.0, -50.0]))
    sim = pd.DataFrame(dict(date=['2026-12-21', '2026-12-23'], side=[1, 1], entry_m=[30, 30], exit_m=[389, 389],
                            usd=[200.0, 10.0]))
    M = FL.reconcile(live, sim).set_index('date')
    assert 'LATE' in M.loc[pd.Timestamp('2026-12-21').date(), 'flags']
    assert 'PNL' in M.loc[pd.Timestamp('2026-12-21').date(), 'flags']
    assert M.loc[pd.Timestamp('2026-12-22').date(), 'flags'] == 'EXTRA'
    assert M.loc[pd.Timestamp('2026-12-23').date(), 'flags'] == 'MISSED'


def test_c5_drive_failure_short_after_failed_up_drive():
    L = 390
    o = np.ones((1, L)); c = np.ones((1, L))
    c[0, :15] = np.linspace(1.0, 1.01, 15)          # up drive of 1% in 15 minutes
    c[0, 15:45] = np.linspace(1.01, 1.001, 30)      # retraces 90%
    c[0, 45:] = 0.995
    o[0, 1:] = c[0, :-1]
    h = np.maximum(o, c) + 1e-4; l = np.minimum(o, c) - 1e-4
    sig = np.full((1, L), 0.003)
    T = C.c5_drive_failure(o, h, l, c, sig, np.array([True]), 15, 1.0, 0.75, 1e-5, 2e-5)
    assert len(T) == 1 and T[0, 1] == -1 and T[0, 2] == 45 and T[0, 7] > 0

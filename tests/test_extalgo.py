"""Hand-built checks of the extalgo position engine (fills next open, trail on closes, reverse, EOD, time exit)."""
import numpy as np

from qt.extalgo import sim as SM


def _B(o, h, l, c, last, atr=1.0):
    n = len(o)
    return dict(o=np.array(o, float), h=np.array(h, float), l=np.array(l, float), c=np.array(c, float),
                last=np.array(last, bool), atr15=np.full(n, atr), day=np.zeros(n, np.int64),
                days=np.array(['2024-01-02'] * n, dtype='datetime64[ns]'), notional=100.0, tickf=0.0,
                smin=570 + 5 * np.arange(n), emin=575 + 5 * np.arange(n))


def test_next_open_fill_and_eod():
    B = _B([100, 101, 102, 103], [100, 102, 103, 104], [100, 100, 101, 102], [100, 101.5, 102.5, 103.5],
           [0, 0, 0, 1])
    T = SM.trades(B, [1, 0, 0, 0], trail=0, reverse=1)
    assert len(T) == 1 and T['eb'][0] == 1 and T['xb'][0] == 3 and T['why'][0] == 0
    assert abs(T['usd'][0] - ((103.5 - 101) / 101 * 100 - SM.COMM)) < 1e-9
    assert abs(T['mae'][0] - ((100 - 101) / 101 * 100 - SM.COMM)) < 1e-9


def test_trail_on_close_and_reverse():
    # long at 101; closes 103 then 100.5 < 103 - 2*1 -> exit next open (bar 3)
    B = _B([100, 101, 103, 100, 99, 98], [100, 103, 104, 101, 99, 98], [100, 100, 102, 100, 97, 97],
           [100, 103, 100.5, 99, 98, 98], [0, 0, 0, 0, 0, 1])
    T = SM.trades(B, [1, 0, 0, 0, 0, 0], trail=2.0, reverse=1)
    assert T['eb'][0] == 1 and T['xb'][0] == 3 and T['why'][0] == 1
    R = SM.trades(B, [1, 0, -1, 0, 0, 0], trail=0.0, reverse=1)
    assert list(R['dir']) == [1, -1] and R['xb'][0] == 3 and R['eb'][1] == 3 and R['why'][1] == 0


def test_time_exit_and_delay():
    B = _B([100] * 6, [100] * 6, [100] * 6, [100] * 6, [0, 0, 0, 0, 0, 1])
    T = SM.trades(B, [1, 0, 0, 0, 0, 0], hold=2, reverse=0)
    assert T['eb'][0] == 1 and T['xb'][0] == 3 and T['why'][0] == 2
    D = SM.trades(B, [1, -1, 0, 1, 0, 0], reverse=1, delay=3)   # opposite exits only, re-entry blocked 3 bars
    assert len(D) == 1 and D['xb'][0] == 2

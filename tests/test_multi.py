import numpy as np
import pandas as pd

from qt.multi import study as S


def _arr(*x):
    return np.array(x, dtype=np.float64)


def test_simulate_enters_next_open_and_stop_wins_ties():
    o = _arr(100, 100, 100, 100); h = _arr(100, 101, 103, 100); l = _arr(100, 99, 95, 100); c = _arr(100, 100, 100, 100)
    sig = np.array([1, 0, 0, 0]); stop = _arr(98, 0, 0, 0); tgt = _arr(102, 0, 0, 0)
    flat = np.zeros(4, np.int64); keep = np.full(4, 2, np.int64)
    ei, xi, r, d = S.simulate(o, h, l, c, sig, stop, tgt, 10, flat, 0.0, keep)
    assert ei[0] == 1 and xi[0] == 2  # bar 1 touches neither; bar 2 touches both -> stop assumed
    assert abs(r[0] - (-0.02)) < 1e-12


def test_simulate_costs_and_gap_through_stop():
    o = _arr(100, 100, 90, 90); h = _arr(100, 100, 91, 91); l = _arr(100, 99, 89, 89); c = _arr(100, 100, 90, 90)
    sig = np.array([1, 0, 0, 0]); stop = _arr(98, 0, 0, 0); tgt = _arr(0, 0, 0, 0)
    ei, xi, r, d = S.simulate(o, h, l, c, sig, stop, tgt, 10, np.zeros(4, np.int64), 0.001, np.full(4, 2, np.int64))
    assert abs(r[0] - (-0.10 - 0.002)) < 1e-12  # gap fills at the open, not at the stop


def test_resample_frame_rth_and_flat_flag():
    idx = pd.date_range("2026-11-30 14:30", "2026-11-30 21:00", freq="1min", tz="UTC", inclusive="left")
    raw = pd.DataFrame(dict(o=1.0, h=1.0, l=1.0, c=1.0, v=1.0), index=idx)
    df = S.resample_frame(raw, "GLD", 5)
    assert len(df) == 78 and df.flat.iloc[-1] == 1 and df.flat.iloc[0] == 0

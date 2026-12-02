import datetime as dt
import numpy as np
import pandas as pd
from qt.core import mnq_data as md


def frame(scale, n=20, seed=0):
    rng = np.random.default_rng(seed); rows = []
    for d in pd.bdate_range("2026-10-01", periods=n):
        base = pd.Timestamp(dt.datetime.combine(d.date(), dt.time(9, 30)), tz="America/New_York").tz_convert("UTC")
        px = (100 + np.cumsum(rng.normal(0, 0.03, 390))) * scale
        rows += [{"t": base + pd.Timedelta(minutes=k), "o": px[k], "h": px[k], "l": px[k], "c": px[k], "v": 100.0} for k in range(390)]
    return pd.DataFrame(rows)


def test_compare_identical_paths_agree_fully(tmp_path):
    q = frame(1.0); m = frame(41.0)                      # same path, NQ-like scale
    r = md.compare(q, m)
    assert r["sessions"] == 20 - 14 and r["check_agreement"] == 1.0
    assert abs(r["qqq_proxy_usd"] - r["actual_mnq_usd"]) < 1.0
    p, n = md.append_archive(m.head(10), tmp_path); p, n = md.append_archive(m.head(20), tmp_path)
    assert n == 20

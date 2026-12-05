"""Astro study: ephemeris sanity against published dates, signal causality/alignment, statistics."""
import numpy as np
import pandas as pd
import pytest

ephem = pytest.importorskip("ephem")

from qt.astro import signals as sg
from qt.astro import study as st
from qt.astro.ephemeris import _year_chunk


@pytest.fixture(scope="module")
def H():
    df = pd.concat([_year_chunk(y) for y in (2023, 2024, 2025)])
    for b in sg.BODIES + ["node"]:
        lon = df[f"lon_{b}"].to_numpy()
        sp = (np.r_[np.diff(lon), np.nan] + 180.0) % 360.0 - 180.0
        df[f"spd_{b}"] = sp * 24.0
    return df.ffill()


def _dates(ix):
    return {str(x.date()) for x in ix}


def test_eclipses_match_published_dates(H):
    ev = sg.events(H)
    # NASA eclipse catalogue 2023-2025 (UTC dates)
    assert {"2023-04-20", "2023-10-14", "2024-04-08", "2024-10-02", "2025-03-29", "2025-09-21"} <= _dates(ev["solar_eclipse"])
    assert {"2023-05-05", "2023-10-28", "2024-03-25", "2024-09-18", "2025-03-14", "2025-09-07"} <= _dates(ev["lunar_eclipse"])
    assert len(ev["solar_eclipse"]) == 6


def test_mercury_retrograde_stations_2024(H):
    ev = sg.events(H)
    assert {"2024-04-01", "2024-08-05", "2024-11-26"} <= _dates(ev["station_retro_mercury"])


def test_full_moon_and_equinox(H):
    ev = sg.events(H)
    assert "2024-03-25" in _dates(ev["full_moon"])   # 07:00 UTC
    assert "2024-03-20" in _dates(ev["equinox_solstice"])


def test_event_windows_post_and_pre():
    times = pd.date_range("2024-01-01 21:00", periods=10, freq="D", tz="UTC")
    evs = {"x": pd.DatetimeIndex([pd.Timestamp("2024-01-04 12:00", tz="UTC")])}
    w = sg.event_windows(evs, times)
    # event at Jan 4 12:00 is first visible at the Jan 4 21:00 close (index 3)
    assert list(np.nonzero(w["ev:x:post1"].to_numpy())[0]) == [3]
    assert list(np.nonzero(w["ev:x:post3"].to_numpy())[0]) == [3, 4, 5]
    assert list(np.nonzero(w["ev:x:pre1"].to_numpy())[0]) == [2]


def test_planetary_day_ruler():
    t = pd.DatetimeIndex([pd.Timestamp("2024-06-08 16:00", tz="UTC")])   # Saturday noon in New York
    dr, hr = sg.planetary_rulers(t)
    assert dr[0] == "saturn"
    t2 = pd.DatetimeIndex([pd.Timestamp("2024-06-09 09:40", tz="UTC")])  # Sunday, first hour after sunrise
    dr2, hr2 = sg.planetary_rulers(t2)
    assert dr2[0] == "sun" and hr2[0] == "sun"


def test_welch_t_matches_scipy():
    from scipy import stats
    rng = np.random.default_rng(1)
    R = rng.normal(0, 0.01, (400, 3)).astype(np.float32)
    S = rng.random((400, 2)) < 0.3
    M = np.ones_like(R)
    tot = (M.sum(0), R.sum(0), (R * R).sum(0))
    t, *_ = st.tstats(S, R, M, R * R, tot)
    ref = stats.ttest_ind(R[S[:, 0], 1], R[~S[:, 0], 1], equal_var=False).statistic
    assert abs(t[0, 1] - ref) < 1e-3


def test_bh_threshold():
    p = np.array([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216])
    assert st.bh_threshold(p, 0.05) == 0.008


def test_strategy_series_costs():
    r = np.array([0.01, 0.02, -0.01, 0.0])
    s = np.array([True, True, False, False])
    x = st.strategy_series(r, s, 1.0, 0.001)
    assert np.isclose(x.sum(), 0.03 - 0.001)

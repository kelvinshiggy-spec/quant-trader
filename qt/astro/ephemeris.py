"""Free, offline ephemeris (PyEphem / VSOP87 + ELP lunar theory; no downloads, no paid data).

Geocentric apparent ecliptic longitudes of date (tropical zodiac), Moon distance / declination / ecliptic latitude,
mean lunar node, on an HOURLY UTC grid. Every astronomical quantity is a deterministic function of time and is
published years in advance, so using it at a bar's close is not look-ahead.
"""
from __future__ import annotations

import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

BODIES = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto"]
NY = ("40.7128", "-74.0060")


def _year_chunk(year: int) -> pd.DataFrame:
    import ephem
    idx = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="1h", inclusive="left", tz="UTC")
    objs = {b: getattr(ephem, b.capitalize())() for b in BODIES}
    out = {f"lon_{b}": np.empty(len(idx)) for b in BODIES}
    out["moon_dist_km"] = np.empty(len(idx))
    out["moon_dec"] = np.empty(len(idx))
    out["moon_lat"] = np.empty(len(idx))
    for i, t in enumerate(idx):
        d = ephem.Date(t.to_pydatetime().replace(tzinfo=None))
        for b, o in objs.items():
            o.compute(d, epoch=d)
            ec = ephem.Ecliptic(o, epoch=d)
            out[f"lon_{b}"][i] = math.degrees(ec.lon)
            if b == "moon":
                out["moon_lat"][i] = math.degrees(ec.lat)
                out["moon_dec"][i] = math.degrees(o.dec)
                out["moon_dist_km"][i] = o.earth_distance * 149597870.7
    df = pd.DataFrame(out, index=idx)
    jd = idx.to_julian_date().to_numpy()
    T = (jd - 2451545.0) / 36525.0
    df["lon_node"] = (125.04452 - 1934.136261 * T + 0.0020708 * T ** 2) % 360.0   # mean north node (Meeus 22)
    return df


def hourly_positions(cache: Path, y0: int = 1970, y1: int = 2027, workers: int = 4) -> pd.DataFrame:
    p = cache / f"ephem_hourly_{y0}_{y1}.parquet"
    if p.exists():
        return pd.read_parquet(p)
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_year_chunk, range(y0, y1 + 1)))
    df = pd.concat(parts).sort_index()
    for b in BODIES + ["node"]:
        lon = df[f"lon_{b}"].to_numpy()
        sp = np.r_[np.diff(lon), np.nan]
        sp = (sp + 180.0) % 360.0 - 180.0
        df[f"spd_{b}"] = sp * 24.0          # degrees per day
    df = df.ffill()
    cache.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p)
    return df


def sun_times_ny(dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Sunrise / sunset in New York (UTC) for each date, for planetary hours."""
    import ephem
    obs = ephem.Observer()
    obs.lat, obs.lon = NY
    obs.pressure = 0
    obs.horizon = "-0:34"
    sun = ephem.Sun()
    rise, sets = [], []
    for d in dates:
        obs.date = ephem.Date((d + pd.Timedelta(hours=5)).to_pydatetime().replace(tzinfo=None))
        rise.append(pd.Timestamp(obs.next_rising(sun).datetime(), tz="UTC"))
        sets.append(pd.Timestamp(obs.next_setting(sun).datetime(), tz="UTC"))
    return pd.DataFrame({"sunrise": rise, "sunset": sets}, index=dates)

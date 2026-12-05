"""Astronomical events and astrology states, sampled at bar close times.

Two kinds of signal:
* EVENTS (instants): lunar phases, perigee/apogee, supermoons, lunar declination extremes / equator crossings,
  approximate eclipses, equinoxes/solstices, sign ingresses, retrograde/direct stations, Bradley-style turning points.
  Each becomes window states `ev:<event>:post<k>` (event happened within the last k bars) and `ev:<event>:pre<k>`
  (event happens within the next k bars; known in advance from the ephemeris, so not look-ahead).
* STATES (conditions at the close): lunar phase octant, Moon/Sun sign and element, retrogrades, planet-pair aspects
  (0/60/90/120/180 within 3 degrees), Moon aspects, Moon north/south declination, void-of-course Moon, Bradley rising,
  planetary day/hour ruler (hourly bars only).
Definitions are fixed in PROTOCOL.md; thresholds are conventional astrology values, not fitted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .ephemeris import BODIES, sun_times_ny

SIGNS = ["aries", "taurus", "gemini", "cancer", "leo", "virgo", "libra", "scorpio", "sagittarius", "capricorn",
         "aquarius", "pisces"]
ELEMENTS = ["fire", "earth", "air", "water"]
ASPECTS = {"conj": 0, "sext": 60, "square": 90, "trine": 120, "opp": 180}
ORB = 3.0
PLANETS = ["sun", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto"]
RETRO = ["mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto"]
INGRESS = ["sun", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto"]
CHALDEAN = ["saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"]
DAY_RULER = {0: "moon", 1: "mars", 2: "mercury", 3: "jupiter", 4: "venus", 5: "saturn", 6: "sun"}  # pandas Mon=0
POST_K = (1, 3, 5)
PRE_K = (1, 3)
SUPERMOON_KM = 360_000.0
SOLAR_ECLIPSE_LAT = 1.45   # |Moon ecliptic latitude| at new moon (deg), incl. partial eclipses (approx.)
LUNAR_ECLIPSE_LAT = 1.55   # at full moon, incl. penumbral eclipses (approx.)


def _sep(a, b):
    return np.abs(((a - b + 180.0) % 360.0) - 180.0)


def _crossings(t: pd.DatetimeIndex, x: np.ndarray, level: float) -> pd.DatetimeIndex:
    """Times when angle x (deg, wrapping) crosses `level` going forward."""
    d = (x - level + 180.0) % 360.0 - 180.0
    m = (d[:-1] < 0) & (d[1:] >= 0) & (np.abs(d[1:] - d[:-1]) < 90)
    return t[1:][m]


def _local_ext(t, x, kind, w=24):
    s = pd.Series(x, index=t)
    r = s.rolling(2 * w + 1, center=True)
    ext = (s == (r.min() if kind == "min" else r.max()))
    return t[ext.to_numpy()]


def events(H: pd.DataFrame) -> dict[str, pd.DatetimeIndex]:
    t = H.index
    elong = (H["lon_moon"].to_numpy() - H["lon_sun"].to_numpy()) % 360.0
    ev = {}
    for name, lvl in (("new_moon", 0.0), ("first_quarter", 90.0), ("full_moon", 180.0), ("last_quarter", 270.0)):
        ev[name] = _crossings(t, elong, lvl)
    dist = H["moon_dist_km"].to_numpy()
    ev["perigee"] = _local_ext(t, dist, "min", 72)
    ev["apogee"] = _local_ext(t, dist, "max", 72)
    syz = ev["new_moon"].append(ev["full_moon"]).sort_values()
    ev["supermoon"] = syz[H.loc[syz, "moon_dist_km"].to_numpy() < SUPERMOON_KM]
    dec = H["moon_dec"].to_numpy()
    ev["moon_max_north_dec"] = _local_ext(t, dec, "max", 72)
    ev["moon_max_south_dec"] = _local_ext(t, dec, "min", 72)
    s = np.sign(dec)
    ev["moon_equator_cross"] = t[1:][s[1:] != s[:-1]]
    lat_new = np.abs(H.loc[ev["new_moon"], "moon_lat"].to_numpy())
    lat_full = np.abs(H.loc[ev["full_moon"], "moon_lat"].to_numpy())
    ev["solar_eclipse"] = ev["new_moon"][lat_new < SOLAR_ECLIPSE_LAT]
    ev["lunar_eclipse"] = ev["full_moon"][lat_full < LUNAR_ECLIPSE_LAT]
    sun = H["lon_sun"].to_numpy()
    ev["equinox_solstice"] = (_crossings(t, sun, 0).append(_crossings(t, sun, 90)).append(_crossings(t, sun, 180))
                              .append(_crossings(t, sun, 270)).sort_values())
    for b in INGRESS:
        sign = np.floor(H[f"lon_{b}"].to_numpy() / 30.0)
        ev[f"ingress_{b}"] = t[1:][sign[1:] != sign[:-1]]
    for b in RETRO:
        sp = H[f"spd_{b}"].to_numpy()
        ev[f"station_retro_{b}"] = t[1:][(sp[:-1] >= 0) & (sp[1:] < 0)]
        ev[f"station_direct_{b}"] = t[1:][(sp[:-1] < 0) & (sp[1:] >= 0)]
    B = bradley(H)
    ev["bradley_turn"] = (_local_ext(B.index, B.to_numpy(), "max", 10)
                          .append(_local_ext(B.index, B.to_numpy(), "min", 10)).sort_values())
    return {k: v.unique().sort_values() for k, v in ev.items()}


def bradley(H: pd.DataFrame) -> pd.Series:
    """Bradley-style siderograph, simplified (documented): daily at 21:00 UTC, aspect valences +conj(benefic)/-conj
    (malefic), +sextile, -square, +trine, -opposition, weight 10 at exact falling linearly to 0 at 15 deg orb.
    Long-term pairs (Jupiter..Pluto) x4, mid-term pairs (Mercury/Venus/Mars with each other and with Jupiter..Pluto)."""
    D = H[H.index.hour == 21]
    slow = ["jupiter", "saturn", "uranus", "neptune", "pluto"]
    fast = ["mercury", "venus", "mars"]
    val = {"sext": 1, "square": -1, "trine": 1, "opp": -1}
    total = np.zeros(len(D))

    def contrib(a, b):
        sep = _sep(D[f"lon_{a}"].to_numpy(), D[f"lon_{b}"].to_numpy())
        out = np.zeros(len(D))
        for asp, ang in ASPECTS.items():
            w = np.clip(1 - np.abs(sep - ang) / 15.0, 0, None) * 10
            if asp == "conj":
                v = 1 if ({a, b} & {"venus", "jupiter"} and not {a, b} & {"mars", "saturn"}) else (
                    -1 if ({a, b} & {"mars", "saturn"} and not {a, b} & {"venus", "jupiter"}) else 0)
            else:
                v = val[asp]
            out += v * w
        return out

    for i, a in enumerate(slow):
        for b in slow[i + 1:]:
            total += 4 * contrib(a, b)
    for i, a in enumerate(fast):
        for b in fast[i + 1:] + slow:
            total += contrib(a, b)
    return pd.Series(total, index=D.index)


def _sample(H: pd.DataFrame, times: pd.DatetimeIndex) -> pd.DataFrame:
    fl = times.floor("h")
    return H.reindex(fl)


def states_at(H: pd.DataFrame, times: pd.DatetimeIndex, hourly: bool = False, voc: pd.Series | None = None,
              brad: pd.Series | None = None) -> pd.DataFrame:
    X = _sample(H, times)
    out = {}
    elong = (X["lon_moon"].to_numpy() - X["lon_sun"].to_numpy()) % 360.0
    octant = np.floor(((elong + 22.5) % 360.0) / 45.0).astype(int)
    for k in range(8):
        out[f"st:phase_octant{k}"] = octant == k
    out["st:waxing"] = elong < 180.0
    ms = np.floor(X["lon_moon"].to_numpy() / 30.0).astype(int) % 12
    ss = np.floor(X["lon_sun"].to_numpy() / 30.0).astype(int) % 12
    for i, s in enumerate(SIGNS):
        out[f"st:moon_in_{s}"] = ms == i
        out[f"st:sun_in_{s}"] = ss == i
    for e, el in enumerate(ELEMENTS):
        out[f"st:moon_{el}"] = (ms % 4) == e
    for b in RETRO:
        out[f"st:retro_{b}"] = X[f"spd_{b}"].to_numpy() < 0
    for i, a in enumerate(PLANETS):
        for b in PLANETS[i + 1:]:
            sep = _sep(X[f"lon_{a}"].to_numpy(), X[f"lon_{b}"].to_numpy())
            for asp, ang in ASPECTS.items():
                out[f"st:{a}_{asp}_{b}"] = np.abs(sep - ang) <= ORB
    for b in PLANETS:
        sep = _sep(X["lon_moon"].to_numpy(), X[f"lon_{b}"].to_numpy())
        for asp, ang in ASPECTS.items():
            if b == "sun":
                continue   # Moon-Sun aspects = lunar phase, already covered
            out[f"st:moon_{asp}_{b}"] = np.abs(sep - ang) <= ORB
    out["st:moon_dec_north"] = X["moon_dec"].to_numpy() > 0
    if voc is not None:
        out["st:voc_moon"] = voc.reindex(times.floor("h")).fillna(False).to_numpy(bool)
    if brad is not None:
        b = brad.diff()
        out["st:bradley_rising"] = (b.reindex(times.floor("D") + pd.Timedelta(hours=21), method="ffill") > 0).to_numpy()
    if hourly:
        for r in CHALDEAN:
            out[f"st:pday_{r}"] = np.zeros(len(times), bool)
            out[f"st:phour_{r}"] = np.zeros(len(times), bool)
        dr, hr = planetary_rulers(times)
        for i in range(len(times)):
            out[f"st:pday_{dr[i]}"][i] = True
            out[f"st:phour_{hr[i]}"][i] = True
    df = pd.DataFrame(out, index=times)
    # astro states are undefined before the ephemeris grid (never happens 1970-2027)
    return df.fillna(False).astype(bool)


def planetary_rulers(times: pd.DatetimeIndex):
    """Traditional planetary day and hour rulers for New York (unequal hours from sunrise / sunset)."""
    days = pd.DatetimeIndex(sorted(set((times - pd.Timedelta(days=1)).normalize()) | set(times.normalize())
                                   | set((times + pd.Timedelta(days=1)).normalize())))
    st = sun_times_ny(days)
    rise = st["sunrise"].sort_values().to_numpy()
    sets = st["sunset"].sort_values().to_numpy()
    t = times.to_numpy()
    i = np.searchsorted(rise, t, side="right") - 1          # most recent sunrise
    r0 = rise[i]
    r1 = rise[i + 1]
    s0 = sets[np.searchsorted(sets, r0, side="right")]      # sunset after that sunrise
    r0i = pd.DatetimeIndex(r0)
    r0i = r0i.tz_localize("UTC") if r0i.tz is None else r0i
    wd = r0i.tz_convert("America/New_York").weekday
    dr = np.array([DAY_RULER[w] for w in wd])
    day = t < s0
    frac = np.where(day, (t - r0) / (s0 - r0), (t - s0) / (r1 - s0))
    hour_no = np.floor(frac * 12).astype(int).clip(0, 11) + np.where(day, 0, 12)
    start = np.array([CHALDEAN.index(x) for x in dr])
    hr = np.array(CHALDEAN)[(start + hour_no) % 7]
    return dr, hr


def voc_moon(H: pd.DataFrame) -> pd.Series:
    """Void-of-course Moon: from the Moon's last exact Ptolemaic aspect to Sun..Saturn until it changes sign."""
    t = H.index
    moon = H["lon_moon"].to_numpy()
    asp_hours = np.zeros(len(t), bool)
    for b in ["sun", "mercury", "venus", "mars", "jupiter", "saturn"]:
        other = H[f"lon_{b}"].to_numpy()
        for ang in ASPECTS.values():
            for sgn in ((1, -1) if ang not in (0, 180) else (1,)):
                d = ((moon - other - sgn * ang + 180.0) % 360.0) - 180.0
                asp_hours[1:] |= (d[:-1] < 0) & (d[1:] >= 0) & (np.abs(d[1:] - d[:-1]) < 90)
    sign = np.floor(moon / 30.0)
    ing = np.r_[0, np.nonzero(sign[1:] != sign[:-1])[0] + 1, len(t)]
    voc = np.zeros(len(t), bool)
    for a, b in zip(ing[:-1], ing[1:]):
        hits = np.nonzero(asp_hours[a:b])[0]
        start = a + hits[-1] if len(hits) else a
        voc[start:b] = True
    return pd.Series(voc, index=t)


def event_windows(evs: dict[str, pd.DatetimeIndex], times: pd.DatetimeIndex) -> pd.DataFrame:
    """For bars closing at `times` (sorted): post<k> = event in (close[t-k], close[t]]; pre<k> = event in
    (close[t], close[t+k]]."""
    tv = times.to_numpy()
    n = len(times)
    out = {}
    for name, e in evs.items():
        e = e[(e > times[0] - pd.Timedelta(days=60)) & (e < times[-1] + pd.Timedelta(days=60))]
        idx = np.searchsorted(tv, e.to_numpy(), side="left")   # first bar whose close >= event
        idx = idx[(idx >= 0) & (idx < n)]
        mark = np.zeros(n + 8, int)
        for k in POST_K:
            m = np.zeros(n, bool)
            for j in range(k):
                ii = idx + j
                m[ii[ii < n]] = True
            out[f"ev:{name}:post{k}"] = m
        for k in PRE_K:
            m = np.zeros(n, bool)
            for j in range(1, k + 1):
                ii = idx - j
                m[ii[ii >= 0]] = True
            out[f"ev:{name}:pre{k}"] = m
        del mark
    return pd.DataFrame(out, index=times)


def all_signals(H, evs, voc, brad, times, hourly=False) -> pd.DataFrame:
    return pd.concat([states_at(H, times, hourly, voc, brad), event_windows(evs, times)], axis=1)

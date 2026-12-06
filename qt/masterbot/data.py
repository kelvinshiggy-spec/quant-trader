"""Session matrices for the master-bot engine.

rth(sym): US regular session 09:30-16:00 ET, 1-minute bars (Alpaca SIP, split-adjusted), plus pre-market levels.
session(df, tz, start, minutes, bar): any session in any time zone (DST-aware via zoneinfo), e.g. London 08:00
for 510 minutes; bars resampled to `bar` minutes. prev_ref for a 24-hour market is the same session's close on
the previous day (a session-to-session move, NOT an exchange gap).

Every feature used by a rule is known before the bar it is used on: daily features are shifted one session,
band sigma uses the prior 14 sessions only, relative volume compares with prior sessions at the same bar."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path('data/ict/min1')
LOOKBACK = 14
_C: dict = {}


def _sigma(c, o0, lookback=LOOKBACK):
    n, L = c.shape
    sig = np.full((n, L), np.nan)
    mv = np.abs(c / o0[:, None] - 1)
    cs = np.cumsum(np.nan_to_num(mv), 0)
    for i in range(lookback, n):
        sig[i] = (cs[i - 1] - (cs[i - lookback - 1] if i - lookback - 1 >= 0 else 0)) / lookback
    return sig


def _pivot(b, L, key='date'):
    P = {k: b.pivot_table(index=key, columns='m', values=k, aggfunc='first' if k == 'o' else
                          ('max' if k == 'h' else ('min' if k == 'l' else ('last' if k == 'c' else 'sum'))))
         .reindex(columns=range(L)) for k in ('o', 'h', 'l', 'c', 'v')}
    have = P['c'].notna().sum(1).to_numpy()
    last_gap = P['c'].notna().to_numpy()[:, ::-1].argmax(1)     # bars between the last print and the session end
    P['c'] = P['c'].ffill(axis=1).bfill(axis=1)
    for k in ('o', 'h', 'l'):
        P[k] = P[k].fillna(P['c'])
    P['v'] = P['v'].fillna(0)
    days = np.array(P['c'].index)
    M = {k: v.to_numpy(np.float64) for k, v in P.items()}
    M['tp'] = (M['h'] + M['l'] + M['c']) / 3
    return days, M, have, last_gap


def _daily_feats(M, days):
    n = len(days)
    o0 = M['o'][:, 0]; cl = M['c'][:, -1]; hi = M['h'].max(1); lo = M['l'].min(1)
    pc = np.r_[np.nan, cl[:-1]]
    tr = np.maximum(hi - lo, np.maximum(np.abs(hi - pc), np.abs(lo - pc)))
    atr = pd.Series(tr).rolling(14).mean().shift(1).to_numpy()          # known before the session
    sma20 = pd.Series(cl).rolling(20).mean().shift(1).to_numpy()
    sma50 = pd.Series(cl).rolling(50).mean().shift(1).to_numpy()
    ret = pd.Series(cl).pct_change()
    rv20 = ret.rolling(20).std().shift(1)
    rvpct = rv20.rolling(252, min_periods=120).rank(pct=True).to_numpy()
    er = (pd.Series(cl).diff(20).abs() / pd.Series(cl).diff().abs().rolling(20).sum()).shift(1).to_numpy()
    pdh = np.r_[np.nan, hi[:-1]]; pdl = np.r_[np.nan, lo[:-1]]
    rng = (hi - lo) / cl
    rng_avg = pd.Series(rng).rolling(20).mean().shift(1).to_numpy()
    prev_rng_ratio = np.r_[np.nan, (rng / rng_avg)[:-1]]
    # prior day reversal: closed in the opposite third of its range vs its open direction
    body = np.r_[np.nan, (cl - o0)[:-1]]
    pos_in_rng = np.r_[np.nan, ((cl - lo) / np.maximum(hi - lo, 1e-12))[:-1]]
    inside = np.r_[np.nan, ((hi <= np.r_[np.nan, hi[:-1]]) & (lo >= np.r_[np.nan, lo[:-1]]))[:-1].astype(float)]
    return dict(atr=atr, sma20=sma20, sma50=sma50, rvpct=rvpct, er=er, pdh=pdh, pdl=pdl,
                prev_rng_ratio=prev_rng_ratio, prev_body=body, prev_pos=pos_in_rng, prev_inside=inside)


def rth(sym: str, df: pd.DataFrame | None = None) -> dict:
    """df: optional long 1-minute frame (t UTC, o h l c v) instead of the cached parquet (live / forward use)."""
    cached = df is None
    if cached and ('rth', sym) in _C:
        return _C[('rth', sym)]
    if cached:
        df = pd.read_parquet(ROOT / f'{sym}.parquet', columns=['t', 'o', 'h', 'l', 'c', 'v'])
    df = df[['t', 'o', 'h', 'l', 'c', 'v']]
    et = df['t'].dt.tz_convert('America/New_York')
    mm = et.dt.hour * 60 + et.dt.minute
    b = df.assign(date=et.dt.date, m=mm - 570)
    pre = b[(mm >= 240) & (mm < 570)].groupby('date').agg(onh=('h', 'max'), onl=('l', 'min'), onv=('v', 'sum'))
    b = b[(b['m'] >= 0) & (b['m'] < 390)]
    days, M, have, last_gap = _pivot(b, 390)
    # the frozen champion's definition (qt/propsys/sim.load): a session is 'full' when it has a print within the last
    # 5 minutes. Half-days with stray late prints pass this test (14 sessions 2016-2026); kept for exact reproduction.
    full = (389 - last_gap) >= 385
    sig = _sigma(M['c'], M['o'][:, 0])
    pc = np.r_[np.nan, M['c'][:-1, -1]]
    D = dict(sym=sym, kind='rth', days=days, bar_min=1, sig=sig, prev_ref=pc, full=full, **M)
    D.update(_daily_feats(M, days))
    pre = pre.reindex(days)
    D['onh'] = pre['onh'].to_numpy(); D['onl'] = pre['onl'].to_numpy()
    D['ok'] = full & ~np.isnan(sig[:, 0]) & ~np.isnan(pc)
    D['dates'] = pd.to_datetime(pd.Series(days)).to_numpy()
    if cached:
        _C[('rth', sym)] = D
    return D


def session(df: pd.DataFrame, tz: str, start: str, minutes: int, bar: int = 5, name: str = '', weekdays_only=True,
            min_cover: float = 0.8) -> dict:
    """df: t (UTC) o h l c v at 1- or 5-minute resolution, continuous market. Session anchored at local `start`."""
    lt = df['t'].dt.tz_convert(tz)
    hh, mi = map(int, start.split(':'))
    smin = hh * 60 + mi
    lm = lt.dt.hour * 60 + lt.dt.minute
    off = (lm - smin) % 1440
    sdate = (lt - pd.to_timedelta(off, unit='m')).dt.date      # local date on which the session started
    b = df.assign(date=sdate, m=(off // bar).astype(int))
    b = b[off < minutes]
    L = minutes // bar
    days, M, have, _ = _pivot(b, L)
    # weekday of the trading day the session belongs to (a session crossing midnight, e.g. CME 18:00 -> 16:10,
    # belongs to the next calendar day: Sunday 18:00 opens Monday's session)
    wd = ((pd.to_datetime(pd.Series(days)) + pd.Timedelta(days=1 if smin + minutes > 1440 else 0)).dt.weekday).to_numpy()
    keep = (have >= min_cover * L) & ((wd < 5) if weekdays_only else True)
    days = days[keep]; M = {k: v[keep] for k, v in M.items()}
    sig = _sigma(M['c'], M['o'][:, 0])
    pc = np.r_[np.nan, M['c'][:-1, -1]]                     # same session, previous day (session-to-session)
    D = dict(sym=name, kind='session', tz=tz, start=start, minutes=minutes, days=days, bar_min=bar, sig=sig,
             prev_ref=pc, full=np.ones(len(days), bool), **M)
    D.update(_daily_feats(M, days))
    D['onh'] = np.full(len(days), np.nan); D['onl'] = np.full(len(days), np.nan)
    D['ok'] = ~np.isnan(sig[:, 0]) & ~np.isnan(pc)
    D['dates'] = pd.to_datetime(pd.Series(days)).to_numpy()
    return D


def rvol_matrix(D, lookback=14, thr=1.0):
    """Cumulative session volume to bar t vs the mean of the prior `lookback` sessions at the same bar > thr."""
    cv = np.cumsum(D['v'], 1)
    n = cv.shape[0]
    out = np.zeros(cv.shape, np.bool_)
    cs = np.cumsum(cv, 0)
    for i in range(lookback, n):
        avg = (cs[i - 1] - (cs[i - lookback - 1] if i - lookback - 1 >= 0 else 0)) / lookback
        out[i] = cv[i] > thr * np.maximum(avg, 1e-9)
    return out


def orb_features(D, m: int) -> np.ndarray:
    """(n, 7) features known at the end of an m-bar opening range (see engine.orb_kernel)."""
    o, h, l, c, v = D['o'], D['h'], D['l'], D['c'], D['v']
    n = len(o)
    F = np.zeros((n, 7))
    gap = o[:, 0] / D['prev_ref'] - 1
    F[:, 0] = np.sign(np.nan_to_num(gap))
    F[:, 1] = np.sign(c[:, m - 1] - o[:, 0])
    w = (h[:, :m].max(1) - l[:, :m].min(1)) / o[:, 0]
    med = pd.Series(w).rolling(20).median().shift(1).to_numpy()
    F[:, 2] = (w < 0.75 * med).astype(float)
    orv = v[:, :m].sum(1)
    avgv = pd.Series(orv).rolling(20).mean().shift(1).to_numpy()
    F[:, 3] = (orv > 1.2 * avgv).astype(float)
    orh, orl = h[:, :m].max(1), l[:, :m].min(1)
    # PDH/PDL: long-ok if the range has already cleared the prior-day high... coded as: +1 long only (OR high above
    # PDH), -1 short only (OR low below PDL), 2 both, 0 neither
    for j, (H, Lw) in ((4, (D['pdh'], D['pdl'])), (5, (D['onh'], D['onl']))):
        lo_ok = np.nan_to_num(orh > H) if True else 0
        sh_ok = np.nan_to_num(orl < Lw)
        F[:, j] = np.where(lo_ok & sh_ok, 2, np.where(lo_ok, 1, np.where(sh_ok, -1, 0)))
    F[:, 6] = np.sign(np.nan_to_num(D['prev_ref'] - D['sma20']))
    return F


def econ_flags(days) -> dict:
    cal = json.loads(Path('qt/core/config/econ_calendar.json').read_text())
    ds = pd.to_datetime(pd.Series(days)).dt.strftime('%Y-%m-%d')
    return dict(fomc=ds.isin(cal['FOMC']).to_numpy(), cpi=ds.isin(cal['CPI']).to_numpy(), nfp=ds.isin(cal['NFP']).to_numpy())

"""Market regime engine (spec section 7). Labels only from information available before the decision they gate:
daily labels use the prior sessions (known at the open); 'opening momentum' uses the first 30 minutes and is only
available from 10:00 ET (the champion's first decision). Pure functions: used by research and by the live bot.

Labels
  trend:  bull (prior close > SMA20 > SMA50), bear (prior close < SMA20 < SMA50), sideways otherwise
  ranging/trending: 20-day efficiency ratio < 0.30 / >= 0.30
  vol:    low / mid / high tercile of 20-day realised volatility within its past year
  gap:    |open / prior close - 1|: small < 0.25%, medium < 1%, large >= 1%; gap_dir +1/-1
  consolidation: prior day an inside day or its range < 0.7 x its 20-day average
  breakout_day:  prior day range > 1.5 x average (range expansion)
  reversal_day:  prior day made a higher high and closed in its bottom third, or a lower low and closed in its top third
  abnormal: |gap| >= 2% or prior range > 2.5 x average (stand aside candidate; risk control, not alpha)
  event:  FOMC / CPI / NFP day (official calendars in qt/core/config/econ_calendar.json)
  opening_momentum: strong if |first-30-minute move| > the noise band at 10:00 (sigma), direction +1/-1"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data as MD


def day_labels(D: dict) -> pd.DataFrame:
    n = len(D['days'])
    pc = D['prev_ref']
    gap = D['o'][:, 0] / pc - 1
    trend = np.where((pc > D['sma20']) & (D['sma20'] > D['sma50']), 'bull',
                     np.where((pc < D['sma20']) & (D['sma20'] < D['sma50']), 'bear', 'sideways'))
    er = D['er']
    vol = np.where(D['rvpct'] < 1 / 3, 'low', np.where(D['rvpct'] > 2 / 3, 'high', 'mid'))
    vol = np.where(np.isnan(D['rvpct']), 'unknown', vol)
    ag = np.abs(gap)
    gapb = np.where(ag < 0.0025, 'small', np.where(ag < 0.01, 'medium', 'large'))
    rr = D['prev_rng_ratio']
    cons = (D['prev_inside'] == 1) | (rr < 0.7)
    brk = rr > 1.5
    hi, lo = D['h'].max(1), D['l'].min(1)
    up_fail = (hi > np.r_[np.nan, hi[:-1]]) & (D['prev_pos'] if False else ((D['c'][:, -1] - lo) / np.maximum(hi - lo, 1e-12)) < 1 / 3)
    dn_fail = (lo < np.r_[np.nan, lo[:-1]]) & (((D['c'][:, -1] - lo) / np.maximum(hi - lo, 1e-12)) > 2 / 3)
    rev = np.r_[False, (up_fail | dn_fail)[:-1]]          # prior day: new high then closed in its bottom third, or v.v.
    abn = (ag >= 0.02) | (rr > 2.5)
    ev = MD.econ_flags(D['days'])
    L = D['o'].shape[1]
    k = min(30 // max(D['bar_min'], 1), L - 1) - 1
    om = D['c'][:, k] / D['o'][:, 0] - 1
    strong = np.abs(om) > D['sig'][:, k]
    return pd.DataFrame(dict(date=pd.to_datetime(pd.Series(D['days'])).values, trend=trend,
                             structure=np.where(er >= 0.30, 'trending', np.where(np.isnan(er), 'unknown', 'ranging')),
                             vol=vol, gap=gapb, gap_dir=np.sign(np.nan_to_num(gap)).astype(int),
                             consolidation=cons, breakout_day=brk, reversal_day=rev, abnormal=abn,
                             fomc=ev['fomc'], cpi=ev['cpi'], nfp=ev['nfp'], event=ev['fomc'] | ev['cpi'] | ev['nfp'],
                             open_mom=np.where(strong, 'strong', 'weak'), open_dir=np.sign(om).astype(int)))


def label_now(prev_closes: np.ndarray, prev_highs: np.ndarray, prev_lows: np.ndarray, prev_opens: np.ndarray,
              today_open: float, events: set[str] | None = None) -> dict:
    """Live version for the bot: same rules from daily history (oldest first, >= 60 sessions)."""
    c = pd.Series(prev_closes, dtype=float); h = pd.Series(prev_highs, dtype=float); l = pd.Series(prev_lows, dtype=float)
    o = pd.Series(prev_opens, dtype=float)
    sma20, sma50 = c.tail(20).mean(), c.tail(50).mean()
    pc = float(c.iloc[-1])
    trend = 'bull' if pc > sma20 > sma50 else ('bear' if pc < sma20 < sma50 else 'sideways')
    er = abs(c.iloc[-1] - c.iloc[-21]) / c.diff().abs().tail(20).sum() if len(c) > 21 else np.nan
    ret = c.pct_change()
    rv = ret.rolling(20).std()
    pct = float((rv.tail(252).iloc[:-1] < rv.iloc[-1]).mean()) if rv.notna().sum() > 120 else np.nan
    rng = (h - l) / c
    ratio = float(rng.iloc[-1] / rng.iloc[-21:-1].mean()) if len(rng) > 21 else np.nan
    gap = today_open / pc - 1
    events = events or set()
    return dict(trend=trend, structure='trending' if er >= 0.30 else 'ranging',
                vol='low' if pct < 1 / 3 else ('high' if pct > 2 / 3 else 'mid'),
                gap='small' if abs(gap) < 0.0025 else ('medium' if abs(gap) < 0.01 else 'large'),
                gap_dir=int(np.sign(gap)), abnormal=bool(abs(gap) >= 0.02 or ratio > 2.5),
                consolidation=bool(ratio < 0.7 or (h.iloc[-1] <= h.iloc[-2] and l.iloc[-1] >= l.iloc[-2])),
                breakout_day=bool(ratio > 1.5),
                reversal_day=bool((h.iloc[-1] > h.iloc[-2] and (c.iloc[-1] - l.iloc[-1]) / max(h.iloc[-1] - l.iloc[-1], 1e-12) < 1 / 3) or
                                  (l.iloc[-1] < l.iloc[-2] and (c.iloc[-1] - l.iloc[-1]) / max(h.iloc[-1] - l.iloc[-1], 1e-12) > 2 / 3)),
                event=sorted(events), efficiency=round(float(er), 3) if np.isfinite(er) else None,
                vol_pct=round(pct, 3) if np.isfinite(pct) else None)

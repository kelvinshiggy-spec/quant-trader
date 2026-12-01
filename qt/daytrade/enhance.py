"""Shared trade-qualification + regime engine for the two existing strategies (CRT+FVG, ORB+retest).

Protocol (written 2026-12-01 ~23:45 UTC, before any enhanced result was seen):
  Base variants (chosen on DEV earlier): ORB = or 15m / stop mid / 2R ; CRT = 60m/5m / 2R ; also CRT 15m/1m/2R (more
  trades). Periods: SELECT = 2024, CONFIRM = 2025, FINAL = 2026 (untouched; nothing is chosen on it).
  * Filters are direction-aligned booleans computed only from data up to the decision minute.
    A filter is KEPT only if it improves mean net return per trade AND profit factor vs. the unfiltered base in BOTH
    2024 and 2025, and keeps >= 25% of the trades. Everything else is removed.
  * Exit / entry alternatives (vol stops, limit entries with missed fills) follow the same keep rule.
  * Setup score = logistic regression on all features, fit on 2024, threshold (top 50% / 30% / 15%) chosen on 2025.
  * Goal from Kelvin: PF >= 1.3 after costs on unseen 2026 data, positive expectancy, controlled drawdown.

Features at the decision minute s (d = trade direction, +1 long / -1 short):
  rvol      cumulative volume to s / mean cumulative volume to s over the prior 14 sessions
  mom15     d * (close[s] - close[s-15]) / ATR
  dayfollow d * (close[s] - open) / ATR
  vwap      d * (close[s] - VWAP[s]) / ATR
  struct    d * (close[s] - prior close) / ATR
  sweep     1 if the opposite side's liquidity (prior-day low for longs / high for shorts) was taken today and reclaimed
  press     volume-weighted close-location value over the last 15 minutes, times d (buying/selling pressure)
  spy_mom   d * (SPY close[s] - SPY open) / SPY ATR    (market regime: direction)
  volreg    SPY prior-day ATR% / its 100-day median    (market regime: volatility)
  orexp     symbol's first-15-min range / ATR          (day type: range expansion)
  cost_R    round-trip cost / stop distance
"""
from __future__ import annotations
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.crt_orb import ROOT, EOD, agg, manage, half_spread_bps

COLS = ['o', 'h', 'l', 'c', 'v']


MIN1 = os.environ.get('QT_MIN1_DIR', 'min1')


def load_days_v(sym):
    df = pd.read_parquet(ROOT / MIN1 / f'{sym}.parquet')
    et = df['t'].dt.tz_convert('America/New_York')
    df['date'] = et.dt.date
    df['m'] = (et.dt.hour * 60 + et.dt.minute - 570).astype(int)
    df = df[(df['m'] >= 0) & (df['m'] < 390)]
    days = []
    for d, g in df.groupby('date'):
        if len(g) < 300:
            continue
        idx = g['m'].to_numpy()
        A = np.full((390, 5), np.nan)
        A[idx] = g[COLS].to_numpy(float)
        last = idx.max()
        A = A[:last + 1]
        v = np.nan_to_num(A[:, 4])
        A = pd.DataFrame(A[:, :4]).ffill().bfill().to_numpy().copy()
        miss = np.setdiff1d(np.arange(last + 1), idx)
        if len(miss):
            A[miss, 0] = A[miss, 1] = A[miss, 2] = A[miss, 3]
        days.append((d, A, v))
    D = pd.DataFrame([(d, A[:, 1].max(), A[:, 2].min(), A[-1, 3]) for d, A, v in days], columns=['d', 'h', 'l', 'c'])
    pc = D['c'].shift(1)
    tr = np.maximum(D['h'] - D['l'], np.maximum((D['h'] - pc).abs(), (D['l'] - pc).abs()))
    atr = tr.rolling(14, min_periods=14).mean().shift(1).to_numpy()
    cv = np.full((len(days), 390), np.nan)
    for i, (d, A, v) in enumerate(days):
        cv[i, :len(v)] = np.cumsum(v)
    cvm = pd.DataFrame(cv).rolling(14, min_periods=10).mean().shift(1).to_numpy()
    out = []
    for i, (d, A, v) in enumerate(days):
        if not np.isfinite(atr[i]) or i == 0:
            continue
        out.append(dict(date=d, A=A, v=v, atr=atr[i], cv=cv[i], cvm=cvm[i], pc=D['c'][i - 1], ph=D['h'][i - 1],
                        pl=D['l'][i - 1], atrp=atr[i] / D['c'][i - 1]))
    return out


# ---------------------------------------------------------------- strategies with entry/exit options
def stops_targets(d, px, stop, atr, ex):
    """exit modes: base (structural stop, 2R) | floor (stop distance >= 0.15 ATR, 2R) | vol (0.25 ATR stop, 0.5 ATR tgt)."""
    if ex == 'floor' and d * (px - stop) < 0.15 * atr:
        stop = px - d * 0.15 * atr
    if ex == 'vol':
        stop = px - d * 0.25 * atr
        return stop, px + d * 0.5 * atr
    return stop, px + d * 2 * abs(px - stop)


def orb_day(day, ex='base', entry='market'):
    A, atr = day['A'], day['atr']
    N = 15
    orh, orl = A[:N, 1].max(), A[:N, 2].min()
    mid = (orh + orl) / 2
    fo, fh, fl, fc, fend = agg(A, 5)
    d, bi = 0, None
    for k in range(N // 5, len(fc)):
        if fend[k] >= 120:
            break
        if fc[k] > orh:
            d, bi = 1, k; break
        if fc[k] < orl:
            d, bi = -1, k; break
    if not d:
        return []
    lvl = orh if d == 1 else orl
    tol = 0.05 * atr
    for k in range(bi + 1, min(bi + 13, len(fc))):
        if (d == 1 and fc[k] <= orh) or (d == -1 and fc[k] >= orl):
            return []
        touched = fl[k] <= lvl + tol if d == 1 else fh[k] >= lvl - tol
        if not touched:
            continue
        s = fend[k]
        if s + 1 > 330:
            return []
        if entry == 'market':
            j, px = s + 1, A[s + 1, 0]
        else:   # limit at the broken level, live 15 minutes; missed fill = no trade
            j = None
            for jj in range(s + 1, min(s + 16, len(A))):
                if (d == 1 and A[jj, 2] < lvl) or (d == -1 and A[jj, 1] > lvl):
                    j, px = jj, (min(lvl, A[jj, 0]) if d == 1 else max(lvl, A[jj, 0])); break
            if j is None:
                return [('miss', s)]
        stop = mid
        if d * (px - stop) < 0.1 * atr:
            stop = px - d * 0.1 * atr
        stop, tgt = stops_targets(d, px, stop, atr, ex)
        if d * (px - stop) <= 0:
            return []
        xp, xj = manage(A, j, d, px, stop, tgt)
        return [(d, px, xp, abs(px - stop) / px, j, xj, s)]
    return []


def crt_day(day, H=60, L=5, ex='base', entry='edge'):
    A, atr = day['A'], day['atr']
    ho, hh, hl, hc, hend = agg(A, H)
    lo, lh, ll, lc, lend = agg(A, L)
    o = A[:, 0]
    out, busy_until = [], -1
    for k in range(1, len(hh) - 1):
        b_start, b_end = k * H, hend[k]
        if b_end >= 330 or b_end < busy_until:
            continue
        ah, al = hh[k - 1], hl[k - 1]
        if hh[k] > ah and al < hc[k] < ah:
            d, stop0 = -1, hh[k]
        elif hl[k] < al and al < hc[k] < ah:
            d, stop0 = 1, hl[k]
        else:
            continue
        fvg = None
        for z in range(2, len(lh)):
            x = z - 2
            if lend[z] <= b_end:
                continue
            if lend[z] > b_end + H or x * L < b_start:
                break
            if d == -1 and ll[x] > lh[z]:
                fvg = (lh[z], ll[x], lend[z]); break
            if d == 1 and lh[x] < ll[z]:
                fvg = (ll[z], lh[x], lend[z]); break
        if fvg is None:
            continue
        near, far, s = fvg
        lim = near if entry == 'edge' else (near + far) / 2     # 'ce' = consequent encroachment (FVG midpoint)
        if (d == -1 and lim >= stop0) or (d == 1 and lim <= stop0):
            continue
        stop, tgt = stops_targets(d, lim, stop0, atr, ex)
        fill = None
        for j in range(s + 1, min(b_end + 2 * H, 330) + 1):
            if d == -1:
                if A[j, 2] <= tgt:
                    break
                if A[j, 1] > lim:
                    fill = (max(lim, o[j]), j); break
            else:
                if A[j, 1] >= tgt:
                    break
                if A[j, 2] < lim:
                    fill = (min(lim, o[j]), j); break
        if fill is None:
            out.append(('miss', s))
            continue
        px, j = fill
        if d * (px - stop) <= 0:
            continue
        xp, xj = manage(A, j, d, px, stop, tgt)
        out.append((d, px, xp, abs(px - stop) / px, j, xj, s))
        busy_until = xj
    return out


def gapfade_day(day, gap=0.03):
    """Existing textbook Gap Fade (qt/daytrade/setups.py, unchanged rules): |gap| >= 3%, first 30-min candle closes
    against the gap, enter on a close beyond the 30-min range in the fade direction, stop = other side of the range,
    target = prior close, else EOD. Market entry at the next minute's open."""
    from qt.daytrade.setups import signals, _run
    A, v = day['A'], day['v']
    o, h, l, c = (A[:, k].copy() for k in range(4))
    tp = (h + l + c) / 3
    vwap = np.cumsum(tp * v) / np.maximum(np.cumsum(v), 1)
    mins = np.arange(len(A))
    pk = {'prev_atr14': day['atr'], 'gap': o[0] / day['pc'] - 1, 'prev_c': day['pc']}
    out = []
    for i_sig, d, stop, tgt, trail in signals('gap_fade', mins, o, h, l, c, vwap, pk, {'gap': gap}):
        r = _run(o, h, l, c, vwap, i_sig, d, stop, 0.0, tgt, trail, day['atr'])
        if r is None:
            continue
        entry, ex, ei, xi, epx = r
        out.append((d, epx, ex, abs(epx - stop) / epx, ei, xi, i_sig))
    return out


CONFIGS = {   # name -> (strategy fn, kwargs)
    'GAPFADE': (gapfade_day, {}),
    'ORB': (orb_day, {}),
    'ORB|exit=floor': (orb_day, {'ex': 'floor'}),
    'ORB|exit=vol': (orb_day, {'ex': 'vol'}),
    'ORB|entry=limit': (orb_day, {'entry': 'limit'}),
    'CRT60': (crt_day, {}),
    'CRT60|exit=floor': (crt_day, {'ex': 'floor'}),
    'CRT60|exit=vol': (crt_day, {'ex': 'vol'}),
    'CRT60|entry=ce': (crt_day, {'entry': 'ce'}),
    'CRT15': (crt_day, {'H': 15, 'L': 1}),
    'CRT15|exit=floor': (crt_day, {'H': 15, 'L': 1, 'ex': 'floor'}),
    'CRT15|exit=vol': (crt_day, {'H': 15, 'L': 1, 'ex': 'vol'}),
    'CRT15|entry=ce': (crt_day, {'H': 15, 'L': 1, 'entry': 'ce'}),
}


# ---------------------------------------------------------------- features
def features(day, s, d, spy):
    A, v, atr = day['A'], day['v'], day['atr']
    o, h, l, c = A[:, 0], A[:, 1], A[:, 2], A[:, 3]
    tp = (h + l + c) / 3
    cvs = np.cumsum(v[:s + 1])
    vwap = np.sum(tp[:s + 1] * v[:s + 1]) / max(cvs[-1], 1)
    lo15 = max(0, s - 14)
    rng = np.maximum(h[lo15:s + 1] - l[lo15:s + 1], 1e-9)
    clv = (2 * c[lo15:s + 1] - h[lo15:s + 1] - l[lo15:s + 1]) / rng
    vv = v[lo15:s + 1]
    press = float(np.sum(clv * vv) / max(vv.sum(), 1)) * d
    lows, highs = l[:s + 1].min(), h[:s + 1].max()
    if d == 1:
        sweep = float(lows < day['pl'] and c[s] > day['pl'])
    else:
        sweep = float(highs > day['ph'] and c[s] < day['ph'])
    f = dict(rvol=day['cv'][s] / day['cvm'][s] if np.isfinite(day['cvm'][s]) and day['cvm'][s] > 0 else np.nan,
             mom15=d * (c[s] - c[max(0, s - 15)]) / atr, dayfollow=d * (c[s] - o[0]) / atr,
             vwap=d * (c[s] - vwap) / atr, struct=d * (c[s] - day['pc']) / atr, sweep=sweep, press=press,
             orexp=(h[:15].max() - l[:15].min()) / atr, minute=s)
    if spy is not None and s < len(spy['A']):
        SA = spy['A']
        f['spy_mom'] = d * (SA[s, 3] - SA[0, 0]) / spy['atr']
        f['volreg'] = spy['volreg']
    else:
        f['spy_mom'] = np.nan; f['volreg'] = np.nan
    return f


_SPY = {}


def spy_days():
    if not _SPY:
        days = load_days_v('SPY')
        ap = pd.Series([x['atrp'] for x in days])
        med = ap.rolling(100, min_periods=50).median().shift(1)
        for x, m in zip(days, med):
            x['volreg'] = x['atrp'] / m if np.isfinite(m) else np.nan
            _SPY[x['date']] = x
    return _SPY


def run_symbol(sym):
    spy = spy_days()
    days = load_days_v(sym)
    cb = (half_spread_bps(sym) + 2.0) / 1e4
    rows = []
    for day in days:
        sd = spy.get(day['date'])
        for name, (fn, kw) in CONFIGS.items():
            for t in fn(day, **kw):
                if t[0] == 'miss':
                    rows.append(dict(config=name, symbol=sym, date=day['date'], missed=True)); continue
                d, px, xp, risk, j, xj, s = t
                gross = d * (xp - px) / px
                net = gross - 2 * cb - 0.3e-4
                r = dict(config=name, symbol=sym, date=day['date'], missed=False, side=d, price=px, gross=gross,
                         net=net, net2x=net - 2 * cb - 0.3e-4, risk=risk, entry_m=j, exit_m=xj,
                         cost_R=(2 * cb + 0.3e-4) / risk)
                r.update(features(day, s, d, sd))
                rows.append(r)
    return pd.DataFrame(rows)


if __name__ == '__main__':
    syms = sys.argv[1:] or sorted(p.stem for p in (ROOT / 'min1').glob('*.parquet'))
    with ProcessPoolExecutor(4) as ex:
        T = pd.concat(list(ex.map(run_symbol, syms)), ignore_index=True)
    T.to_parquet(ROOT / 'enh_trades.parquet')
    print(T.groupby('config').agg(n=('missed', 'size'), missed=('missed', 'mean'), net=('net', lambda x: x.mean() * 1e4)))

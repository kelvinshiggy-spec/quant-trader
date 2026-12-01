"""CRT + Fair Value Gap and Opening Range Breakout + retest, on 1-minute SIP bars of a fixed liquid universe.

Protocol (written 2026-12-01 ~23:00 UTC, before any result of these two strategies was seen):
  DEV  = 2024-01-02 .. 2025-12-31  (variant ranking only)
  TEST = 2026-01-02 .. 2026-11-30  (untouched out-of-sample; no parameter is chosen on it)
  Small textbook grid, fixed now. Holm correction over all variants of both strategies.
  Pass (same bar as the Dec 1 day-trading protocol): DEV >= 200 trades, mean net > 0 at 1x AND 2x costs,
  PF >= 1.10, >= 60% of DEV quarters positive, Holm p <= 0.05; TEST mean net > 0 and PF >= 1.10.

Execution realism
  * Signals use completed bars only. Market entries fill at the next 1-minute open.
  * Limit entries (FVG retrace) fill only if price trades THROUGH the limit (touch is not a fill);
    if the bar opens beyond the limit the fill is at the open. If the fill bar also reaches the stop -> stopped.
  * Stop before target on the same bar; stop fills at the worse of stop and bar open. EOD exit 15:55 close.
  * Costs per side: half spread by tier (index ETFs 0.5 bps, mega caps 1.5 bps, others 3 bps) + 2 bps slippage,
    + SEC/TAF 0.3 bps per round trip. Stress test at 2x costs. Limit entries pay the same cost (conservative).

CRT (Candle Range Theory) + FVG
  HTF candles of H minutes from 09:30. Candle A = range, candle B sweeps A's high (low) and CLOSES back inside A.
  Then, during the next H minutes, an LTF fair value gap must form in the reversal direction
  (bearish: low[x] > high[z] for 3 consecutive LTF bars, x after B opened, z completed after B closed).
  Entry: limit at the FVG near edge (bearish: high[z]); order lives until 2H after B closed.
  Stop: B's sweep extreme. Target: A's opposite extreme ('range', textbook) or 2R. Reward/risk at entry >= 1.
  No entries after 15:00. One position per symbol at a time.
  Grid: H/LTF in {15m/1m, 60m/5m} x target in {range, 2R}  (4 variants)

ORB + retest
  Opening range = first N minutes. Signal bars = 5-minute bars. Breakout = first 5m close beyond the range before
  11:30. Retest = a later 5m bar (within 60 min) whose low (high) comes within 0.05 ATR of the broken level and that
  closes back on the breakout side -> enter at the next 1m open. A 5m close back inside the range cancels the setup.
  Stop: retest bar extreme -/+ 0.02 ATR ('retest') or the range midpoint ('mid'); min stop distance 0.1 ATR.
  Target 2R or EOD. One trade per symbol per day, long and short.
  Grid: N in {5, 15} x stop in {retest, mid} x target in {2R, EOD}  (8 variants)
"""
from __future__ import annotations
import itertools
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path('data/crt')
IDX = {'SPY', 'QQQ', 'IWM', 'DIA', 'XLF', 'XLE', 'XLK', 'SMH', 'GLD', 'TLT'}
MEGA = {'NVDA', 'TSLA', 'AAPL', 'MSFT', 'AMZN', 'META', 'GOOGL', 'AMD', 'AVGO', 'NFLX', 'JPM', 'BAC', 'XOM', 'INTC',
        'MU', 'ORCL', 'WMT', 'COST', 'LLY', 'UNH', 'BA', 'CRM', 'ADBE'}
EOD = 385  # 15:55


def half_spread_bps(sym):
    return 0.5 if sym in IDX else 1.5 if sym in MEGA else 3.0


CRT_GRID = [dict(H=h, L=l, tgt=t) for (h, l), t in itertools.product(((15, 1), (60, 5)), ('range', '2R'))]
ORB_GRID = [dict(N=n, stop=s, tgt=t) for n, s, t in itertools.product((5, 15), ('retest', 'mid'), ('2R', 'EOD'))]


def vname(strat, p):
    if strat == 'crt':
        return f"crt_fvg|{p['H']}m/{p['L']}m|tgt={p['tgt']}"
    return f"orb_retest|or={p['N']}m|stop={p['stop']}|tgt={p['tgt']}"


def load_days(sym):
    df = pd.read_parquet(ROOT / 'min1' / f'{sym}.parquet')
    et = df['t'].dt.tz_convert('America/New_York')
    df['date'] = et.dt.date
    df['m'] = (et.dt.hour * 60 + et.dt.minute - 570).astype(int)
    df = df[(df['m'] >= 0) & (df['m'] < 390)]
    # full-session arrays (minute-indexed, forward-filled for rare missing minutes)
    days = []
    for d, g in df.groupby('date'):
        if len(g) < 300:
            continue
        idx = g['m'].to_numpy()
        A = np.full((390, 4), np.nan)
        A[idx] = g[['o', 'h', 'l', 'c']].to_numpy(float)
        last = idx.max()
        A = pd.DataFrame(A[:last + 1]).ffill().bfill().to_numpy().copy()
        # a missing minute = flat bar at previous close
        miss = np.setdiff1d(np.arange(last + 1), idx)
        if len(miss):
            A[miss, 0] = A[miss, 1] = A[miss, 2] = A[miss, 3]
        days.append((d, A))
    # prior-day ATR14 from RTH daily bars
    D = pd.DataFrame([(d, A[:, 1].max(), A[:, 2].min(), A[-1, 3]) for d, A in days], columns=['d', 'h', 'l', 'c'])
    pc = D['c'].shift(1)
    tr = np.maximum(D['h'] - D['l'], np.maximum((D['h'] - pc).abs(), (D['l'] - pc).abs()))
    atr = tr.rolling(14, min_periods=14).mean().shift(1).to_numpy()
    return [(d, A, a) for (d, A), a in zip(days, atr) if np.isfinite(a)]


def agg(A, k):
    """k-minute bars from minute array (o,h,l,c). Returns arrays + end-minute index of each bar."""
    n = len(A) // k
    B = A[:n * k].reshape(n, k, 4)
    return B[:, 0, 0], B[:, :, 1].max(1), B[:, :, 2].min(1), B[:, -1, 3], np.arange(n) * k + k - 1


def manage(A, j0, d, entry_px, stop, tgt):
    """Position opened at minute j0 at entry_px (pre-cost). Returns (exit_px, exit_minute). j0 bar: stop checked."""
    o, h, l, c = A[:, 0], A[:, 1], A[:, 2], A[:, 3]
    last = min(EOD, len(A) - 1)
    for j in range(j0, last + 1):
        if d == 1 and l[j] <= stop:
            return min(stop, o[j]) if j > j0 else stop, j
        if d == -1 and h[j] >= stop:
            return max(stop, o[j]) if j > j0 else stop, j
        if tgt is not None and j > j0:
            if d == 1 and h[j] >= tgt:
                return max(tgt, o[j]), j
            if d == -1 and l[j] <= tgt:
                return min(tgt, o[j]), j
    return c[last], last


def crt_day(A, atr, p):
    H, L = p['H'], p['L']
    ho, hh, hl, hc, hend = agg(A, H)
    lo, lh, ll, lc, lend = agg(A, L)
    o = A[:, 0]
    out, busy_until = [], -1
    for k in range(1, len(hh) - 1):
        b_start, b_end = k * H, hend[k]
        if b_end >= 330 or b_end < busy_until:   # no setups whose B closes after 15:00
            continue
        ah, al = hh[k - 1], hl[k - 1]
        if hh[k] > ah and al < hc[k] < ah:
            d, stop, rng_tgt = -1, hh[k], al
        elif hl[k] < al and al < hc[k] < ah:
            d, stop, rng_tgt = 1, hl[k], ah
        else:
            continue
        # LTF FVG in reversal direction, z completes in (b_end, b_end + H]
        fvg = None
        for z in range(2, len(lh)):
            x = z - 2
            if lend[z] <= b_end:
                continue
            if lend[z] > b_end + H or x * L < b_start:
                break
            if d == -1 and ll[x] > lh[z]:
                fvg = (lh[z], lend[z]); break
            if d == 1 and lh[x] < ll[z]:
                fvg = (ll[z], lend[z]); break
        if fvg is None:
            continue
        lim, t_form = fvg
        if (d == -1 and lim >= stop) or (d == 1 and lim <= stop):
            continue
        risk = abs(stop - lim)
        tgt = rng_tgt if p['tgt'] == 'range' else lim + d * 2 * risk
        if d * (tgt - lim) < risk:      # reward/risk >= 1
            continue
        # wait for the limit fill (trade-through), cancel on stop/target before fill or expiry
        fill = None
        for j in range(t_form + 1, min(b_end + 2 * H, 330) + 1):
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
            continue
        px, j = fill
        if (d == -1 and px >= stop) or (d == 1 and px <= stop):
            continue
        ex, xj = manage(A, j, d, px, stop, tgt)
        out.append((d, px, ex, abs(px - stop) / px, j, xj))
        busy_until = xj
    return out


def orb_day(A, atr, p):
    N = p['N']
    orh, orl = A[:N, 1].max(), A[:N, 2].min()
    mid = (orh + orl) / 2
    fo, fh, fl, fc, fend = agg(A, 5)
    first = N // 5
    d, bi = 0, None
    for k in range(first, len(fc)):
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
            return []      # failed breakout
        touched = fl[k] <= lvl + tol if d == 1 else fh[k] >= lvl - tol
        if touched:
            j = fend[k] + 1
            if j > 330:
                return []
            px = A[j, 0]
            if p['stop'] == 'retest':
                stop = fl[k] - 0.02 * atr if d == 1 else fh[k] + 0.02 * atr
            else:
                stop = mid
            if d * (px - stop) < 0.1 * atr:
                stop = px - d * 0.1 * atr
            risk = abs(px - stop)
            tgt = px + d * 2 * risk if p['tgt'] == '2R' else None
            ex, xj = manage(A, j, d, px, stop, tgt)
            return [(d, px, ex, risk / px, j, xj)]
    return []


def run_symbol(sym):
    days = load_days(sym)
    cb = (half_spread_bps(sym) + 2.0) / 1e4
    rows = []
    for d, A, atr in days:
        for strat, grid, fn in (('crt', CRT_GRID, crt_day), ('orb', ORB_GRID, orb_day)):
            for p in grid:
                for side, px, ex, risk, j, xj in fn(A, atr, p):
                    gross = side * (ex - px) / px
                    net = gross - 2 * cb - 0.3e-4
                    rows.append((vname(strat, p), strat, sym, d, side, gross, net, net - 2 * cb - 0.3e-4, risk,
                                 j, xj, px))
    return pd.DataFrame(rows, columns=['variant', 'strat', 'symbol', 'date', 'side', 'gross', 'net', 'net2x', 'risk',
                                       'entry_m', 'exit_m', 'price'])


if __name__ == '__main__':
    syms = sys.argv[1:] or sorted(p.stem for p in (ROOT / 'min1').glob('*.parquet'))
    with ProcessPoolExecutor(4) as ex:
        T = pd.concat(list(ex.map(run_symbol, syms)), ignore_index=True)
    T.to_parquet(ROOT / 'trades.parquet')
    print(len(T), T.groupby('variant').size().to_string())

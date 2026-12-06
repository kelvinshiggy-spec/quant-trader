"""Config grid, per-split runner and statistics for the ICT/ICC/SMC/ORB/order-flow study (PROTOCOL.md).

    python -m qt.ictlab.run dev  [SYM ...]   -> data/ict/results/dev/<SYM>.parquet  (one row per config)
    python -m qt.ictlab.run hold CANDIDATES.json -> holdout trades/stats for the selected configs only

DEV never computes a holdout bar: generators get the session range [lo, hi) of the split only.
"""
from __future__ import annotations

import itertools
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import rules as R
from .panel import FUT_PROXY, Panel, load

OUT = Path('data/ict/results')
DEV_END = 2022          # DEV = years <= 2022, HOLDOUT = 2023..2026-11
FUT_BPS = 0.7           # futures-view cost per side (protocol section 4)

# pre-declared default variant per family for the pooled family test (fixed 2026-12-06 before any result)
DEFAULTS = {
    'ORB': dict(L=15, mode=0, stopm=0, tgtR=0, filt=0, open_min=570),
    'SWEEP_MSS': dict(kz=1, emode=1, tmode=2, cflu=0),
    'CONFLUENCE': dict(kz=1, emode=1, tmode=2, cflu=1),
    'SILVER_BULLET': dict(wins=(1, 1, 0), req=1, tmode=0),
    'OB_RETEST': dict(kz=1, tmode=0),
    'FVG_RETRACE': dict(kz=1, tmode=0, vwapf=0),
    'OTE': dict(kz=1, tmode=0),
    'ICC': dict(tf=5, vwapf=0, tmode=0),
    'SMC_CHOCH': dict(tf=5, mode=0, tmode=0),
    'SMC_BOS': dict(tf=5, mode=1, tmode=2),
    'CVD_DIV': dict(kz=1, tmode=0),
    'DELTA_IMPULSE': dict(tmode=0),
    'ABSORPTION': dict(tmode=0),
    'VWAP_DELTA': dict(tmode=0),
    'VALUE_AREA_80': dict(),
}
GROUP = {'ORB': 'ORB', 'SWEEP_MSS': 'ICT', 'CONFLUENCE': 'ICT', 'SILVER_BULLET': 'ICT', 'OB_RETEST': 'ICT',
         'FVG_RETRACE': 'ICT', 'OTE': 'ICT', 'ICC': 'ICC', 'SMC_CHOCH': 'SMC', 'SMC_BOS': 'SMC',
         'CVD_DIV': 'ORDERFLOW', 'DELTA_IMPULSE': 'ORDERFLOW', 'ABSORPTION': 'ORDERFLOW',
         'VWAP_DELTA': 'ORDERFLOW', 'VALUE_AREA_80': 'ORDERFLOW'}


def grid(P: Panel):
    is24 = P.kind != 'equity'
    kzs = [1, 2, 0] + ([3] if is24 else [])
    out = []
    opens = [570] + ([180] if is24 else [])
    for om, L, mode in itertools.product(opens, (5, 15, 30, 60), (0, 1, 2)):
        stops = (0,) if mode == 2 else (0, 1, 2, 3)
        filts = [0, 1, 2, 3, 4, 5] if P.has_vol else [0, 1, 3, 4, 5]
        for stopm, tgtR, filt in itertools.product(stops, (1, 2, 3, 0), filts):
            out.append(('ORB', dict(L=L, mode=mode, stopm=stopm, tgtR=tgtR, filt=filt, open_min=om)))
    for kz, em, tm in itertools.product(kzs, (0, 1), (0, 1, 2)):
        out.append(('SWEEP_MSS', dict(kz=kz, emode=em, tmode=tm, cflu=0)))
    for kz, tm in itertools.product(kzs, (0, 2)):
        out.append(('CONFLUENCE', dict(kz=kz, emode=1, tmode=tm, cflu=1)))
    wsets = [(1, 0, 0), (0, 1, 0), (1, 1, 0)] + ([(0, 0, 1)] if is24 else [])
    for w, req, tm in itertools.product(wsets, (0, 1), (0, 2)):
        out.append(('SILVER_BULLET', dict(wins=w, req=req, tmode=tm)))
    for kz, tm in itertools.product(kzs, (0, 1)):
        out.append(('OB_RETEST', dict(kz=kz, tmode=tm)))
        out.append(('OTE', dict(kz=kz, tmode=tm)))
        for vf in (0, 1):
            out.append(('FVG_RETRACE', dict(kz=kz, tmode=tm, vwapf=vf)))
    for tf, vf, tm in itertools.product((1, 5, 15), (0, 1), (0, 1, 2)):
        out.append(('ICC', dict(tf=tf, vwapf=vf, tmode=tm)))
    for tf, tm in itertools.product((5, 15), (0, 1)):
        out.append(('SMC_CHOCH', dict(tf=tf, mode=0, tmode=tm)))
    for tf, tm in itertools.product((5, 15), (0, 2)):
        out.append(('SMC_BOS', dict(tf=tf, mode=1, tmode=tm)))
    if P.has_vol:
        for kz, tm in itertools.product(kzs, (0, 1)):
            out.append(('CVD_DIV', dict(kz=kz, tmode=tm)))
        for tm in (0, 2):
            out.append(('DELTA_IMPULSE', dict(tmode=tm)))
            out.append(('ABSORPTION', dict(tmode=tm)))
            out.append(('VWAP_DELTA', dict(tmode=tm)))
        out.append(('VALUE_AREA_80', dict()))
    return out


def cfg_id(fam, prm):
    return fam + '|' + ','.join(f'{k}={v}' for k, v in sorted(prm.items()))


# --------------------------------------------------------------------------------------------- extras per panel
def extras(P: Panel):
    a, S = P.a, P.s
    X = {}
    sess = a['sess']; et = a['et']; v = a['v']
    n = len(S['s0'])
    for om in (570, 180):
        for L in (5, 15, 30, 60):
            m = (et >= om) & (et < om + L) & (et < 1080)
            ov = np.bincount(sess[m], weights=v[m], minlength=n).astype(float)
            ov[ov <= 0] = np.nan
            base = pd.Series(ov).shift(1).rolling(14, min_periods=5).mean().to_numpy()
            X[('relvol', om, L)] = ov / base
    d = pd.Series(a['delta'])
    X['dz'] = (d / d.rolling(60, min_periods=20).std().shift(1)).fillna(0).to_numpy()
    vs = pd.Series(v)
    X['vz'] = ((vs - vs.rolling(60, min_periods=20).mean().shift(1)) /
               vs.rolling(60, min_periods=20).std().shift(1)).fillna(0).to_numpy()
    vah = np.full(n, np.nan); val = np.full(n, np.nan)
    if P.has_vol:
        tp = (a['h'] + a['l'] + a['c']) / 3
        for i in range(1, n):
            a0, a1 = S['s0'][i - 1], S['s1'][i - 1]
            e = et[a0:a1]
            m = ((e >= 570) & (e < 960)) if P.kind == 'equity' else np.ones(a1 - a0, bool)
            if m.sum() < 30:
                continue
            p = tp[a0:a1][m]; w = v[a0:a1][m]
            if w.sum() <= 0:
                continue
            step = max(P.tick, float(np.median(p)) * 0.0005)
            b = np.floor((p - p.min()) / step).astype(int)
            hist = np.bincount(b, weights=w)
            poc = int(hist.argmax()); lo_, hi_ = poc, poc; tot = hist.sum(); acc = hist[poc]
            while acc < 0.7 * tot:
                up = hist[hi_ + 1] if hi_ + 1 < len(hist) else -1
                dn = hist[lo_ - 1] if lo_ - 1 >= 0 else -1
                if up >= dn:
                    hi_ += 1; acc += up
                else:
                    lo_ -= 1; acc += dn
            val[i] = p.min() + lo_ * step; vah[i] = p.min() + (hi_ + 1) * step
    X['vah'] = vah; X['val'] = val
    return X


def run_one(P: Panel, X, fam, prm, lo, hi):
    a, S = P.a, P.s
    et, o, h, l, c = a['et'], a['o'], a['h'], a['l'], a['c']
    is24 = P.kind != 'equity'
    ok = S['ok']
    out = np.zeros(((hi - lo) * 4 + 16, R.NCOL))
    t, sl = P.tick, P.slip
    lv = (S['pdh'], S['pdl'], S['onh'], S['onl'], S['ash'], S['asl'], S['loh'], S['lol'])
    if fam == 'ORB':
        relvol = X[('relvol', prm['open_min'], prm['L'])]
        end = 930 if prm['open_min'] == 570 else prm['open_min'] + 240
        k = R.g_orb(et, o, h, l, c, a['vwap'], S['s0'], S['s1'], ok, S['datr'], S['pclose'], relvol, lo, hi,
                    prm['L'], prm['mode'], prm['stopm'], float(prm['tgtR']), prm['filt'], prm['open_min'], end,
                    t, sl, out)
    elif fam in ('SWEEP_MSS', 'CONFLUENCE'):
        k = R.g_sweep_mss(et, o, h, l, c, S['s0'], S['s1'], ok, *lv, S['refopen'], is24, lo, hi, prm['kz'],
                          prm['emode'], prm['tmode'], prm['cflu'], t, sl, out)
    elif fam == 'SILVER_BULLET':
        k = R.g_silver_bullet(et, o, h, l, c, a['atr'], S['s0'], S['s1'], ok, *lv, is24, lo, hi,
                              np.array(prm['wins'], np.int64), prm['req'], prm['tmode'], t, sl, out)
    elif fam == 'OB_RETEST':
        k = R.g_ob(et, o, h, l, c, a['atr'], S['s0'], S['s1'], ok, is24, lo, hi, prm['kz'], prm['tmode'], t, sl, out)
    elif fam == 'FVG_RETRACE':
        k = R.g_fvg(et, o, h, l, c, a['atr'], a['vwap'], S['s0'], S['s1'], ok, is24, lo, hi, prm['kz'],
                    prm['tmode'], prm['vwapf'], t, sl, out)
    elif fam == 'OTE':
        k = R.g_ote(et, o, h, l, c, S['s0'], S['s1'], ok, is24, lo, hi, prm['kz'], prm['tmode'], t, sl, out)
    elif fam == 'ICC':
        k = R.g_icc(et, o, h, l, c, a['vwap'], S['s0'], S['s1'], ok, is24, lo, hi, prm['tf'], prm['vwapf'],
                    prm['tmode'], t, sl, out)
    elif fam in ('SMC_CHOCH', 'SMC_BOS'):
        k = R.g_smc(et, o, h, l, c, S['s0'], S['s1'], ok, is24, lo, hi, prm['tf'], prm['mode'], prm['tmode'],
                    t, sl, out)
    elif fam == 'CVD_DIV':
        k = R.g_cvd_div(et, o, h, l, c, a['delta'], a['atr'], a['vwap'], S['s0'], S['s1'], ok, is24, lo, hi,
                        prm['kz'], prm['tmode'], t, sl, out)
    elif fam == 'DELTA_IMPULSE':
        k = R.g_delta_impulse(et, o, h, l, c, a['delta'], X['dz'], a['atr'], S['s0'], S['s1'], ok, is24, lo, hi,
                              prm['tmode'], t, sl, out)
    elif fam == 'ABSORPTION':
        k = R.g_absorption(et, o, h, l, c, a['delta'], X['vz'], a['atr'], S['s0'], S['s1'], ok, S['pdh'],
                           S['pdl'], S['onh'], S['onl'], is24, lo, hi, prm['tmode'], t, sl, out)
    elif fam == 'VWAP_DELTA':
        k = R.g_vwap_delta(et, o, h, l, c, a['delta'], a['vwap'], S['s0'], S['s1'], ok, is24, lo, hi,
                           prm['tmode'], t, sl, out)
    elif fam == 'VALUE_AREA_80':
        k = R.g_va80(et, o, h, l, c, S['s0'], S['s1'], ok, X['vah'], X['val'], S['nyopen'], is24, lo, hi, t, sl,
                     out)
    else:
        raise KeyError(fam)
    return out[:k]


def is_limit(fam, prm) -> bool:
    if fam in ('SILVER_BULLET', 'OB_RETEST', 'FVG_RETRACE', 'OTE', 'SMC_CHOCH'):
        return True
    if fam in ('SWEEP_MSS', 'CONFLUENCE'):
        return prm.get('emode') == 1
    if fam == 'ORB':
        return prm.get('mode') == 1
    return False


def trade_frame(P: Panel, tr: np.ndarray, limit: bool = False) -> pd.DataFrame:
    S = P.s
    si = tr[:, 0].astype(int); d = tr[:, 2]; en = tr[:, 3]; st = tr[:, 4]
    risk = np.abs(en - st)
    cost = 2 * P.cost(en)
    gross = d * (tr[:, 5] - en)
    mgross = -d * (tr[:, 8] - en)          # nan when a limit-order mirror never filled
    df = pd.DataFrame({
        'sess': si, 'date': S['date'][si], 'year': S['year'][si], 'bar': tr[:, 1].astype(int), 'dir': d,
        'entry': en, 'stop': st, 'exit': tr[:, 5], 'exit_bar': tr[:, 6].astype(int), 'stopped': tr[:, 7],
        'risk': risk, 'gross': gross, 'cost': cost,
        'R': (gross - cost) / risk, 'mR': (mgross - cost) / risk, 'gR': gross / risk,
        'sR': (d * (tr[:, 13] - en) - cost) / risk,
        'bps': (gross - cost) / en * 1e4,
        'Rf': (gross - 2 * FUT_BPS * 1e-4 * en) / risk,
        'mae': tr[:, 10], 'mfe': tr[:, 11],
        'limit': bool(limit),
    })
    return df


def stats(df: pd.DataFrame, years_needed=None) -> dict:
    n = len(df)
    if n == 0:
        return dict(n=0)
    r = df['R'].to_numpy(); m = df['mR'].to_numpy(); sr = df['sR'].to_numpy()
    day = df.groupby('date')['R'].sum()
    t = day.mean() / (day.std(ddof=1) / np.sqrt(len(day))) if len(day) > 2 and day.std() > 0 else 0.0
    pos = r[r > 0].sum(); neg = -r[r < 0].sum()
    yr = df.groupby('year')['R'].sum()
    from scipy.stats import norm
    lim = bool(df['limit'].iloc[0])
    if not lim:
        # coin flip between the real trade and its mirror: exact mean/variance of the draw mean
        mu0 = np.mean((sr + m) / 2); sd = np.sqrt(np.sum(((sr - m) / 2) ** 2)) / n
        z = (sr.mean() - mu0) / sd if sd > 0 else 0.0
    else:
        # limit entries: mirror is its own limit order on the other side; Welch test real vs filled mirrors
        mm = m[np.isfinite(m)]
        mu0 = float(mm.mean()) if len(mm) > 1 else np.nan
        se = np.sqrt(r.var(ddof=1) / n + (mm.var(ddof=1) / len(mm) if len(mm) > 1 else np.inf))
        z = (r.mean() - mu0) / se if len(mm) > 1 and se > 0 else 0.0
    return dict(n=n, days=len(day), meanR=float(r.mean()), gross_meanR=float(df['gR'].mean()),
                meanR_fut=float(df['Rf'].mean()), bps=float(df['bps'].mean()),
                pf=float(pos / neg) if neg > 0 else np.inf, win=float((r > 0).mean()), t=float(t),
                yrs=int(len(yr)), yrs_pos=int((yr > 0).sum()), rand_mu=float(mu0), z_rand=float(z),
                p_rand=float(norm.sf(z)), mean_risk_bps=float((df['risk'] / df['entry']).mean() * 1e4))


def split_range(P: Panel, split: str):
    yrs = P.s['year']
    if split == 'dev':
        idx = np.where(yrs <= DEV_END)[0]
    else:
        idx = np.where(yrs > DEV_END)[0]
    if len(idx) == 0:
        return 0, 0
    return int(idx[0]), int(idx[-1]) + 1


def dev_symbol(sym):
    t0 = time.time()
    OUT.joinpath('dev').mkdir(parents=True, exist_ok=True)
    p = OUT / 'dev' / f'{sym}.parquet'
    if p.exists():
        return sym, 'cached'
    P = load(sym)
    X = extras(P)
    lo, hi = split_range(P, 'dev')
    rows = []
    dflt = {}
    for fam, prm in grid(P):
        tr = run_one(P, X, fam, prm, lo, hi)
        df = trade_frame(P, tr, is_limit(fam, prm))
        st = stats(df)
        st.update(sym=sym, kind=P.kind, family=fam, group=GROUP[fam], cfg=cfg_id(fam, prm),
                  params=json.dumps(prm), fut_proxy=sym in FUT_PROXY, true_delta=P.true_delta)
        rows.append(st)
        if DEFAULTS.get(fam) == prm and len(df):
            dflt[fam] = df.groupby('date')['R'].sum()
    pd.DataFrame(rows).to_parquet(p)
    if dflt:
        pd.DataFrame(dflt).to_parquet(OUT / 'dev' / f'{sym}.default_daily.parquet')
    return sym, f'{len(rows)} configs {time.time() - t0:.0f}s'


def available():
    syms = [q.stem for q in Path('data/ict/min1').glob('*.parquet')]
    for q in Path('data/ict/ext').glob('binance_*_1m.csv.gz'):
        syms.append(q.name.split('_')[1])
    for q in Path('data/ict/ext').glob('histdata_*_1m.csv.gz'):
        syms.append(q.name.split('_')[1].upper())
    return sorted(syms)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'dev':
        syms = sys.argv[2:] or available()
        with ProcessPoolExecutor(int(os.environ.get('QT_PROCS', '4'))) as ex:
            for s, msg in ex.map(dev_symbol, syms):
                print(s, msg, flush=True)

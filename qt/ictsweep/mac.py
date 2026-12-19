"""24-hour sessions (Asia / London / NY) for the ICT sweep study, on the free HistData Nasdaq-100 CFD file (NSXUSD,
1-minute, 24h) that exists only on Kelvin's Mac, plus a real-MNQ (TopstepX, ~2 months) sanity run. Same engine and
exit grid as the cloud study; same IS / OOS / HOLDOUT split and selection rule (PROTOCOL.md). Read-only: writes only
under its own folder. Prints a compact JSON digest.

    python -m qt.ictsweep.mac NSX_CSV_GZ [TOPSTEP_MNQ_CSV_GZ]
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import engine as E
from . import sim as S

NOTIONAL, TICKF = 55579.6, 8.996106485113243e-06        # today's MNQ notional and tick fraction (cloud values)
IS = ('2016-03-01', '2020-12-31'); OOS = ('2021-01-01', '2022-12-31'); HOLD = ('2023-01-01', '2026-12-18')
SESS = {'Asia': (1200, 1440), 'London': (120, 300), 'NY AM': (510, 720), 'NY PM': (810, 945)}
MODELS = {'M1 sweep+FVG': (0, False), 'M2 sweep+IFVG': (1, False), 'M3 sweep+CISD': (2, False),
          'M4 sweep+MSS': (3, False), 'M5 sweep+HTF FVG+IFVG': (1, True), 'M6 sweep+HTF FVG+CISD': (2, True),
          'M7 full confluence': (4, True)}
OUTD = Path(__file__).resolve().parents[2] / 'out'


def read_histdata(p) -> pd.DataFrame:
    """HistData generic ASCII 1-min 'YYYYMMDD HHMMSS;o;h;l;c;v'. The clock is NOT fixed EST (checked on the Mac
    2026-12-19 against real MNQ, 1-min return correlation 0.98 after this fix): 2017-2018 stamps are New York local
    time; from 2019 they are London local time minus 5 hours (EU daylight-saving dates)."""
    with gzip.open(p, 'rt') as f:
        first = f.readline()
    sep = ';' if ';' in first else ','
    df = pd.read_csv(p, sep=sep, header=None, skiprows=0 if first[:1].isdigit() else 1,
                     names=['dt', 'o', 'h', 'l', 'c', 'v'])
    dt = pd.to_datetime(df['dt'].astype(str).str.strip(), format='%Y%m%d %H%M%S', errors='coerce')
    df = df[dt.notna()].copy(); dt = dt[dt.notna()]
    early = dt.dt.year <= 2018
    t = pd.Series(pd.NaT, index=dt.index, dtype='datetime64[ns, UTC]')
    t[early] = dt[early].dt.tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT').dt.tz_convert('UTC')
    late = (dt[~early] + pd.Timedelta(hours=5)).dt.tz_localize('Europe/London', ambiguous='NaT', nonexistent='NaT')
    t[~early] = late.dt.tz_convert('UTC')
    df['t'] = t
    df = df[df['t'].notna()]
    return df[['t', 'o', 'h', 'l', 'c']].sort_values('t').drop_duplicates('t').reset_index(drop=True)


def read_topstep(p) -> pd.DataFrame:
    """TopstepX export written by qt.topstep.realmnq: t, o, h, l, c, v[, contract]; front contract by daily volume."""
    B = pd.read_csv(p)
    B['t'] = pd.to_datetime(B['t'], utc=True)
    if 'contract' in B and B['contract'].nunique() > 1:
        et = B['t'].dt.tz_convert(E.TZ).dt.date
        vol = B.assign(d=et).groupby(['d', 'contract'])['v'].sum().reset_index()
        best = vol.sort_values('v').groupby('d').tail(1).set_index('d')['contract']
        B = B[B['contract'].to_numpy() == best.reindex(et).to_numpy()]
    return B[['t', 'o', 'h', 'l', 'c']].astype({'o': float, 'h': float, 'l': float, 'c': float}) \
        .drop_duplicates('t').sort_values('t').reset_index(drop=True)


def stats(T, a, b, nsess):
    T = T[(T['date'] >= a) & (T['date'] <= b)]
    n = len(T)
    if n < 2:
        return dict(n=n, mean=None, win=None, pf=None, t=None, p=None, per_day=n / max(nsess, 1))
    u = T['usd'].to_numpy(); dly = T.groupby('date')['usd'].sum().to_numpy()
    sd = dly.std(ddof=1); t = dly.mean() / sd * math.sqrt(len(dly)) if sd > 0 else 0.0
    p = 0.5 * math.erfc(t / math.sqrt(2))
    pos, neg = u[u > 0].sum(), -u[u < 0].sum()
    return dict(n=n, mean=round(float(u.mean()), 2), win=round(float((u > 0).mean()), 3),
                pf=round(float(pos / neg), 3) if neg > 0 else None, t=round(float(t), 2), p=float(p),
                per_day=round(n / max(nsess, 1), 3), total=round(float(u.sum()), 0))


def kept(X, R, model, win, xi):
    bt, need = MODELS[model]
    a, b = win
    em = X['emin'].to_numpy()
    sel = (X['base'].to_numpy() == bt) & (em >= a) & (em < b)
    if need:
        sel &= X['htf'].to_numpy() > 0
    sel &= np.isfinite(R['usd'][:, xi])
    keep = S.one_position(X['eidx'].to_numpy(), R['xidx'][:, xi], sel)
    T = X.loc[keep, ['date', 'smin', 'emin']].copy()
    T['usd'] = R['usd'][keep, xi]
    return T


def bh(p, q=0.10):
    p = np.asarray(p, float); n = len(p); o = np.argsort(p)
    ok = p[o] <= q * np.arange(1, n + 1) / n
    k = np.flatnonzero(ok).max() + 1 if ok.any() else 0
    out = np.zeros(n, bool); out[o[:k]] = True
    return out


def run_dataset(df, name, splits=True):
    B = S.prepare(df, '24h', notional=(NOTIONAL, TICKF))
    L = S.build_levels(B)
    dates = pd.to_datetime(pd.Series(B['days']))
    res = dict(name=name, first=str(dates.iloc[0].date()), last=str(dates.iloc[-1].date()), days=int(len(dates)))
    periods = (('is', IS), ('oos', OOS), ('hold', HOLD)) if splits else (('all', (str(dates.iloc[0].date()), str(dates.iloc[-1].date()))),)
    ns = {lab: int(((dates >= a) & (dates <= b)).sum()) for lab, (a, b) in periods}
    rows = []
    for tf in (1, 3, 5):
        X = S.signals(B, tf, L)
        X['date'] = pd.to_datetime(pd.Series(B['days'])[X['day'].to_numpy()].to_numpy())
        R = S.outcomes(B, X)
        for m in MODELS:
            for sn, win in SESS.items():
                for xi in range(len(S.EXITS)):
                    T = kept(X, R, m, win, xi)
                    r = dict(tf=tf, model=m, sess=sn, xi=xi, exit=S.exit_name(xi))
                    for lab, (a, b) in periods:
                        for k, v in stats(T, a, b, ns[lab]).items():
                            r[f'{lab}_{k}'] = v
                    if splits:
                        ten = T[(T['smin'] >= 585) & (T['smin'] < 615)] if sn == 'NY AM' else None
                        if ten is not None:
                            r['ten_hold_mean'] = stats(ten, *HOLD, ns['hold'])['mean']
                            r['ten_is_mean'] = stats(ten, *IS, ns['is'])['mean']
                    rows.append(r)
        print(name, 'tf', tf, 'signals', len(X), flush=True)
    G = pd.DataFrame(rows)
    OUTD.mkdir(parents=True, exist_ok=True)
    G.to_csv(OUTD / f'grid_{name}.csv', index=False)
    if not splits:
        ref = G[G['xi'] == S.EXITS.index((0, 2.0, 0))]
        res['by_session_model_struct2R'] = ref.groupby(['sess'])[['all_n', 'all_mean']].agg(
            dict(all_n='sum', all_mean='median')).round(2).to_dict('index')
        res['share_pos'] = float((G['all_mean'].fillna(-1) > 0).mean())
        return res
    # selection on IS + OOS only (same rule as the cloud study), then holdout for the frozen list
    G['bh'] = bh(G['is_p'].fillna(1.0).to_numpy())
    G['is_rule'] = (G['is_n'] >= 150) & (G['is_mean'].fillna(-1) > 0) & (G['is_pf'].fillna(0) >= 1.10) & \
                   (G['is_t'].fillna(0) >= 2.0) & G['bh']
    G['oos_rule'] = (G['oos_mean'].fillna(-1) > 0) & (G['oos_pf'].fillna(0) >= 1.05)
    Q = G[G['is_rule'] & G['oos_rule']].sort_values('is_t', ascending=False)
    F = Q.head(5) if len(Q) else G[G['is_n'] >= 150].sort_values('is_t', ascending=False).head(5)
    res['n_configs'] = int(len(G)); res['n_is_rule'] = int(G['is_rule'].sum()); res['n_is_oos'] = int(len(Q))
    res['qualified'] = bool(len(Q))
    cols = ['tf', 'model', 'sess', 'exit', 'is_n', 'is_mean', 'is_t', 'is_pf', 'oos_n', 'oos_mean', 'oos_pf',
            'hold_n', 'hold_mean', 'hold_t', 'hold_pf', 'hold_win']
    res['frozen'] = F[cols].to_dict('records')
    agg = {}
    for lab in ('is', 'oos', 'hold'):
        agg[lab] = dict(by_session=G.groupby('sess')[f'{lab}_mean'].median().round(2).to_dict(),
                        by_model=G.groupby('model')[f'{lab}_mean'].median().round(2).to_dict(),
                        by_tf=G.groupby('tf')[f'{lab}_mean'].median().round(2).to_dict(),
                        share_pos=round(float((G[f'{lab}_mean'].fillna(-1) > 0).mean()), 3),
                        trades_per_day=G.groupby('sess')[f'{lab}_per_day'].median().round(3).to_dict())
    res['agg'] = agg
    ref = G[(G['xi'] == S.EXITS.index((0, 2.0, 0))) & (G['tf'] == 5)]
    res['ref_struct2R'] = ref[['tf', 'model', 'sess', 'is_n', 'is_mean', 'is_win', 'oos_mean', 'hold_n', 'hold_mean',
                               'hold_win', 'hold_pf']].to_dict('records')
    ny = G[G['sess'] == 'NY AM']
    res['ten_window'] = dict(is_median=float(ny['ten_is_mean'].median()), hold_median=float(ny['ten_hold_mean'].median()))
    res['n_pos_all3'] = int(((G['is_mean'].fillna(-1) > 0) & (G['oos_mean'].fillna(-1) > 0) &
                             (G['hold_mean'].fillna(-1) > 0)).sum())
    return res


def main(nsx, topstep=None):
    out = {}
    df = read_histdata(nsx)
    df = df[df['t'] >= '2016-01-01'].reset_index(drop=True)
    out['nsx'] = run_dataset(df, 'nsx')
    if topstep and Path(topstep).expanduser().exists():
        try:
            out['real_mnq'] = run_dataset(read_topstep(Path(topstep).expanduser()), 'mnq_topstep', splits=False)
        except Exception as e:  # noqa: BLE001
            out['real_mnq'] = dict(error=repr(e))
    txt = json.dumps(out, default=str, separators=(',', ':'))
    (OUTD / 'digest.json').write_text(txt)
    print('DIGEST', txt)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)

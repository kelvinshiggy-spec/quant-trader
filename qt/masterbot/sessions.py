"""Global trading-session study (spec section 22): Noise Area anchored to each session open and ORB ranges anchored to
each session open, on predefined sessions only (PROTOCOL.md). Runs where the data is:

  cloud:  python -m qt.masterbot.sessions cloud            (Alpaca crypto 24/7 2021+, US ETFs RTH sub-sessions)
  Mac:    python -m qt.masterbot.sessions mac <export_dir> <binance_dir>   (HistData CFD/FX/gold/oil 5-min, Binance 5-min)

Writes data/mb/sessions_<where>.csv (every cell) and data/mb/sessions_<where>_digest.json (compact summary to send
back as text). No orders, no network."""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import research as R

OUT = Path('data/mb'); OUT.mkdir(parents=True, exist_ok=True)

# name: (time zone, local start, minutes)  -- DST handled by zoneinfo
SESSIONS = {
    'sydney': ('Australia/Sydney', '07:00', 540),
    'tokyo': ('Asia/Tokyo', '09:00', 360),
    'asian_utc': ('UTC', '00:00', 540),
    'hong_kong': ('Asia/Hong_Kong', '09:30', 390),
    'frankfurt_preopen': ('Europe/Berlin', '08:00', 60),
    'london_open': ('Europe/London', '08:00', 60),
    'london': ('Europe/London', '08:00', 510),
    'asia_london_overlap': ('Europe/London', '07:00', 120),
    'london_ny_overlap': ('America/New_York', '08:00', 210),
    'ny_premarket': ('America/New_York', '04:00', 330),
    'ny_open_hour': ('America/New_York', '09:30', 60),
    'ny_morning': ('America/New_York', '09:30', 150),
    'ny_midday': ('America/New_York', '12:00', 120),
    'ny_afternoon': ('America/New_York', '14:00', 120),
    'ny_close_hour': ('America/New_York', '15:00', 60),
    'ny_rth_full': ('America/New_York', '09:30', 390),
    'cme_overnight': ('America/New_York', '18:00', 930),
    'cme_full_topstep': ('America/New_York', '18:00', 1330),   # 18:00 -> 16:10 ET next day (Topstep flat 15:10 CT)
}
ORB_M = [5, 10, 15, 20, 30, 45, 60]
ORB_ENTRY = {0: 'break', 2: 'retest'}
ORB_FILT = {'none': 0, 'gap': 1, 'vwap': 64}
ORB_RR = [1.0, 2.0, 0.0]


def load_hist5(p: Path) -> pd.DataFrame:
    df = pd.read_parquet(p)
    df = df.rename(columns={'n1m': 'v'})
    df['v'] = 1.0                                       # no volume in HistData: time-weighted VWAP (TWAP) substitute
    return df[['t', 'o', 'h', 'l', 'c', 'v']].astype({'o': float, 'h': float, 'l': float, 'c': float})


def load_binance(d: Path, sym: str) -> pd.DataFrame:
    parts = [pd.read_parquet(p) for p in sorted(d.glob(f'{sym}*.parquet'))]
    df = pd.concat(parts).sort_values('t').drop_duplicates('t')
    return df[['t', 'o', 'h', 'l', 'c', 'v']].astype({'o': float, 'h': float, 'l': float, 'c': float, 'v': float})


def load_alpaca_1m(sym: str) -> pd.DataFrame:
    df = pd.read_parquet(MD.ROOT / f'{sym}.parquet', columns=['t', 'o', 'h', 'l', 'c', 'v'])
    return df


def resample5(df: pd.DataFrame) -> pd.DataFrame:
    x = df.set_index('t')
    r = x.resample('5min', label='left', closed='left').agg(dict(o='first', h='max', l='min', c='last', v='sum')).dropna()
    return r.reset_index()


def cell_stats(X, col='R_net'):
    if len(X) == 0:
        return dict(dev_n=0, conf_n=0)
    d, c, f = R.split(X)
    out = {}
    for nm, Y in (('dev', d), ('conf', c)):
        r = Y[col].to_numpy(float); r = r[np.isfinite(r)]
        u = Y['usd_now'] if 'usd_now' in Y else Y['usd']
        out[f'{nm}_n'] = int(len(r))
        out[f'{nm}_meanR'] = float(r.mean()) if len(r) else np.nan
        out[f'{nm}_t'] = R.tstat(r) if len(r) > 2 else np.nan
        out[f'{nm}_wr'] = float((u > 0).mean()) if len(u) else np.nan
        out[f'{nm}_pf'] = float(u[u > 0].sum() / -u[u < 0].sum()) if (u < 0).any() else np.nan
        out[f'{nm}_usd_per_trade'] = float(u.mean()) if len(u) else np.nan
    out['avg_hold_min'] = float(X['hold_min'].mean())
    return out


def run_instrument(name: str, df5: pd.DataFrame, cost_sym: str, view: str, sessions=None) -> list[dict]:
    rows = []
    for sname, (tz, start, mins) in (sessions or SESSIONS).items():
        D = MD.session(df5, tz, start, mins, bar=5, name=name)
        if len(D['days']) < 200:
            continue
        L = D['o'].shape[1]
        K = 6
        # Noise anchored at the session open (champion exits; checks every 30 minutes)
        for cm in (1.0, 2.0):
            X = R.run_noise(D, cost_sym, view=view, cost_mult=cm, check=K, first=K - 1, last=L, stop_k=2.0, tgt_k=3.0)
            r = dict(inst=name, session=sname, strategy='noise', cfg='champion_rules_session_anchored', cost=cm,
                     sessions=len(D['days']), first=str(D['days'][0]), last=str(D['days'][-1]))
            r.update(cell_stats(X))
            rows.append(r)
        for m, e, fname, rr in itertools.product(ORB_M, ORB_ENTRY, ORB_FILT, ORB_RR):
            fl = ORB_FILT[fname]
            mb = m // 5
            if mb >= L - 2:
                continue
            feat = MD.orb_features(D, mb)
            for cm in (1.0, 2.0):
                X = R.run_orb(D, cost_sym, view=view, cost_mult=cm, feat=feat, m=mb, entry=e, filter=fl, stop_mode=0,
                              rr=rr, last_entry=L - 2, retest_win=12)
                r = dict(inst=name, session=sname, strategy='orb', cfg=f'm{m}_{ORB_ENTRY[e]}_{fname}_rr{rr}',
                         m=m, entry=ORB_ENTRY[e], filter=fname, rr=rr, cost=cm,
                         sessions=len(D['days']), first=str(D['days'][0]), last=str(D['days'][-1]))
                r.update(cell_stats(X))
                rows.append(r)
    return rows


def judge(T: pd.DataFrame) -> pd.DataFrame:
    a = T[T['cost'] == 1.0].copy()
    b = T[T['cost'] == 2.0][['inst', 'session', 'strategy', 'cfg', 'dev_meanR']].rename(columns={'dev_meanR': 'dev_meanR_2x'})
    a = a.merge(b, on=['inst', 'session', 'strategy', 'cfg'], how='left')
    p = [R.pval(t, n) / 2 if (n or 0) > 2 and np.isfinite(t) and t > 0 else 1.0 for t, n in zip(a['dev_t'], a['dev_n'])]
    a['dev_p1'] = p
    a['bh_q'] = R.bh(np.array(p))
    # neighbours (ORB): one step in range length or target, everything else equal
    key = {(r.inst, r.session, r.entry, r.filter, r.m, r.rr): r.dev_meanR for r in a[a['strategy'] == 'orb'].itertuples()}
    nb = []
    for r in a.itertuples():
        if r.strategy != 'orb':
            nb.append(np.nan); continue
        v = []
        i = ORB_M.index(r.m)
        for j in (i - 1, i + 1):
            if 0 <= j < len(ORB_M):
                v.append(key.get((r.inst, r.session, r.entry, r.filter, ORB_M[j], r.rr)))
        k = ORB_RR.index(r.rr)
        for j in (k - 1, k + 1):
            if 0 <= j < len(ORB_RR):
                v.append(key.get((r.inst, r.session, r.entry, r.filter, r.m, ORB_RR[j])))
        v = [x for x in v if x is not None and np.isfinite(x)]
        nb.append(float(np.median(v)) if v else np.nan)
    a['neighbour_median_dev_R'] = nb
    a['dev_pass'] = ((a['dev_n'] >= 300) & (a['bh_q'] < 0.05) & (a['dev_meanR'] > 0) & (a['dev_meanR_2x'] > 0)
                     & ((a['strategy'] == 'noise') | (a['neighbour_median_dev_R'] > 0)))
    a['conf_consistent'] = a['dev_pass'] & (a['conf_meanR'] > 0)
    return a


def digest(A: pd.DataFrame) -> dict:
    cols = ['inst', 'session', 'strategy', 'cfg', 'dev_n', 'dev_meanR', 'dev_t', 'bh_q', 'dev_meanR_2x', 'conf_n',
            'conf_meanR', 'conf_t', 'conf_pf', 'dev_pf', 'dev_wr', 'conf_wr', 'dev_usd_per_trade', 'conf_usd_per_trade']
    r = lambda df: json.loads(df[cols].round(4).to_json(orient='records'))
    out = dict(cells=int(len(A)), dev_pass=int(A['dev_pass'].sum()), conf_consistent=int(A['conf_consistent'].sum()),
               passers=r(A[A['dev_pass']].sort_values('dev_t', ascending=False).head(40)),
               top_dev_t=r(A.sort_values('dev_t', ascending=False).head(25)),
               noise_by_session=r(A[A['strategy'] == 'noise'].sort_values(['inst', 'session'])),
               orb_best_per_inst_session=r(A[A['strategy'] == 'orb'].sort_values('dev_t', ascending=False)
                                         .groupby(['inst', 'session']).head(1).sort_values(['inst', 'session'])),
               orb_median_devR_by_session=A[A['strategy'] == 'orb'].groupby('session')['dev_meanR'].median().round(4).to_dict(),
               orb_share_dev_positive_by_session=A[A['strategy'] == 'orb'].groupby('session')['dev_meanR'].apply(lambda s: round(float((s > 0).mean()), 3)).to_dict())
    return out


def main():
    where = sys.argv[1] if len(sys.argv) > 1 else 'cloud'
    rows = []
    if where == 'cloud':
        for sym, cost_sym, view in (('BTCUSD', 'BTCUSD', 'futures'), ('ETHUSD', 'ETHUSD', 'futures'), ('SOLUSD', 'SOLUSD', 'crypto_spot')):
            p = MD.ROOT / f'{sym}.parquet'
            if p.exists():
                df = resample5(load_alpaca_1m(sym))
                rows += run_instrument(f'{sym}_alpaca', df, cost_sym, view)
        # US ETFs: only the NY sub-sessions with real liquidity (pre-market is thin; spreads wider)
        ny = {k: v for k, v in SESSIONS.items() if k.startswith('ny_')}
        for sym in ('QQQ', 'SPY'):
            df = resample5(load_alpaca_1m(sym))
            rows += run_instrument(sym, df, sym, 'futures', ny)
    else:
        exp, bdir = Path(sys.argv[2]).expanduser(), Path(sys.argv[3]).expanduser()
        for sym in ('NSXUSD', 'SPXUSD', 'XAUUSD', 'WTIUSD', 'EURUSD', 'GBPUSD', 'USDJPY'):
            p = exp / 'hist5' / f'{sym}.parquet'
            if p.exists():
                rows += run_instrument(sym, load_hist5(p), sym, 'futures')
                print(sym, 'done', flush=True)
        for sym, cost_sym, view in (('BTCUSDT', 'BTCUSD', 'futures'), ('ETHUSDT', 'ETHUSD', 'futures'), ('SOLUSDT', 'SOLUSD', 'crypto_spot')):
            if list(bdir.glob(f'{sym}*.parquet')):
                rows += run_instrument(f'{sym}_binance', load_binance(bdir, sym), cost_sym, view)
                print(sym, 'done', flush=True)
    T = pd.DataFrame(rows)
    A = judge(T)
    A.to_csv(OUT / f'sessions_{where}.csv', index=False)
    dg = digest(A)
    json.dump(dg, open(OUT / f'sessions_{where}_digest.json', 'w'), default=str)
    print(json.dumps({k: dg[k] for k in ('cells', 'dev_pass', 'conf_consistent')}))


if __name__ == '__main__':
    main()

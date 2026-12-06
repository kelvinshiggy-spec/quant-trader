"""Shared research helpers: instrument cost specs, running the engine on a dataset, trade frames, statistics."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import data as MD
from . import engine as E

# --------------------------------------------------------------------------- instruments
# ratio = futures points per 1.00 of the traded series; tick in futures points; usd_pt = $ per point per micro;
# comm = round-turn $ per micro (IBKR what-if 2026-12-06 x2 / Topstep official table 2026-12-06)
FUT = {
    'QQQ': dict(fut='MNQ', mini='NQ', ratio=41.0, tick=0.25, usd_pt=2.0, mini_usd_pt=20.0, comm_ibkr=1.22, comm_ts=1.22, comm_mini_ts=3.78, label='ETF proxy'),
    'SPY': dict(fut='MES', mini='ES', ratio=10.0, tick=0.25, usd_pt=5.0, mini_usd_pt=50.0, comm_ibkr=1.22, comm_ts=1.22, comm_mini_ts=3.78, label='ETF proxy'),
    'DIA': dict(fut='MYM', mini='YM', ratio=100.0, tick=1.0, usd_pt=0.5, mini_usd_pt=5.0, comm_ibkr=1.22, comm_ts=1.22, comm_mini_ts=3.78, label='ETF proxy'),
    'IWM': dict(fut='M2K', mini='RTY', ratio=10.0, tick=0.1, usd_pt=5.0, mini_usd_pt=50.0, comm_ibkr=1.22, comm_ts=1.22, comm_mini_ts=3.78, label='ETF proxy'),
    'GLD': dict(fut='MGC', mini='GC', ratio=10.9, tick=0.1, usd_pt=10.0, mini_usd_pt=100.0, comm_ibkr=1.50, comm_ts=1.92, comm_mini_ts=4.32, label='ETF proxy'),
    'SLV': dict(fut='SIL', mini='SI', ratio=1.09, tick=0.005, usd_pt=1000.0, mini_usd_pt=5000.0, comm_ibkr=1.50, comm_ts=1.92, comm_mini_ts=4.32, label='ETF proxy'),
    # 24-hour CFD / FX / crypto series (prices are already in futures points)
    'NSXUSD': dict(fut='MNQ', mini='NQ', ratio=1.0, tick=0.25, usd_pt=2.0, mini_usd_pt=20.0, comm_ibkr=1.22, comm_ts=1.22, comm_mini_ts=3.78, label='CFD proxy'),
    'SPXUSD': dict(fut='MES', mini='ES', ratio=1.0, tick=0.25, usd_pt=5.0, mini_usd_pt=50.0, comm_ibkr=1.22, comm_ts=1.22, comm_mini_ts=3.78, label='CFD proxy'),
    'XAUUSD': dict(fut='MGC', mini='GC', ratio=1.0, tick=0.1, usd_pt=10.0, mini_usd_pt=100.0, comm_ibkr=1.50, comm_ts=1.92, comm_mini_ts=4.32, label='spot proxy'),
    'WTIUSD': dict(fut='MCL', mini='CL', ratio=1.0, tick=0.01, usd_pt=100.0, mini_usd_pt=1000.0, comm_ibkr=1.72, comm_ts=1.72, comm_mini_ts=4.02, label='spot proxy'),
    'EURUSD': dict(fut='M6E', mini='6E', ratio=1.0, tick=0.0001, usd_pt=12500.0, mini_usd_pt=125000.0, comm_ibkr=0.80, comm_ts=1.22, comm_mini_ts=3.78, label='spot FX proxy'),
    'GBPUSD': dict(fut='M6B', mini='6B', ratio=1.0, tick=0.0001, usd_pt=6250.0, mini_usd_pt=62500.0, comm_ibkr=0.80, comm_ts=1.22, comm_mini_ts=3.78, label='spot FX proxy'),
    'USDJPY': dict(fut='6J', mini='6J', ratio=1.0, tick=0.005, usd_pt=833.0, mini_usd_pt=833.0, comm_ibkr=2.24, comm_ts=3.78, comm_mini_ts=3.78, label='spot FX proxy (JPY quoted per USD)'),
    'BTCUSD': dict(fut='MBT', mini='BTC', ratio=1.0, tick=5.0, usd_pt=0.1, mini_usd_pt=5.0, comm_ibkr=2.82, comm_ts=2.82, comm_mini_ts=2.82, label='crypto spot proxy'),
    'ETHUSD': dict(fut='MET', mini='ETH', ratio=1.0, tick=0.5, usd_pt=0.1, mini_usd_pt=50.0, comm_ibkr=1.50, comm_ts=1.50, comm_mini_ts=1.50, label='crypto spot proxy'),
}
ETF_HS = {'SPY': 0.009, 'QQQ': 0.018, 'GLD': 0.026}       # measured half-spreads ($), others 0.03
STOCK_BPS = 2.0e-4
CRYPTO_SPOT_SIDE = 0.0027


def cost(sym: str, view: str = 'futures', price: float | None = None) -> tuple[float, float, float]:
    """(half spread, stop-slip tick, commission $ per round turn per unit-of-account) in the series' price units.
    futures view: commission is per micro and is applied in $ later; etf/stock view: per share in price units."""
    if view == 'futures' and sym in FUT:
        f = FUT[sym]
        tk = f['tick'] / f['ratio']
        return 0.5 * tk, tk, f['comm_ibkr']
    if view == 'crypto_spot':
        return CRYPTO_SPOT_SIDE * (price or 1.0), 0.0, 0.0
    if sym in ETF_HS or sym in ('IWM', 'DIA', 'SLV', 'USO', 'TLT', 'XLK', 'SMH', 'FXE', 'FXY', 'UUP'):
        hs = ETF_HS.get(sym, 0.03)
        return hs, hs, 0.0
    return STOCK_BPS * (price or 100.0), STOCK_BPS * (price or 100.0), 0.0


# --------------------------------------------------------------------------- running
def frame(D: dict, T: np.ndarray, sym: str, view: str, comm_rt: float, strategy: str) -> pd.DataFrame:
    """Trade matrix -> DataFrame with net R, $ per micro (dollars of the day and today's-price scaled)."""
    if len(T) == 0:
        return pd.DataFrame()
    s = T[:, E.F_SESS].astype(int)
    X = pd.DataFrame(dict(sess=s, date=pd.to_datetime(pd.Series(D['days'][s])).values, side=T[:, E.F_SIDE].astype(int),
                          eb=T[:, E.F_EB].astype(int), xb=T[:, E.F_XB].astype(int), entry=T[:, E.F_EP], exit=T[:, E.F_XP],
                          risk=T[:, E.F_RISK], pnl=T[:, E.F_PNL], mae=T[:, E.F_MAE], mfe=T[:, E.F_MFE],
                          why=T[:, E.F_WHY].astype(int), partial=T[:, E.F_PART]))
    X['strategy'] = strategy; X['sym'] = sym
    X['hold_min'] = (X['xb'] - X['eb']) * D['bar_min']
    X['entry_min'] = X['eb'] * D['bar_min']                       # minutes after the session open
    X['R'] = np.where(X['risk'] > 0, X['pnl'] / X['risk'], np.nan)
    X['ret_bps'] = 1e4 * X['pnl'] / X['entry']
    if view == 'futures' and sym in FUT:
        f = FUT[sym]
        usd = f['ratio'] * f['usd_pt']
        last = float(D['c'][-1, -1])
        X['usd'] = X['pnl'] * usd - comm_rt                        # $ per micro, dollars of the day
        X['scale_now'] = last / X['entry']
        X['usd_now'] = X['pnl'] * usd * X['scale_now'] - comm_rt   # today's contract value
        X['risk_usd_now'] = X['risk'] * usd * X['scale_now'] + comm_rt
        X['mae_usd_now'] = np.minimum(X['mae'], 0) * usd * X['scale_now'] - comm_rt
        X['mfe_usd_now'] = X['mfe'] * usd * X['scale_now'] - comm_rt
        X['R_net'] = X['usd_now'] / X['risk_usd_now'].where(X['risk_usd_now'] > comm_rt)
        X['risk_usd'] = X['risk'] * usd + comm_rt                 # dollars of the day
        X['mae_usd'] = np.minimum(X['mae'], 0) * usd - comm_rt
        X['mfe_usd'] = X['mfe'] * usd - comm_rt
    else:
        X['usd'] = X['pnl']                                        # per share / unit
        X['R_net'] = X['R']
    return X


def run_noise(D, sym, view='futures', cost_mult=1.0, seed=0, allow=None, **kw) -> pd.DataFrame:
    hs, tk, comm = cost(sym, view, float(np.nanmedian(D['c'][:, 0])))
    n = len(D['days'])
    allow = np.full(n, 2, np.int64) if allow is None else allow.astype(np.int64)
    rv = kw.pop('rvol_mat', np.zeros((1, 1), np.bool_))
    if view in ('stock', 'crypto_spot'):
        hs = None
    P = E.noise_params(**kw)
    if hs is None:      # proportional costs: run in returns space by scaling with the session open
        hs_, tk_ = 0.0, 0.0
    else:
        hs_, tk_ = hs * cost_mult, tk * cost_mult
    T = E.noise_kernel(D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['sig'], D['prev_ref'], D['ok'], allow,
                       np.nan_to_num(D['atr']), rv, P, hs_, tk_, seed)
    X = frame(D, T, sym, view, comm * cost_mult, 'noise')
    if hs is None and len(X):
        rate = (CRYPTO_SPOT_SIDE if view == 'crypto_spot' else STOCK_BPS) * cost_mult
        c = rate * (X['entry'] + X['exit'])
        X['pnl'] -= c; X['usd'] = X['pnl']; X['R'] = X['pnl'] / X['risk'].where(X['risk'] > 0); X['R_net'] = X['R']
        X['ret_bps'] = 1e4 * X['pnl'] / X['entry']
    return X


def run_orb(D, sym, view='futures', cost_mult=1.0, seed=0, allow=None, feat=None, **kw) -> pd.DataFrame:
    hs, tk, comm = cost(sym, view, float(np.nanmedian(D['c'][:, 0])))
    n = len(D['days'])
    allow = np.full(n, 2, np.int64) if allow is None else allow.astype(np.int64)
    P = E.orb_params(**kw)
    if feat is None:
        feat = MD.orb_features(D, int(P[E.O_M]))
    prop = view in ('stock', 'crypto_spot')
    T = E.orb_kernel(D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['prev_ref'], D['ok'], allow,
                     np.nan_to_num(D['atr']), feat, P, 0.0 if prop else hs * cost_mult, 0.0 if prop else tk * cost_mult, seed)
    X = frame(D, T, sym, view, comm * cost_mult, 'orb')
    if prop and len(X):
        rate = (CRYPTO_SPOT_SIDE if view == 'crypto_spot' else STOCK_BPS) * cost_mult
        c = rate * (X['entry'] + X['exit'])
        X['pnl'] -= c; X['usd'] = X['pnl']; X['R'] = X['pnl'] / X['risk'].where(X['risk'] > 0); X['R_net'] = X['R']
        X['ret_bps'] = 1e4 * X['pnl'] / X['entry']
    return X


# --------------------------------------------------------------------------- statistics
def tstat(x) -> float:
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if len(x) < 3 or x.std(ddof=1) == 0:
        return float('nan')
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def pval(t, n) -> float:
    from scipy import stats
    if not np.isfinite(t) or n < 3:
        return float('nan')
    return float(2 * stats.t.sf(abs(t), n - 1))


def max_dd(x) -> float:
    c = np.cumsum(np.asarray(x, float))
    return float((c - np.maximum.accumulate(np.r_[0.0, c])[1:]).min()) if len(c) else 0.0


def max_consec_losses(x) -> int:
    m = k = 0
    for v in x:
        k = k + 1 if v < 0 else 0
        m = max(m, k)
    return m


def summary(X: pd.DataFrame, col: str = 'R_net', usd: str = 'usd_now') -> dict:
    if X is None or len(X) == 0:
        return dict(n=0)
    r = X[col].to_numpy(float); r = r[np.isfinite(r)]
    u = X[usd].to_numpy(float) if usd in X else X['usd'].to_numpy(float)
    wins, losses = u[u > 0], u[u < 0]
    pf = float(wins.sum() / -losses.sum()) if len(losses) and losses.sum() < 0 else float('inf')
    t = tstat(r)
    days = X.groupby('date')[usd if usd in X else 'usd'].sum()
    avg_w = float(wins.mean()) if len(wins) else 0.0
    avg_l = float(losses.mean()) if len(losses) else 0.0
    be_wr = (-avg_l / (avg_w - avg_l)) if avg_w > 0 and avg_l < 0 else float('nan')
    return dict(n=int(len(X)), days_traded=int(days.size), win_rate=round(float((u > 0).mean()), 4),
                mean_R=round(float(r.mean()), 4) if len(r) else None, t=round(t, 2) if np.isfinite(t) else None,
                p=pval(t, len(r)), pf=round(pf, 3), mean_usd=round(float(u.mean()), 2), net_usd=round(float(u.sum()), 0),
                avg_win=round(avg_w, 2), avg_loss=round(avg_l, 2),
                realised_rr=round(avg_w / -avg_l, 2) if avg_l < 0 else None,
                breakeven_wr=round(be_wr, 4) if np.isfinite(be_wr) else None,
                max_dd_usd=round(max_dd(days.to_numpy()), 0), max_consec_losses=max_consec_losses(u),
                avg_hold_min=round(float(X['hold_min'].mean()), 1),
                stop_rate=round(float(X['why'].isin([1]).mean()), 3), target_rate=round(float((X['why'] == 2).mean()), 3),
                trail_be_rate=round(float((X['why'] == 5).mean()), 3),
                mfe_R=round(float((X['mfe'] / X['risk']).replace([np.inf, -np.inf], np.nan).mean()), 3) if 'mfe' in X else None,
                mae_R=round(float((X['mae'] / X['risk']).replace([np.inf, -np.inf], np.nan).mean()), 3) if 'mae' in X else None,
                bps=round(float(X['ret_bps'].mean()), 2))


def boot_ci(x, n=2000, seed=1, block=1):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if len(x) < 10:
        return (None, None)
    rng = np.random.default_rng(seed)
    if block <= 1:
        m = rng.choice(x, (n, len(x))).mean(1)
    else:
        nb = int(np.ceil(len(x) / block))
        st = rng.integers(0, len(x) - block, (n, nb))
        idx = (st[:, :, None] + np.arange(block)).reshape(n, -1)[:, :len(x)]
        m = x[idx].mean(1)
    return (round(float(np.quantile(m, 0.05)), 4), round(float(np.quantile(m, 0.95)), 4))


def bh(p):
    p = np.asarray(p, float); n = len(p)
    o = np.argsort(np.where(np.isfinite(p), p, 1.0))
    q = np.empty(n); prev = 1.0
    for rank, idx in reversed(list(enumerate(o, 1))):
        v = min(prev, (p[idx] if np.isfinite(p[idx]) else 1.0) * n / rank)
        q[idx] = v; prev = v
    return q


def holm(p):
    p = np.asarray(p, float); n = len(p)
    o = np.argsort(np.where(np.isfinite(p), p, 1.0))
    q = np.empty(n); run = 0.0
    for k, idx in enumerate(o):
        run = max(run, min(1.0, (p[idx] if np.isfinite(p[idx]) else 1.0) * (n - k)))
        q[idx] = run
    return q


DEV_END = np.datetime64('2023-01-01')
CONF_END = np.datetime64('2026-12-01')


def split(X):
    d = X['date'].values
    return X[d < DEV_END], X[(d >= DEV_END) & (d < CONF_END)], X[d >= CONF_END]

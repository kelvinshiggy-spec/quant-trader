"""Extended noise-area engine (signal + exits) for the master run. Champion = default parameters.
Day-level masks are computed causally outside (allow[i]: 0 skip day, 1 long only, -1 short only, 2 both)."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
from numba import njit
sys.path.insert(0, '.')
from qt.propsys.sim import load

INST = {'QQQ': ('MNQ', 82.0, 0.125 / 41.0, 0.25 / 41.0), 'SPY': ('MES', 50.0, 0.125 / 10.0, 0.25 / 10.0),
        'GLD': ('MGC', 109.0, 0.05 / 10.9, 0.10 / 10.9)}
COMM = 1.24
BASE = dict(stop_k=2.0, tgt_k=3.0, be_k=0.0, trail_k=0.0, first=29, last=359, tex=390, min_ex=0.0, rs=False, rand=0)


@njit(cache=True)
def kernel(o, h, l, c, v, tp, sig, pc, ok, allow, rsr, stop_k, tgt_k, be_k, trail_k, first, last, tex, min_ex,
           use_rs, rand, seed, hs, tick):
    np.random.seed(seed)
    n = o.shape[0]
    pnl = np.zeros(n); worst = np.zeros(n); best = np.zeros(n); legs = np.zeros(n, np.int64)
    for i in range(n):
        if not ok[i] or allow[i] == 0:
            continue
        op = o[i, 0]; prev = pc[i]
        hi_b = max(op, prev); lo_b = min(op, prev)
        cv = 0.0; ctv = 0.0; vw_prev = op
        pos = 0; ent = 0.0; stp = 0.0; tgt = 0.0; w = 0.0; fav = 0.0
        real = 0.0; wmin = 0.0; wmax = 0.0
        for t in range(390):
            if t >= 30 and t <= 360 and (t - 30) % 30 == 0:
                d = t - 1; px = c[i, d]
                ub = hi_b * (1 + sig[i, d]); lb = lo_b * (1 - sig[i, d]); vw = vw_prev
                if (pos == 1 and px < max(ub, vw)) or (pos == -1 and px > min(lb, vw)):
                    real += pos * (o[i, t] - ent) - hs; pos = 0
                if pos == 0 and d >= first and d <= last and t < tex:
                    s = 1 if px > ub else (-1 if px < lb else 0)
                    if s == 1 and px < vw:
                        s = 0
                    if s == -1 and px > vw:
                        s = 0
                    if s != 0 and min_ex > 0:
                        bw = sig[i, d] * px
                        if (s == 1 and px - ub < min_ex * bw) or (s == -1 and lb - px < min_ex * bw):
                            s = 0
                    if s != 0 and (allow[i] == 1 or allow[i] == -1) and s != allow[i]:
                        s = 0
                    if s != 0 and use_rs and s * rsr[i, d] <= 0:
                        s = 0
                    if s != 0 and rand == 1:
                        s = 1 if np.random.random() < 0.5 else -1
                    if s != 0:
                        pos = s; ent = o[i, t]; real -= hs; legs[i] += 1
                        w = sig[i, d] * ent; fav = 0.0
                        stp = ent - s * stop_k * w
                        tgt = ent + s * tgt_k * w if tgt_k > 0 else 0.0
            if pos != 0 and t >= tex:
                real += pos * (o[i, t] - ent) - hs; pos = 0
            if pos != 0:
                if (pos == 1 and l[i, t] <= stp) or (pos == -1 and h[i, t] >= stp):
                    fill = min(o[i, t], stp) if pos == 1 else max(o[i, t], stp)
                    real += pos * (fill - ent) - hs - tick; pos = 0
                elif tgt_k > 0 and ((pos == 1 and h[i, t] > tgt + tick) or (pos == -1 and l[i, t] < tgt - tick)):
                    fill = max(o[i, t], tgt) if pos == 1 else min(o[i, t], tgt)
                    real += pos * (fill - ent); pos = 0
            if pos != 0:
                # update protective stop AFTER this bar (applies from the next bar: no look-ahead inside the bar)
                fav = max(fav, pos * ((h[i, t] if pos == 1 else l[i, t]) - ent))
                if be_k > 0 and fav >= be_k * w:
                    stp = max(stp, ent) if pos == 1 else min(stp, ent)
                if trail_k > 0:
                    ts = ent + pos * (fav - trail_k * w)
                    stp = max(stp, ts) if pos == 1 else min(stp, ts)
                adv = l[i, t] if pos == 1 else h[i, t]
                fv = h[i, t] if pos == 1 else l[i, t]
                wmin = min(wmin, real + pos * (adv - ent) - hs); wmax = max(wmax, real + pos * (fv - ent) - hs)
            else:
                wmin = min(wmin, real); wmax = max(wmax, real)
            cv += v[i, t]; ctv += tp[i, t] * v[i, t]
            vw_prev = ctv / cv if cv > 0 else c[i, t]
        if pos != 0:
            real += pos * (c[i, 389] - ent) - hs
        pnl[i] = real; worst[i] = min(wmin, real); best[i] = max(wmax, real)
    return pnl, worst, best, legs


_D = {}


def data(sym):
    if sym not in _D:
        D = load(sym)
        days = pd.to_datetime(pd.Series(D['days']))
        cal = json.load(open('qt/core/config/econ_calendar.json'))
        ds = days.dt.strftime('%Y-%m-%d')
        D['fomc'] = ds.isin(cal['FOMC']).to_numpy()
        D['macro'] = (ds.isin(cal['CPI']) | ds.isin(cal['NFP'])).to_numpy()
        D['gap'] = np.abs(D['o'][:, 0] / D['prev_close'] - 1)
        cl = pd.Series(D['c'][:, 389])
        D['sma20_prev'] = cl.rolling(20).mean().shift(1).to_numpy()      # known before the open
        D['up_trend'] = D['prev_close'] > D['sma20_prev']
        _D[sym] = D
    return _D[sym]


def rel_strength(sym='QQQ', other='SPY'):
    A, B = data(sym), data(other)
    a = pd.DataFrame(A['c'] / A['o'][:, :1] - 1, index=A['days'])
    b = pd.DataFrame(B['c'] / B['o'][:, :1] - 1, index=B['days']).reindex(a.index)
    return (a - b).fillna(0.0).to_numpy()


def masks(D, flt):
    allow = np.full(len(D['days']), 2, np.int64)
    skip = np.zeros(len(allow), bool)
    if 'F1' in flt: skip |= D['fomc']
    if 'F2' in flt: skip |= D['macro']
    if 'F3' in flt: skip |= D['volpct'] < 0.33
    if 'F4' in flt: skip |= D['volpct'] > 0.90
    if 'F5' in flt: skip |= D['gap'] > 0.01
    allow[skip] = 0
    if 'F6' in flt:
        allow = np.where(allow == 0, 0, np.where(D['up_trend'], 1, -1))
    if 'F11' in flt: allow = np.where(allow == 0, 0, np.where(allow == -1, 0, 1))
    if 'F12' in flt: allow = np.where(allow == 0, 0, np.where(allow == 1, 0, -1))
    return allow


def params(flt):
    p = dict(BASE)
    if 'F8' in flt: p['min_ex'] = 0.25
    if 'F9' in flt: p['first'] = 59
    if 'F10' in flt: p['last'] = 269
    if 'F7' in flt: p['rs'] = True
    if 'X1' in flt: p['be_k'] = 1.0
    if 'X2' in flt: p['trail_k'] = 2.0
    if 'X3' in flt: p['tex'] = 330
    if 'X4' in flt: p['tgt_k'] = 2.0
    if 'X5' in flt: p['stop_k'] = 1.5
    return p


CANDS = ['F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'X1', 'X2', 'X3', 'X4', 'X5']
_RS = {}


def run(sym='QQQ', flt=(), cost=1.0, rand=0, seed=0):
    D = data(sym)
    p = params(flt); allow = masks(D, flt)
    if p['rs']:
        if sym not in _RS:
            _RS[sym] = rel_strength(sym, 'SPY' if sym != 'SPY' else 'QQQ')
        rsr = _RS[sym]
    else:
        rsr = np.zeros((1, 1))
    _, mult, hs, tick = INST[sym]
    r = kernel(D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['sig'], D['prev_close'], D['ok'], allow, rsr,
               p['stop_k'], p['tgt_k'], p['be_k'], p['trail_k'], p['first'], p['last'], p['tex'], p['min_ex'],
               p['rs'], rand, seed, hs * cost, tick * cost)
    S = pd.DataFrame(dict(date=pd.to_datetime(pd.Series(D['days'])), pnl=r[0], worst=r[1], best=r[2], legs=r[3]))
    S = S[D['ok']].reset_index(drop=True)
    S['usd'] = S['pnl'] * mult - COMM * cost * S['legs']
    S['usd_worst'] = np.minimum(S['worst'], S['pnl']) * mult - COMM * cost * S['legs']
    S['usd_best'] = np.maximum(S['best'], S['pnl']) * mult - COMM * cost * S['legs']
    return S


if __name__ == '__main__':
    from qt.propsys.sim import simulate
    from qt.master.champion import CHAMPION
    D = load('QQQ')
    a = simulate(D, CHAMPION); b = run('QQQ')
    print('champion reproduced, max diff', float(np.abs(a['pnl'].to_numpy() - b['pnl'].to_numpy()).max()))

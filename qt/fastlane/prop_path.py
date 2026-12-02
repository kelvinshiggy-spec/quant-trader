"""Prop replay for S3 noise area with intraday worst/best unrealised P&L (minute closes), so a trailing-drawdown breach
inside the day counts. Sizing sensitivity (disclosed as post-hoc, the strategy rules are unchanged): risk unit =
trailing-20-day std of the day's $ P&L per micro (causal), contracts = floor(frac * max drawdown / unit), cap 50.
Coin baseline: same days, random direction (P&L and the intraday path mirrored)."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.fastlane.run import mats, HS, MULT

RULES = {  # target, trailing max loss (EOD), daily loss limit, consistency (best day <= x * profit), max micros
    'Topstep50K': (3000, 2000, 1000, 0.50, 50),
    'NoDLL50K': (3000, 2000, None, None, 50),
}
DAYS = 60


def noise_path(sym):
    days, M, full = mats(sym)
    c, o, v, tp = M['c'], M['o'], M['v'], M['tp']
    hs = HS[sym]
    rows = []
    for i in range(15, len(days)):
        if not full[i]:
            continue
        sig = np.mean(np.abs(c[i - 14:i] / o[i - 14:i, :1] - 1), 0)
        op, pc = o[i, 0], c[i - 1, 389]
        ub, lb = max(op, pc) * (1 + sig), min(op, pc) * (1 - sig)
        vw = np.cumsum(tp[i] * v[i]) / np.maximum(np.cumsum(v[i]), 1)
        pos = np.zeros(390); legs = []
        p, ent, et = 0, 0.0, 0
        for t in range(29, 360, 30):
            px = c[i, t]
            if p == 1 and px < max(ub[t], vw[t]) or p == -1 and px > min(lb[t], vw[t]):
                legs.append((p, et, ent, t + 1, o[i, t + 1])); p = 0
            if p == 0:
                s = 1 if px > ub[t] else (-1 if px < lb[t] else 0)
                if s:
                    p, ent, et = s, o[i, t + 1], t + 1
        if p:
            legs.append((p, et, ent, 389, c[i, 389]))
        if not legs:
            continue
        # cumulative realised + unrealised path in $/share, costs charged at entry and exit
        path = np.zeros(390)
        real = 0.0
        for (s, a, e, b, x) in legs:
            path[a:b] += s * (c[i, a:b] - e) - hs
            real += s * (x - e) - 2 * hs
            path[b:] += s * (x - e) - 2 * hs
        rows.append(dict(date=days[i], pnl=real, worst=min(path.min(), real), best=max(path.max(), real),
                         gross_abs=abs(real + 2 * hs * len(legs)), n=len(legs)))
    return pd.DataFrame(rows)


def run_seq(seq, rule, coin_rng=None):
    target, mdd, dll, cons, maxc = rule
    bal = peak = 0.0; floor = -mdd; best = 0.0; nd = 0
    for i, (n, pnl, worst, best_) in enumerate(seq[:DAYS]):
        if coin_rng is not None and coin_rng.random() < 0.5:
            pnl, worst = -pnl, -best_
        if n <= 0:
            continue
        nd += 1
        dp, w = n * pnl, n * worst
        if dll is not None and w <= -dll:
            dp = -dll
        if bal + min(w, dp) <= floor:
            return 'fail', i + 1
        bal += dp; best = max(best, dp); peak = max(peak, bal)
        floor = min(max(floor, peak - mdd), 0.0)
        if bal >= target and nd >= 2 and (cons is None or best <= cons * bal):
            return 'pass', i + 1
    return 'timeout', DAYS


def replay(g, window, rule, frac, coin=False, seed=7):
    g = g[(g['date'] >= window[0]) & (g['date'] <= window[1])]
    seq = list(zip(g['n_c'] if False else g['unit'], g['pnl_m'], g['worst_m'], g['best_m']))
    rng = np.random.default_rng(seed) if coin else None
    out = []
    for s in range(0, len(seq) - DAYS // 2):
        sub = [(min(int(frac * rule[1] // u), rule[4]) if u > 0 else 0, p, w, b) for (u, p, w, b) in seq[s:]]
        out.append(run_seq(sub, rule, rng))
    st = pd.Series([o[0] for o in out]); dd = pd.Series([o[1] for o in out])
    return dict(pass_=round(float((st == 'pass').mean()), 3), fail=round(float((st == 'fail').mean()), 3),
                med_days_to_pass=float(dd[st == 'pass'].median()) if (st == 'pass').any() else None)


if __name__ == '__main__':
    W = {'2017-23': (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2023-12-31').date()),
         '2024-26': (pd.Timestamp('2024-01-01').date(), pd.Timestamp('2026-12-31').date())}
    res = []
    for sym in ('QQQ', 'SPY'):
        g = noise_path(sym)
        m = MULT[sym] 
        g['pnl_m'] = g['pnl'] * m - 1.24 * g['n']; g['worst_m'] = g['worst'] * m - 1.24 * g['n']; g['best_m'] = g['best'] * m - 1.24 * g['n']
        g['unit'] = (g['pnl'] * m).rolling(20, min_periods=10).std().shift(1)
        g = g.dropna(subset=['unit'])
        for rn, rule in RULES.items():
            for frac in (0.10, 0.20, 0.30, 0.40):
                for wn, w in W.items():
                    a = replay(g, w, rule, frac); b = replay(g, w, rule, frac, coin=True)
                    r = dict(sym=sym, rules=rn, frac=frac, window=wn, **a, coin_pass=b['pass_'], coin_fail=b['fail'])
                    res.append(r); print(r, flush=True)
    json.dump(res, open('data/fl/prop_path.json', 'w'), indent=1)

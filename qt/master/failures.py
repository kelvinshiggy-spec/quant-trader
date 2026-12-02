"""Failure attribution for the frozen champion: counterfactual single-factor removal + descriptive tags.
A counterfactual 'fixes' a non-passed challenge if removing only that factor turns it into a pass (same start day,
same day sequence). Funded: a counterfactual fixes a funded failure if the account then survives 120 days."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate, USD, COMM
from qt.propsys.prop import FIRMS
from qt.master.champion import CHAMPION

SIZING = {'Topstep50K': 0.2, 'Tradeify50K': 0.3}


def inputs(S, comm=COMM):
    P = (S['pnl'] * USD - comm * S['legs']).to_numpy()
    W = (np.minimum(S['worst'], S['pnl']) * USD - comm * S['legs']).to_numpy()
    tr = pd.Series(P)[S['legs'].to_numpy() > 0]
    U = tr.rolling(20, min_periods=10).std().shift(1).reindex(range(len(P))).ffill().to_numpy()
    return P, W, U


def contracts(risk, u, maxc, frac):
    if not (u > 0) or not np.isfinite(u):
        return 1.0
    if frac:
        return min(risk / u, maxc)
    return float(max(1, min(int(np.floor(risk / u + 0.5)), maxc)))


def challenge(P, W, U, s, end, R, f, hz=60, intraday=True, dll=None, cons=None, frac=False, mult=1.0, trailing=True):
    dll = R['dll'] if dll is None else dll
    cons = R['cons'] if cons is None else cons
    bal = peak = best = 0.0; nd = 0; streak = 0; reached = False; hist = []
    for k in range(hz):
        i = s + k
        if i >= end:
            return dict(status='timeout', k=k, peak=peak, bal=bal, reached=reached, hist=hist)
        p, w = P[i], W[i]
        if p == 0 and w == 0:
            continue
        floor = min(peak - R['mdd'], 0.0) if trailing else -R['mdd']
        nc = contracts(f * R['mdd'], U[i], R['maxc'], frac) * mult
        dp, dw = nc * p, nc * w
        if dll and dw <= -dll:
            dp = dw = -dll
        hist.append((i, nc, dp, dw))
        if (intraday and bal + dw <= floor) or bal + dp <= floor:
            return dict(status='fail', k=k + 1, peak=peak, bal=bal, i=i, nc=nc, intraday_only=bal + dp > floor,
                        streak=streak + (dp < 0), reached=reached, hist=hist, floor=floor)
        bal += dp; nd += 1; best = max(best, dp); peak = max(peak, bal)
        streak = streak + 1 if dp < 0 else 0
        reached |= bal >= R['target']
        need = max(R['target'], best / cons) if cons else R['target']
        if bal >= need and nd >= R['min_days']:
            return dict(status='pass', k=k + 1, peak=peak, bal=bal, hist=hist)
    return dict(status='timeout', k=hz, peak=peak, bal=bal, reached=reached, hist=hist)


def funded(P, W, U, s, end, R, f, days=180, intraday=True, post=True, payouts=True, cushion=0.0, mult=1.0, frac=False):
    bal = peak = 0.0; floor = -R['mdd']; locked = False; wins = 0; paid = 0.0; alive_at = {}
    for k in range(days):
        i = s + k
        if i >= end:
            return dict(status='cut', k=k, paid=paid, alive_at=alive_at)
        p, w = P[i], W[i]
        if p or w:
            nc = contracts(f * R['mdd'], U[i], R['maxc'], frac) * mult
            dp, dw = nc * p, nc * w
            if R['f_dll'] and dw <= -R['f_dll']:
                dp = dw = -R['f_dll']
            if (intraday and bal + dw <= floor) or bal + dp <= floor:
                return dict(status='fail', k=k + 1, paid=paid, alive_at=alive_at, after_payout=locked, intraday_only=bal + dp > floor)
            bal += dp; wins += dp >= R['f_win']; peak = max(peak, bal)
            if not locked:
                floor = min(max(floor, peak - R['mdd']), 0.0)
            if payouts and wins >= R['f_wins'] and bal - cushion > 0:
                amt = min(R['f_pct'] * (bal - cushion), R['f_cap'])
                if amt >= R['f_min']:
                    bal -= amt; paid += R['f_split'] * amt; wins = 0
                    if post:
                        floor = R['f_post']; locked = True
        for m in (30, 60, 90, 120, 180):
            if k + 1 == m:
                alive_at[m] = True
    return dict(status='alive', k=days, paid=paid, alive_at=alive_at)


if __name__ == '__main__':
    D = load('QQQ')
    S = simulate(D, CHAMPION); S0 = simulate(D, CHAMPION, hs=0.0, tick=0.0)
    T = pd.read_parquet('data/fl/champion_trades.parquet')
    P, W, U = inputs(S); P0, W0, _ = inputs(S0, comm=0.0)
    dates = S['date'].to_numpy(); end = len(P)
    # day features (known after the day; descriptive only)
    o, c, h, l = D['o'], D['c'], D['h'], D['l']
    feat = pd.DataFrame({'date': D['days'], 'volpct': D['volpct'],
                         'trend_eff': np.abs(c[:, 389] - o[:, 0]) / np.maximum(h.max(1) - l.min(1), 1e-9),
                         'gap': np.abs(o[:, 0] / D['prev_close'] - 1)}).set_index('date')
    out = {}
    for firm, f in SIZING.items():
        R = FIRMS[firm]
        starts = range(0, end - 30)
        base = [challenge(P, W, U, s, end, R, f) for s in starts]
        nonpass = [j for j, r in enumerate(base) if r['status'] != 'pass']
        fails = [j for j in nonpass if base[j]['status'] == 'fail']
        touts = [j for j in nonpass if base[j]['status'] == 'timeout']
        cf = {
            'Challenge time limit (60 trading days)': dict(hz=250),
            'Unrealized intraday losses (breach before the close)': dict(intraday=False),
            'Consistency rule': dict(cons=0),
            'Daily loss limit': dict(dll=0),
            'Slippage + commissions': 'zero_cost',
            'Contract-size limitation (1-MNQ minimum / rounding)': dict(frac=True),
            'Excessive position size (half size)': dict(frac=True, mult=0.5),
            'Insufficient position size (1.5x size)': dict(frac=True, mult=1.5),
            'Trailing (vs static) drawdown': dict(trailing=False),
        }
        fixed = {}
        for lab, kw in cf.items():
            n = 0
            for j in nonpass:
                s = starts[j]
                r = challenge(P0, W0, U, s, end, R, f) if kw == 'zero_cost' else challenge(P, W, U, s, end, R, f, **kw)
                n += r['status'] == 'pass'
            fixed[lab] = n
        # descriptive tags on MLL breaches
        tags = {k: 0 for k in ['Initial drawdown breach (peak < $500)', 'Trailing breach after a cushion (peak >= $500)',
                               'Profit giveback (peak >= 50% of target)', 'Breach was intraday-only (would have closed above floor)',
                               '>= 3 consecutive losing days into the breach', 'Breach day: high volatility (top third)',
                               'Breach day: low volatility (bottom third)', 'Breach day: sideways (|close-open| < 30% of range)',
                               'Breach day: large gap (> 0.75%)', 'Breach day loss came from a stop-out',
                               'Losing legs in the 5 days before breach: false breakout (lost within 60 min)']}
        tl = T.set_index('date')
        for j in fails:
            r = base[j]; d = dates[r['i']]
            tags['Initial drawdown breach (peak < $500)'] += r['peak'] < 500
            tags['Trailing breach after a cushion (peak >= $500)'] += r['peak'] >= 500
            tags['Profit giveback (peak >= 50% of target)'] += r['peak'] >= 0.5 * R['target']
            tags['Breach was intraday-only (would have closed above floor)'] += bool(r['intraday_only'])
            tags['>= 3 consecutive losing days into the breach'] += r['streak'] >= 3
            fv = feat.loc[d]
            tags['Breach day: high volatility (top third)'] += fv['volpct'] >= 0.67
            tags['Breach day: low volatility (bottom third)'] += fv['volpct'] < 0.33
            tags['Breach day: sideways (|close-open| < 30% of range)'] += fv['trend_eff'] < 0.3
            tags['Breach day: large gap (> 0.75%)'] += fv['gap'] > 0.0075
            legs = tl.loc[[d]] if d in tl.index else tl.iloc[:0]
            tags['Breach day loss came from a stop-out'] += bool((legs['why'] == 'stop').any())
            prev = [dates[x[0]] for x in r['hist'][-5:]]
            L = tl.loc[tl.index.isin(prev)]; L = L[L['pnl'] < 0]
            tags['Losing legs in the 5 days before breach: false breakout (lost within 60 min)'] += bool(len(L) and ((L['exit_m'] - L['entry_m']) <= 60).mean() >= 0.5)
        # funded
        passes = [(starts[j], r) for j, r in enumerate(base) if r['status'] == 'pass']
        fb = [(s + r['k'], funded(P, W, U, s + r['k'], end, R, f)) for s, r in passes]
        fb = [(fs, x) for fs, x in fb if x['status'] != 'cut']
        ffail = [(fs, x) for fs, x in fb if x['status'] == 'fail']
        fcf = {'Payout-triggered loss-floor reset': dict(post=False), 'Taking payouts at all (keep everything in)': dict(payouts=False),
               'Unrealized intraday losses': dict(intraday=False), 'Position size (half size after funding)': dict(mult=0.5, frac=True),
               'Profit cushion: keep $1,000 above floor before withdrawing': dict(cushion=1000.0)}
        ffixed = {lab: sum(funded(P, W, U, fs, end, R, f, **kw)['status'] == 'alive' for fs, _ in ffail) for lab, kw in fcf.items()}
        surv = {m: round(float(np.mean([x['alive_at'].get(m, False) for _, x in fb])), 3) for m in (30, 60, 90, 120, 180)}
        out[firm] = dict(starts=len(base), passes=len(base) - len(nonpass), fails=len(fails), timeouts=len(touts),
                         timeouts_target_reached_consistency=sum(base[j]['reached'] for j in touts),
                         challenge_counterfactual_fixes=fixed, breach_tags=tags,
                         funded=dict(n=len(fb), fails=len(ffail), after_payout=sum(x['after_payout'] for _, x in ffail),
                                     survival=surv, counterfactual_fixes=ffixed))
        print(json.dumps(out[firm], indent=1, default=int), flush=True)
    json.dump(out, open('data/fl/failure_attribution.json', 'w'), indent=1, default=int)

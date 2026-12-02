"""Validation of the chosen configuration in TODAY's terms (1 MNQ at the current daily sigma), plus alternatives,
matched random entries, 1x/2x/3x costs, history replay and block-bootstrap Monte Carlo with confidence intervals."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.master.engine import run
from qt.master.risk import arrays, funded, TOPSTEP
from qt.propsys.prop import challenge as ch_nb

HZ = 250
CFGS = {  # (size, challenge f, funded f, cushion as x MLL); first = DEV-chosen
    'A: 150K, f 0.15, cushion 1x MLL (chosen)': (150, 0.15, 0.15, 1.0),
    'B: 100K, f 0.15, cushion 1x MLL': (100, 0.15, 0.15, 1.0),
    'C: 50K, f 0.20 (1 MNQ is 0.32 now), cushion 1x MLL': (50, 0.20, 0.20, 1.0),
}


def normalized(S):
    P, W, B, U = arrays(S)
    m = np.isfinite(U) & (U > 0)
    return P[m] / U[m], W[m] / U[m], B[m] / U[m], S['date'].to_numpy()[m]


def today_arrays(z, w, b, sigma, size, f):
    R = TOPSTEP[size]
    n = max(1, int(np.floor(f * R['mdd'] / sigma + 0.5)))
    return z * sigma * n, w * sigma * n, b * sigma * n, n


def run_challenges(P, W, B, size, starts, end, coin_rng=None):
    R = TOPSTEP[size]
    U = np.full(len(P), 1e12)                       # forces exactly 1 'unit' (P already scaled to contracts)
    out = []
    for s in starts:
        flip = coin_rng.random(HZ) < 0.5 if coin_rng is not None else np.zeros(HZ, bool)
        st, nd, _ = ch_nb(P, W, B, U, s, end, flip, HZ, R['target'], R['mdd'], 0.0, R['cons'], R['min_days'], 1, True, False, 0.0)
        out.append((st, nd))
    return out


def summarize(P, W, B, size, cushion_x, starts, end, fund=True, coin=False, seed=0):
    R = TOPSTEP[size]
    rng = np.random.default_rng(seed) if coin else None
    res = run_challenges(P, W, B, size, starts, end, rng)
    keep = [(s, st, nd) for s, (st, nd) in zip(starts, res) if not (st == 2 and s + nd >= end and nd < HZ)]
    st = np.array([k[1] for k in keep]); nd = np.array([k[2] for k in keep])
    fees = R['fee'] * np.ceil(np.maximum(nd, 1) / 21) + R['act'] * (st == 1)
    o = dict(n=len(st), pass_rate=float((st == 1).mean()), fail=float((st == 0).mean()), timeout=float((st == 2).mean()),
             med_days_pass=float(np.median(nd[st == 1])) if (st == 1).any() else None, fees=float(fees.mean()))
    if fund and (st == 1).any():
        U = np.full(len(P), 1e12)
        Rf = dict(R); Rf['maxc'] = 1
        alive, pays = [], []
        for (s, s_, n_) in keep:
            if s_ != 1:
                pays.append(0.0); continue
            r, paid, al = funded(P, W, U, s + n_, end, Rf, 0.0, cushion_x * R['mdd'], False)
            pays.append(paid)
            if r != 'cut':
                alive.append(al)
        for m in (30, 60, 90, 120, 180):
            o[f'surv{m}'] = float(np.mean([a.get(m, False) for a in alive])) if alive else None
        pays = np.array(pays)
        o['payout_per_pass'] = float(pays[st == 1].mean())
        o['ev_per_attempt'] = float((pays - fees).mean())
    return o


def block_boot(z, w, b, length, rng, block=20):
    n = len(z); idx = []
    while len(idx) < length:
        s = rng.integers(0, n - block); idx.extend(range(s, s + block))
    idx = np.array(idx[:length]); return z[idx], w[idx], b[idx]


if __name__ == '__main__':
    S = run('QQQ'); z, w, b, d = normalized(S)
    P_, W_, B_, U_ = arrays(S); sigma = float(U_[-1])
    years = pd.to_datetime(pd.Series(d)).dt.year.to_numpy()
    rand = [normalized(run('QQQ', rand=1, seed=k)) for k in range(1, 11)]
    costs = {k: normalized(run('QQQ', cost=k)) for k in (2, 3)}
    out = {'sigma_now_per_MNQ': round(sigma), 'configs': {}}
    for name, (size, f, ff, cx) in CFGS.items():
        P, W, B, n = today_arrays(z, w, b, sigma, size, f)
        end = len(P); allst = np.arange(0, end - 20)
        rec = np.where(years >= 2023)[0]; rec = rec[rec < end - 20]
        r = dict(contracts=n, risk_share_of_mll=round(n * sigma / TOPSTEP[size]['mdd'], 3))
        r['history_2017_26'] = summarize(P, W, B, size, cx, allst, end)
        r['history_2023_26'] = summarize(P, W, B, size, cx, rec, end)
        r['random_direction_same_days'] = summarize(P, W, B, size, cx, allst, end, coin=True)
        rr = []
        for (zr, wr, br, _) in rand:
            Pr, Wr, Br, _ = today_arrays(zr, wr, br, sigma, size, f)
            rr.append(summarize(Pr, Wr, Br, size, cx, np.arange(0, len(Pr) - 20, 3), len(Pr), fund=False)['pass_rate'])
        r['matched_random_entries_pass_mean'] = float(np.mean(rr)); r['matched_random_entries_pass_max'] = float(np.max(rr))
        for k, (zc, wc, bc, _) in costs.items():
            Pc, Wc, Bc, _ = today_arrays(zc, wc, bc, sigma, size, f)
            r[f'cost_{k}x'] = summarize(Pc, Wc, Bc, size, cx, np.arange(0, len(Pc) - 20), len(Pc), fund=False)
        # block bootstrap: 200 resampled histories x 50 challenges = 10,000 paths
        rng = np.random.default_rng(7); prs = []; allp = []
        for k in range(200):
            zb, wb, bb = block_boot(z, w, b, 1500, rng)
            Pb, Wb, Bb, _ = today_arrays(zb, wb, bb, sigma, size, f)
            res = run_challenges(Pb, Wb, Bb, size, rng.integers(0, 1500 - HZ, 50), 1500)
            st = np.array([x[0] for x in res]); prs.append((st == 1).mean()); allp.extend(st == 1)
        r['bootstrap_paths'] = len(allp); r['bootstrap_pass'] = float(np.mean(allp))
        r['bootstrap_pass_90ci'] = [float(np.quantile(prs, 0.05)), float(np.quantile(prs, 0.95))]
        out['configs'][name] = r
        print(name, json.dumps(r, default=float)[:1500], flush=True)
    # personal mode (no prop rules): 1 MNQ per $X of capital at 10% annual vol target
    ann = z.std() * np.sqrt(252); out['personal'] = dict(sharpe_2017_26=round(float(z.mean() / z.std() * np.sqrt(252)), 2),
                                                          by_year={int(y): round(float(z[years == y].mean() / z[years == y].std() * np.sqrt(252)), 2) for y in np.unique(years)})
    json.dump(out, open('data/fl/validation.json', 'w'), indent=1, default=float)

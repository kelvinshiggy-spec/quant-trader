"""Compare Topstep / Lucid / FundedNext Futures plans at 50K/100K/150K for the FROZEN champion (1 MNQ).
Every start day 2017-01-01 .. data end; a failed or timed-out attempt is followed by a fresh one (renewal maths).
Outputs data/propcmp/results.json + results.csv. No trading, no network."""
from __future__ import annotations
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propcmp.daily import build, HS, USD, COMM
LEG_COST = 2 * HS * USD + COMM + 0.25 / 41.0 * USD   # spread + commission + 1 tick slippage, per round trip
from qt.propcmp.engine import challenge, funded, HZ
from qt.propcmp.firms import PLANS

TD_PER_MONTH = 21.0


def run_plan(R, P, W, starts, end, stats=True):
    hz = R['max_days'] or HZ
    rows = []
    for s in starts:
        st, nd = challenge(P, W, s, end, hz, R['target'], R['mdd'], R['lock'], R['dll'], R['dll_hard'], R['cons'],
                           R['min_days'], True)
        if st == 2 and s + nd >= end and nd < hz:
            continue                                   # ran out of data: outcome unknown
        row = dict(s=s, st=st, nd=nd, fstat=-1, paid=0.0, npay=0, first=-1, fail_day=-1, famt=0.0)
        if st == 1 and stats:
            fs, paid, npay, first, fday, famt = funded(P, W, s + nd, end, R['f_mdd'], R['f_lock'], R['f_dll'], R['dll_hard'],
                                                 R['wins_n'], R['win_usd'], R['pct_of'], R['pct'], 0.0, R['minp'],
                                                 R['split'], R['post_floor'], R['fcons'], R['min_gap'], R['f_mdd'],
                                                 R['max_pay'], R['buffer_req'], R['min_cyc'], np.array(R['caps'], float))
            row.update(fstat=fs, paid=paid, npay=npay, first=first, fail_day=fday, famt=famt)
        rows.append(row)
    return pd.DataFrame(rows)


def costs(R, X):
    """Per-attempt cost pieces: challenge fees + platform/API fees while trading the challenge, activation on pass,
    platform fees in the funded account until the first payout (or failure)."""
    months_ch = np.ceil(np.maximum(X['nd'], 1) / TD_PER_MONTH)
    var = (R['fee_month'] + R['platform_month']) * months_ch
    fund_days = np.where(X['first'] > 0, X['first'], np.where(X['fail_day'] > 0, X['fail_day'], 0))
    var = var + np.where(X['st'] == 1, R['activation'] + R['platform_month'] * np.ceil(fund_days / TD_PER_MONTH), 0)
    return var


def summarize(R, X):
    p = float((X['st'] == 1).mean())
    passed = X[X['st'] == 1]
    got = X['first'] > 0                                    # passed AND reached a first payout
    q = float(got.mean())
    var = costs(R, X)
    one = R['fee_first']; rep = R['fee_repeat']
    # renewal: attempts until success; first attempt at fee_first, later at fee_repeat
    E_pass = (one + (1 - p) / p * rep + var.mean() / p) if p > 0 else np.nan
    E_pay = (one + (1 - q) / q * rep + var.mean() / q) if q > 0 else np.nan
    cyc_days = X['nd'] + np.where(X['first'] > 0, X['first'], np.where(X['fail_day'] > 0, X['fail_day'], 0))
    t_first = (X['nd'] + X['first'])[got]
    surv = passed[(passed['fstat'] == 1) | (passed['fstat'] == 0)]
    return dict(
        starts=len(X), pass_prob=p, fail_prob=float((X['st'] == 0).mean()), timeout_prob=float((X['st'] == 2).mean()),
        median_days_to_pass=float(passed['nd'].median()) if len(passed) else None,
        fee_per_attempt=float(one + var.mean()),
        exp_fees_until_pass=float(E_pass), exp_attempts_until_pass=float(1 / p) if p else None,
        first_payout_given_pass=float(got[X['st'] == 1].mean()) if len(passed) else None,
        prob_attempt_to_first_payout=q,
        median_days_to_first_payout=float(t_first.median()) if got.any() else None,
        exp_fees_until_first_payout=float(E_pay),
        exp_trading_days_until_first_payout=float(cyc_days.mean() / q) if q else None,
        median_first_payout_usd=float(passed.loc[passed['first'] > 0, 'famt'].median()) if got.any() else None,
        funded_fail_before_payout=float(((passed['first'] < 0) & (passed['fstat'] == 0)).mean()) if len(passed) else None,
        payouts_per_pass_250d=float(passed['paid'].mean()) if len(passed) else None,
        net_ev_per_attempt=float(X['paid'].mean() - one - var.mean()),
    )


def block_boot(P, W, rng, length=1500, block=20):
    n = len(P); idx = []
    while len(idx) < length:
        s = rng.integers(0, n - block); idx.extend(range(s, s + block))
    idx = np.array(idx[:length]); return P[idx], W[idx]


if __name__ == '__main__':
    os.makedirs('data/propcmp', exist_ok=True)
    S = build(646.0)
    P = S['Pn'].to_numpy(); W = S['Wn'].to_numpy(); B = S['Bn'].to_numpy()
    extra = S['legs'].to_numpy() * LEG_COST / S['U'].to_numpy() * 646.0     # one more full round-trip cost per leg
    P2 = P - extra; W2 = W - extra
    d = pd.to_datetime(S['date'])
    end = len(P)
    starts = np.where(d >= '2017-01-01')[0]; starts = starts[starts < end - 20]
    rec = starts[d.iloc[starts].dt.year.to_numpy() >= 2023]
    out = {'sigma_now_per_MNQ': 646.0, 'days': int(end), 'plans': {}}
    flips = [np.random.default_rng(k).random(end) < 0.5 for k in range(1, 11)]
    for key, R in PLANS.items():
        X = run_plan(R, P, W, starts, end)
        r = summarize(R, X)
        r['recent_2023_26'] = summarize(R, run_plan(R, P, W, rec, end))
        r['cost_2x'] = summarize(R, run_plan(R, P2, W2, starts, end))
        rp = []
        for f in flips:                                  # random direction on the same days, same sizing
            Pr = np.where(f, -P, P); Wr = np.where(f, -B, W)
            rp.append(float((run_plan(R, Pr, Wr, starts[::3], end, stats=False)['st'] == 1).mean()))
        r['random_direction_pass'] = float(np.mean(rp))
        rng = np.random.default_rng(7); prs = []
        for k in range(200):
            Pb, Wb = block_boot(P, W, rng)
            Xb = run_plan(R, Pb, Wb, rng.integers(0, 1500 - 260, 50), 1500, stats=False)
            prs.append(float((Xb['st'] == 1).mean()))
        r['bootstrap_pass'] = float(np.mean(prs)); r['bootstrap_pass_90ci'] = [float(np.quantile(prs, .05)), float(np.quantile(prs, .95))]
        r.update(firm=R['firm'], plan=R['plan'], size=R['size'], src=R['src'])
        out['plans'][key] = r
        print(key, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k not in ('recent_2023_26', 'cost_2x', 'src')}, flush=True)
    json.dump(out, open('data/propcmp/results.json', 'w'), indent=1, default=float)
    pd.DataFrame([dict(key=k, **{a: b for a, b in v.items() if a not in ('recent_2023_26', 'cost_2x')}) for k, v in out['plans'].items()]).to_csv('data/propcmp/results.csv', index=False)

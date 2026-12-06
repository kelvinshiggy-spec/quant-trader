"""Rapid-evaluation study (Dec 6 2026, preliminary). Existing strategies only; Noise champion untouched.

Stage 1  eval grid: strategy x firm plan x contracts x daily profit stop -> P(pass within 1/2/5/10 sessions),
         overall pass, cost per funded. Selection on DEV starts (2017-2022) only, reported on CONF starts (2023-2026).
Stage 2  funded grid: strategy x plan x contracts -> survival 120 sessions, payouts in 250 sessions (DEV pick, CONF report).
Stage 3  five-account lifecycle: 5 slots, each slot buys an evaluation, passes or fails, funded until breach, then is
         replaced; all slots trade the same bot on the same days. 250-session (1 year) horizon from every start day.

python -m qt.masterbot.rapid_eval"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from qt.core import propsim as ps
from qt.propcmp.engine import challenge, funded
from .firms_funded import generic
from .speed12 import daily_stop

OUT = Path('data/mb/rapid')
ICT = Path('/mnt/project-files/quant-trader/ictlab-2026-12-06/prop_trades')
DEV = ('2017-01-01', '2022-12-31')
CONF = ('2023-01-01', '2026-12-31')
WITHIN = (1, 2, 5, 10, 20)
PLANS = [('topstep', 'combine_50k'), ('topstep', 'combine_100k'), ('topstep', 'combine_150k'),
         ('lucid', 'flex_25k'), ('lucid', 'flex_50k'), ('lucid', 'flex_100k'), ('lucid', 'flex_150k'), ('lucid', 'pro_150k'),
         ('tradeify', 'growth_50k'), ('tradeify', 'select_flex_50k'), ('tradeify', 'select_daily_50k')]


def strategies() -> dict:
    """name -> (trade frame, contract grid, daily stops per unit). MNQ-proxy logs are $ per 1 MNQ at today's value."""
    A = generic('data/mb/trades_A_noise.csv')
    B = generic('data/mb/trades_B_orb.csv')
    C = generic('data/mb/trades_C_combined.csv')
    mnq = [1, 2, 3, 4, 5, 6, 8, 10]
    S = {'NOISE champion (QQQ->MNQ)': (A, mnq, (None, 300, 450)),
         'ORB 60-min shadow (QQQ->MNQ)': (B, mnq, (None, 450)),
         'NOISE+ORB combined (QQQ->MNQ)': (C, mnq, (None, 450))}
    raw = [1, 2, 3, 5, 8, 12, 20, 30, 40]
    for f, nm in (('MNQ_proxy_QQQ_ORB_L15_stop3_tgt0_gapdir.csv', 'ICT-lab ORB 15-min (QQQ->MNQ)'),
                  ('MNQ_proxy_QQQ_ORB_L60_stop3_tgt3_gapdir.csv', 'ICT-lab ORB 60-min 3R (QQQ->MNQ)'),
                  ('MES_proxy_SPY_ORB_L30_stop3_tgt0_gapdir.csv', 'ICT-lab ORB 30-min (SPY->MES)'),
                  ('MNQ_tiktok_zero_edge_5micro_500stop_2R_seed7.csv', 'CONTROL coin-flip 5 MNQ $500 stop 2R')):
        p = ICT / f
        if p.exists():
            T = ps.load_trades(p)
            S[nm] = (T, [1, 2, 3, 4, 6, 8] if 'CONTROL' in nm else raw, (None,))
    return S


def _arr(S):
    return S['P'].to_numpy(np.float64), S['W'].to_numpy(np.float64), np.array(S['date'])


def eval_runs(P, W, D, plan):
    ce, _ = ps._args(plan, plan['funded']['mdd'])
    hz = int(plan['eval'].get('horizon_days') or 250)
    N = len(P); s0 = int(np.searchsorted(D, pd.Timestamp(DEV[0]).date()))
    rows = []
    for s in range(s0, N):
        a, u = challenge(P, W, s, N, hz, *ce, True)
        if a == 2 and s + u >= N:
            continue
        rows.append((D[s], a, u))
    return pd.DataFrame(rows, columns=['start', 'st', 'used'])


def eval_stats(R, plan):
    if not len(R):
        return {}
    p = (R['st'] == 1).to_numpy(); u = R['used'].to_numpy()
    months = np.ceil(np.maximum(u, 1) / 21)
    fee = float(plan.get('price_usd') or 0) + float(plan.get('monthly_usd') or 0) * months
    pr = float(p.mean())
    o = dict(starts=len(R), pass_rate=round(pr, 3), fail_rate=round(float((R['st'] == 0).mean()), 3),
             median_sessions=float(np.median(u[p])) if p.any() else None,
             cost_per_funded=round(float(fee.mean()) / pr + float(plan.get('activation_usd') or 0), 0) if pr > 0 else None)
    for k in WITHIN:
        o[f'in_{k}'] = round(float((p & (u <= k)).mean()), 4)
    return o


def split(R):
    st = pd.to_datetime(R['start'])
    return R[(st >= DEV[0]) & (st <= DEV[1])], R[(st >= CONF[0])]


def stage1(STR):
    rows = []
    for name, (T, grid, stops) in STR.items():
        for stop in stops:
            Ts = T if stop is None else daily_stop(T, stop)
            base = ps.daily(Ts)
            for firm, key in PLANS:
                plan = ps.load_plan(firm, key)
                cap = plan['eval'].get('max_micros') or 40
                if 'MES' in name:
                    cap = cap  # micro count limits are per micro contract at all three firms
                for n in grid:
                    if n > cap:
                        continue
                    P, W, D = _arr(ps._scale(base, n))
                    R = eval_runs(P, W, D, plan)
                    dv, cf = split(R)
                    rows.append(dict(strategy=name, stop=stop or 0, firm=firm, plan=key, n=n,
                                     **{f'dev_{k}': v for k, v in eval_stats(dv, plan).items()},
                                     **{f'conf_{k}': v for k, v in eval_stats(cf, plan).items()}))
        print('stage1', name, flush=True)
    return pd.DataFrame(rows)


def funded_runs(P, W, D, plan, cushion):
    _, cf = ps._args(plan, cushion)
    N = len(P); s0 = int(np.searchsorted(D, pd.Timestamp(DEV[0]).date()))
    rows = []
    for s in range(s0, N - 120):
        fs, paid, npay, first, fail, famt = funded(P, W, s, min(N, s + 250), *cf)
        rows.append((D[s], fs, paid, npay, first, fail))
    return pd.DataFrame(rows, columns=['start', 'fs', 'paid', 'npay', 'first', 'fail'])


def funded_stats(R):
    if not len(R):
        return {}
    alive120 = (R['fail'] < 0) | (R['fail'] > 120)
    return dict(n=len(R), survival_120=round(float(alive120.mean()), 3), paid_250=round(float(R['paid'].mean()), 0),
                p_any_payout=round(float((R['npay'] > 0).mean()), 3), payouts=round(float(R['npay'].mean()), 2),
                median_first_payout=float(R.loc[R['first'] > 0, 'first'].median()) if (R['first'] > 0).any() else None)


def stage2(STR):
    rows = []
    for name, (T, grid, _) in STR.items():
        base = ps.daily(T)
        for firm, key in PLANS + [('tradeify', 'lightning_50k')]:
            plan = ps.load_plan(firm, key)
            if plan.get('type') == 'instant':
                continue  # Lightning handled with ps.replay (scheduled payout rules) in stage2b
            for n in grid[:6]:
                P, W, D = _arr(ps._scale(base, n))
                for cush in (0.0, 2000.0):
                    R = funded_runs(P, W, D, plan, cush)
                    dv, cf = split(R)
                    rows.append(dict(strategy=name, firm=firm, plan=key, n=n, cushion=cush,
                                     **{f'dev_{k}': v for k, v in funded_stats(dv).items()},
                                     **{f'conf_{k}': v for k, v in funded_stats(cf).items()}))
        print('stage2', name, flush=True)
    return pd.DataFrame(rows)


def stage2b(STR):
    """Instant-funded (Tradeify Lightning in the firm file): replay with its own payout schedule."""
    rows = []
    for name in ('NOISE champion (QQQ->MNQ)', 'ORB 60-min shadow (QQQ->MNQ)'):
        T = STR[name][0]
        for key in ('lightning_50k', 'lightning_100k', 'lightning_150k'):
            plan = ps.load_plan('tradeify', key)
            for n in (1, 2, 3):
                S = ps._scale(ps.daily(T), n)
                for lab, frm in (('dev', DEV[0]), ('conf', CONF[0])):
                    r = ps.replay(S, plan, cushion=0.0, starts_from=pd.Timestamp(frm).date())
                    rows.append(dict(strategy=name, plan=key, n=n, period=lab + ('' if lab == 'conf' else '+conf (starts 2017+)'),
                                     **{k: r.get(k) for k in ('pass_rate', 'fail_rate', 'funded_survival_120d',
                                                               'expected_payout_per_funded_usd', 'payout_count_mean',
                                                               'expected_fees_per_attempt_usd', 'ev_per_attempt_usd')}))
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------------------- five-account lifecycle
def lifecycle(PE, WE, PF, WF, D, plan, s, H=250, slots=5, stagger=0, cushion=2000.0, max_funded=5):
    """One simulated year from start day s. Returns dict of fees, payouts, evaluations bought, funded count path."""
    ce, cf = ps._args(plan, cushion)
    end = min(len(PE), s + H)
    monthly = float(plan.get('monthly_usd') or 0); price = float(plan.get('price_usd') or 0)
    act = float(plan.get('activation_usd') or 0); api = float(plan.get('platform_monthly_usd') or 0)
    hz = int(plan['eval'].get('horizon_days') or 250)
    fees = 0.0; paid = 0.0; evals = 0; funded_ct = np.zeros(H, dtype=np.int16); lost_funded = 0
    for k in range(slots):
        t = s + k * stagger
        while t < end:
            a, u = challenge(PE, WE, t, end, hz, *ce, True)
            evals += 1
            fees += price + monthly * math.ceil(max(u, 1) / 21)
            if a != 1:
                t += max(u, 1)
                continue
            fees += act
            f0 = t + u
            if f0 >= end:
                break
            fs, pd_, npay, first, fail, famt = funded(PF, WF, f0, end, *cf)
            paid += pd_
            stop = f0 + fail if fail > 0 else end
            funded_ct[f0 - s:stop - s] += 1
            if fail > 0:
                lost_funded += 1
                t = stop
            else:
                break
    fees += api * math.ceil(H / 21)          # one API/platform subscription per trader, not per account
    funded_ct = np.minimum(funded_ct, max_funded)
    hit5 = np.nonzero(funded_ct >= slots)[0]
    return dict(fees=fees, paid=paid, net=paid - fees, evals=evals, lost_funded=lost_funded,
                first5=int(hit5[0]) if len(hit5) else -1, funded_end=int(funded_ct[end - s - 1]) if end - s - 1 < H else 0,
                max_funded=int(funded_ct.max()))


def stage3(STR, configs):
    rows = []
    for c in configs:
        T = STR[c.get('fund_strategy', c['strategy'])][0]
        T0 = STR[c['strategy']][0]
        TE = T0 if not c.get('stop') else daily_stop(T0, c['stop'])
        plan = ps.load_plan(c['firm'], c['plan'])
        SE = ps._scale(ps.daily(TE), c['eval_n']); SF = ps._scale(ps.daily(T), c['fund_n'])
        PE, WE, D = _arr(SE); PF, WF, _ = _arr(SF)
        N = len(PE)
        s0 = int(np.searchsorted(D, pd.Timestamp(DEV[0]).date()))
        for stagger in (0, 5):
            res = []
            for s in range(s0, N - 250, 2):
                r = lifecycle(PE, WE, PF, WF, D, plan, s, stagger=stagger, cushion=c.get('cushion', 2000.0))
                r['start'] = D[s]; res.append(r)
            R = pd.DataFrame(res)
            st = pd.to_datetime(R['start'])
            for lab, m in (('all', st >= DEV[0]), ('dev', st <= DEV[1]), ('conf', st >= CONF[0])):
                X = R[m]
                if not len(X):
                    continue
                f5 = X['first5']
                rows.append(dict(label=c['label'], firm=c['firm'], plan=c['plan'], eval_n=c['eval_n'], stop=c.get('stop') or 0,
                                 fund_n=c['fund_n'], stagger=stagger, period=lab, years=len(X),
                                 p_reach5=round(float((f5 >= 0).mean()), 3),
                                 median_sessions_to5=float(f5[f5 >= 0].median()) if (f5 >= 0).any() else None,
                                 fees_mean=round(float(X['fees'].mean()), 0), paid_mean=round(float(X['paid'].mean()), 0),
                                 net_mean=round(float(X['net'].mean()), 0), net_p10=round(float(X['net'].quantile(.1)), 0),
                                 net_p50=round(float(X['net'].median()), 0), p_net_loss=round(float((X['net'] < 0).mean()), 3),
                                 evals_mean=round(float(X['evals'].mean()), 1), lost_funded_mean=round(float(X['lost_funded'].mean()), 1),
                                 p_zero_payout=round(float((X['paid'] <= 0).mean()), 3)))
        print('stage3', c['label'], flush=True)
    return pd.DataFrame(rows)


def main(argv=None):
    OUT.mkdir(parents=True, exist_ok=True)
    STR = strategies()
    what = (argv or sys.argv[1:]) or ['1', '2', '3']
    if '1' in what:
        G = stage1(STR); G.to_csv(OUT / 'eval_grid.csv', index=False)
    if '2' in what:
        F = stage2(STR); F.to_csv(OUT / 'funded_grid.csv', index=False)
        L = stage2b(STR); L.to_csv(OUT / 'instant_lightning.csv', index=False)
    if '3' in what:
        cfg = json.loads(Path(OUT / 'lifecycle_configs.json').read_text())
        L3 = stage3(STR, cfg); L3.to_csv(OUT / 'lifecycle.csv', index=False)


if __name__ == '__main__':
    main()

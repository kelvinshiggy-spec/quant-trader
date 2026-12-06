"""Rapid-funding follow-up: time and cost to a funded account with restarts, evaluation-mode daily profit stop
(DEV 2017-22 choose / CONF 2023-26 report), five-account policies with separate evaluation and funded modes, and
monthly payout targets.  python -m qt.masterbot.fastpass2"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import topstep_sim as TS
from . import topstep_study as TSS

OUT = Path('data/mb/research')
SPLIT = np.datetime64('2023-01-01')


def daily_stop(X: pd.DataFrame, stop: float | None) -> pd.DataFrame:
    if not stop:
        return X
    X = X.sort_values(['date', 'eb']).copy()
    cum = X.groupby('date')['usd_now'].cumsum() - X['usd_now']
    return X[cum < stop]


def time_to_funded(Ae, size, n, s_from='2017-01-01', s_to='2025-07-01'):
    p = TS.plan(size); e = p['eval']
    nd = Ae['nd']
    res = {}
    def ev(s):
        if s not in res:
            res[s] = TS._eval(s, nd, Ae['tday'], Ae['pnl'], Ae['risk'], Ae['mae'], 0, 0, float(n), int(e['max_micros']),
                              float(e['target']), float(e['mdd']), 0.0, float(e['consistency']), int(e['min_days']), 250)[:2]
        return res[s]
    s0 = int(np.searchsorted(Ae['dates'], np.datetime64(s_from))); s1 = int(np.searchsorted(Ae['dates'], np.datetime64(s_to)))
    out = []
    for s in range(s0, s1):
        d = s; fees = 0.0; att = 0; ok = False
        while d < nd and d - s < 500:
            st, used = ev(d); att += 1
            fees += float(p['monthly_usd']) * np.ceil(max(used, 1) / 21)
            d = d + used
            if st == 1:
                fees += float(p['activation_usd']); ok = True; break
        out.append(dict(start=Ae['dates'][s], sessions=d - s, attempts=att, fees=fees, funded=ok))
    R = pd.DataFrame(out)
    f = R[R['funded']]
    return dict(size=size, eval_mnq=n, funded_within_500=round(float(R['funded'].mean()), 3),
                median_sessions_to_funded=float(f['sessions'].median()), p75_sessions=float(f['sessions'].quantile(.75)),
                p_funded_in_20=round(float((R['funded'] & (R['sessions'] <= 20)).mean()), 3),
                p_funded_in_60=round(float((R['funded'] & (R['sessions'] <= 60)).mean()), 3),
                mean_attempts=round(float(f['attempts'].mean()), 2), mean_cost_to_funded=round(float(f['fees'].mean()), 0),
                p90_cost_to_funded=round(float(f['fees'].quantile(.9)), 0))


def five(Xe, Xf, days, size, en, fn, cushion, policy, H=250, s_from='2017-01-01', s_to='2025-01-01', api=14.5, step=1):
    Ae, Af = TS.prepare(Xe, days), TS.prepare(Xf, days)
    p = TS.plan(size); e, f = p['eval'], p['funded']
    nd = Ae['nd']
    evc = {}
    def ev(s):
        if s not in evc:
            evc[s] = TS._eval(s, nd, Ae['tday'], Ae['pnl'], Ae['risk'], Ae['mae'], 0, 0, float(en), int(e['max_micros']),
                              float(e['target']), float(e['mdd']), 0.0, float(e['consistency']), int(e['min_days']), 250)[:2]
        return evc[s]
    def fund(f0, hz):
        return TS._funded(f0, nd, Af['tday'], Af['pnl'], Af['risk'], Af['mae'], 0, float(fn), int(f['scaling'][0][1]),
                          float(f['mdd']), 0.0, int(f['win_days']), float(f['win_usd']), float(f['pct']), float(f['caps'][0]),
                          float(f['min_payout']), float(f['split']), float(cushion), hz)
    s0 = int(np.searchsorted(Ae['dates'], np.datetime64(s_from))); s1 = int(np.searchsorted(Ae['dates'], np.datetime64(s_to)))
    rows = []
    for s in range(s0, s1, step):
        end = min(s + H, nd)
        combines = [s] * (5 if policy == 'five_at_once' else 1)
        funded = []   # [start, fail_abs or None, paid, first payout abs or None]
        fees = 0.0; t5 = None; d = s; first_pay = None
        while d < end:
            nxt = []
            for c in combines:
                st, used = ev(c)
                fin = c + used - 1
                if fin > d:
                    nxt.append(c); continue
                fees += float(p['monthly_usd']) * np.ceil(max(used, 1) / 21)
                if st == 1:
                    fees += float(p['activation_usd'])
                    if d + 1 < end:
                        fd, obs, paid, npay, fp = fund(d + 1, end - d - 1)
                        funded.append([d + 1, d + fd if fd > 0 else None, paid, d + fp if fp > 0 else None])
                alive = sum(1 for a in funded if a[1] is None or a[1] > d)
                if st != 1 and policy == 'five_at_once' and d + 1 < end:
                    nxt.append(d + 1)
                elif policy == 'one_at_a_time' and d + 1 < end and alive < 5:
                    nxt.append(d + 1)
            combines = nxt
            alive = sum(1 for a in funded if a[1] is None or a[1] > d)
            if policy == 'staggered' and d > s and (d - s) % 5 == 0 and alive + len(combines) < 5:
                combines.append(d)
            if policy == 'replace' and d > s and alive + len(combines) < 5:      # five at once, failed funded replaced
                combines.append(d)
            if t5 is None and alive >= 5:
                t5 = d - s + 1
            d += 1
        if policy == 'replace':
            pass
        paid = sum(a[2] for a in funded)
        fps = [a[3] for a in funded if a[3] is not None]
        first_pay = (min(fps) - s) if fps else None
        fees += api * np.ceil(H / 21)
        lost_all = len(funded) > 0 and all(a[1] is not None for a in funded)
        rows.append(dict(start=Ae['dates'][s], t5=t5, opened=len(funded), alive=sum(1 for a in funded if a[1] is None),
                         fees=fees, paid=paid, net=paid - fees, first_pay=first_pay, lost_all=lost_all))
    R = pd.DataFrame(rows)
    t = R['t5']
    m = R['net'] / 12
    out = dict(policy=policy, size=size, eval_mnq=en, fund_mnq=fn, cushion=cushion, runs=len(R),
               p_five_funded_in_60=round(float((t <= 60).mean()), 3), p_five_funded_in_120=round(float((t <= 120).mean()), 3),
               p_five_funded_in_250=round(float(t.notna().mean()), 3), median_sessions_to_five=float(t.median()) if t.notna().any() else None,
               mean_funded_opened=round(float(R['opened'].mean()), 2), mean_alive_at_250=round(float(R['alive'].mean()), 2),
               p_lost_every_funded_account=round(float(R['lost_all'].mean()), 3),
               median_sessions_to_first_payout=float(R['first_pay'].median()) if R['first_pay'].notna().any() else None,
               p_any_payout=round(float(R['first_pay'].notna().mean()), 3),
               mean_fees_year=round(float(R['fees'].mean()), 0), mean_paid_year=round(float(R['paid'].mean()), 0),
               mean_net_year=round(float(R['net'].mean()), 0), median_net_year=round(float(R['net'].median()), 0),
               p_net_positive=round(float((R['net'] > 0).mean()), 3), p10_net=round(float(R['net'].quantile(.1)), 0),
               p90_net=round(float(R['net'].quantile(.9)), 0))
    for tgt in (1000, 2500, 5000, 10000, 15000, 20000):
        out[f'p_monthly_net_ge_{tgt}'] = round(float((m >= tgt).mean()), 3)
    out['by_start_year_net'] = {int(y): round(float(g['net'].mean()), 0) for y, g in R.groupby(pd.to_datetime(R['start']).dt.year)}
    return out


def main():
    D = MD.rth('QQQ'); days = pd.to_datetime(pd.Series(D['days'])).values
    X = pd.read_csv('data/mb/trades_A_noise.csv', parse_dates=['date'])
    res = {}
    # 1. evaluation daily profit stop: DEV choose, CONF report (Topstep 50K, eval 1-3 MNQ; funded = champion 1 MNQ)
    rows = []
    for stop in (None, 150, 300, 450, 600):
        Xe = daily_stop(X, stop)
        A = TS.prepare(Xe, days)
        for n in (1, 2, 3):
            Rw = TS.simulate(A, '50K', ('fixed', n), start_from='2017-01-01', return_rows=True)
            st = pd.to_datetime(Rw['start']).values
            for per, m in (('dev', st < SPLIT), ('conf', st >= SPLIT), ('all', st >= np.datetime64('2017-01-01'))):
                g = Rw[m]; pz = g['status'] == 1
                rows.append(dict(stop=stop or 0, eval_mnq=n, period=per, pass_rate=round(float(pz.mean()), 3),
                                 fail_rate=round(float((g['status'] == 0).mean()), 3), median_days=float(g.loc[pz, 'days'].median()),
                                 pass_in_20=round(float((pz & (g['days'] <= 20)).mean()), 3)))
    S = pd.DataFrame(rows); S.to_csv(OUT / 'eval_daily_stop.csv', index=False)
    dev = S[(S.period == 'dev') & (S.eval_mnq == 1)]
    best = int(dev.sort_values('pass_rate', ascending=False).iloc[0]['stop'])
    res['daily_stop_dev_pick'] = best
    res['daily_stop_table'] = S.to_dict('records')
    if best:
        r = TSS.robustness(daily_stop(X, best), days, '50K', ('fixed', 1), n_boot=60, n_rand=40)
        res['daily_stop_robustness_50K_1'] = r
    base_r = None
    # 2. time and cost to one funded account (sequential restarts)
    ttf = []
    for stop in (0, best):
        A = TS.prepare(daily_stop(X, stop), days)
        for size, ns in (('50K', (1, 2, 3, 4)), ('100K', (2, 3, 4)), ('150K', (2, 3, 4, 6))):
            for n in ns:
                r = time_to_funded(A, size, n); r['eval_daily_stop'] = stop; ttf.append(r)
    res['time_to_funded'] = ttf
    # 3. five accounts (evaluation mode -> funded mode), funded cushion = MLL, policies
    fives = []
    Xe = daily_stop(X, best)
    for size, en, fn in (('50K', 1, 1), ('50K', 2, 1), ('50K', 3, 1), ('100K', 2, 1), ('100K', 2, 2), ('150K', 2, 2), ('150K', 3, 2), ('150K', 2, 3)):
        mll = TS.plan(size)['funded']['mdd']
        for pol in ('five_at_once', 'staggered', 'one_at_a_time', 'replace'):
            if pol != 'five_at_once' and not (size == '50K' and en in (1, 2)):
                continue
            r = five(Xe, X, days, size, en, fn, mll, pol); r['eval_daily_stop'] = best
            fives.append(r); print({k: r[k] for k in ('policy', 'size', 'eval_mnq', 'fund_mnq', 'median_sessions_to_five', 'p_five_funded_in_120', 'mean_net_year', 'p_net_positive', 'p_lost_every_funded_account', 'p_monthly_net_ge_1000')}, flush=True)
    res['five_accounts'] = fives
    (OUT / 'fastpass2.json').write_text(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    main()

"""Evaluation speed, funded settings and five accounts (PROTOCOL addendum 2026-12-06 06:00 UTC).
Champion untouched; R:R variants come from the existing challenger menu.  python -m qt.masterbot.fastpass"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import challengers as CH
from . import data as MD
from . import regime as RG
from . import research as R
from . import topstep_sim as TS

OUT = Path('data/mb/research')
WITHIN = (3, 5, 10, 15, 20)
BASE_FUND = {'50K': 1, '100K': 2, '150K': 2}
SPLIT = '2023-01-01'


def logs(D, L):
    G = CH.grid(D, L)
    out = {'champion': R.run_noise(D, 'QQQ')}
    for k, g in G.items():
        if g.get('fam') == 'rr' and not g.get('base'):
            out[k] = R.run_noise(D, 'QQQ', **g['kw'])
    out['no_target'] = R.run_noise(D, 'QQQ', **G['no_target']['kw'])
    return out


def stats(Rw):
    if len(Rw) == 0:
        return {}
    p = Rw['status'] == 1
    F = Rw[p]
    s = F[(F['fail_day'] > 0) | (F['observed'] >= 120)]
    net = Rw['paid'].fillna(0) - Rw['fees']
    o = dict(starts=len(Rw), pass_rate=round(float(p.mean()), 3), fail_rate=round(float((Rw['status'] == 0).mean()), 3),
             median_days=float(F['days'].median()) if len(F) else None,
             survival_120d=round(float(((s['fail_day'] < 0) | (s['fail_day'] > 120)).mean()), 3) if len(s) else None,
             p_first_payout=round(float((Rw['payouts'].fillna(0) >= 1).mean()), 3),
             median_days_to_first_payout=float(F.loc[F['first_payout'] > 0, 'first_payout'].median()) if (F['first_payout'] > 0).any() else None,
             paid_per_funded=round(float(F['paid'].mean()), 0) if len(F) else 0.0,
             fees=round(float(Rw['fees'].mean()), 0), ev=round(float(net.mean()), 0), p_net_pos=round(float((net > 0).mean()), 3))
    for n in WITHIN:
        o[f'pass_in_{n}'] = round(float((p & (Rw['days'] <= n)).mean()), 3)
    return o


def speed_grid(T, days):
    rows = []
    for name, X in T.items():
        A = TS.prepare(X, days)
        for size in ('50K', '100K', '150K'):
            for n in range(1, 7):
                Rw = TS.simulate(A, size, ('fixed', n), start_from='2017-01-01', return_rows=True,
                                 fund_sizing=('fixed', BASE_FUND[size]))
                st = pd.to_datetime(Rw['start'])
                for per, m in (('all', st >= '2017-01-01'), ('dev', st < SPLIT), ('conf', st >= SPLIT)):
                    rows.append(dict(strategy=name, size=size, eval_mnq=n, period=per, **stats(Rw[m])))
    return pd.DataFrame(rows)


def funded_grid(X, days, size, eval_n):
    mll = TS.plan(size)['funded']['mdd']
    A = TS.prepare(X, days)
    rows = []
    for fn in (1, 2, 3, 4):
        for cush in (0.0, 500.0, 1000.0, float(mll), 1.5 * mll):
            Rw = TS.simulate(A, size, ('fixed', eval_n), start_from='2017-01-01', return_rows=True,
                             fund_sizing=('fixed', fn), cushion=cush)
            st = pd.to_datetime(Rw['start'])
            for per, m in (('all', st >= '2017-01-01'), ('dev', st < SPLIT), ('conf', st >= SPLIT)):
                rows.append(dict(size=size, eval_mnq=eval_n, fund_mnq=fn, cushion=cush, period=per, **stats(Rw[m]),
                                 payouts_per_funded=round(float(Rw.loc[m & (Rw['status'] == 1), 'payouts'].mean()), 2)))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------- five accounts
def account_tables(X, days, size, eval_n, fund_n, cushion, hz_f=250):
    """Per start day: evaluation result; per funded start day: fail day and payout list are produced on demand."""
    A = TS.prepare(X, days)
    p = TS.plan(size); e, f = p['eval'], p['funded']
    nd = A['nd']
    ev = np.zeros((nd, 2), np.int64)
    for s in range(nd):
        st, used, _ = TS._eval(s, nd, A['tday'], A['pnl'], A['risk'], A['mae'], 0, 0, float(eval_n), int(e['max_micros']),
                               float(e['target']), float(e['mdd']), 0.0, float(e['consistency']), int(e['min_days']), 250)
        ev[s] = (st, used)
    def funded(f0, hz):
        return TS._funded(f0, nd, A['tday'], A['pnl'], A['risk'], A['mae'], 0, float(fund_n), int(f['scaling'][0][1]),
                          float(f['mdd']), 0.0, int(f['win_days']), float(f['win_usd']), float(f['pct']), float(f['caps'][0]),
                          float(f['min_payout']), float(f['split']), float(cushion), hz)
    return A, p, ev, funded


def five_accounts(X, days, size, eval_n, fund_n, cushion, policy, H=250, s_from='2017-01-01', s_to='2025-01-01'):
    A, p, ev, funded = account_tables(X, days, size, eval_n, fund_n, cushion)
    nd = A['nd']
    s0 = int(np.searchsorted(A['dates'], np.datetime64(s_from))); s1 = int(np.searchsorted(A['dates'], np.datetime64(s_to)))
    mfee, act, api = float(p['monthly_usd']), float(p['activation_usd']), float(p['platform_monthly_usd'])
    out = []
    for s in range(s0, s1):
        end = min(s + H, nd)
        combines = []          # start days of running combines
        funded_live = []       # (fund start, fail day abs or None)
        fees = 0.0; paid = 0.0; t5 = None; launched = 0; same_day_wipe = False
        def launch(d):
            nonlocal fees
            combines.append(d)
        if policy == 'five_at_once':
            for _ in range(5): launch(s)
        else:
            launch(s)
        d = s
        while d < end:
            # resolve combines that end today
            nxt = []
            for c in combines:
                st, used = ev[c]
                fin = c + used - 1
                if fin != d and not (st == 2 and fin <= d):
                    nxt.append(c); continue
                fees += mfee * np.ceil(max(used, 1) / 21)
                if st == 1:
                    fees += act
                    fd, obs, pd_, npay, first = funded(d + 1, end - (d + 1)) if d + 1 < end else (-1, 0, 0.0, 0, -1)
                    paid += pd_
                    funded_live.append((d + 1, (d + 1 + fd - 1) if fd > 0 else None))
                else:
                    pass
                if policy == 'five_at_once' and st != 1 and d + 1 < end:
                    nxt.append(d + 1)                       # restart the failed / expired combine
                elif policy == 'one_at_a_time' and d + 1 < end:
                    alive = sum(1 for a, b in funded_live if b is None or b > d)
                    if alive < 5:
                        nxt.append(d + 1)
            combines = nxt
            if policy == 'staggered' and (d - s) % 5 == 0 and d > s:
                alive = sum(1 for a, b in funded_live if b is None or b > d)
                if alive + len(combines) < 5:
                    combines.append(d)
            alive_now = [x for x in funded_live if x[1] is None or x[1] > d]
            if t5 is None and len(alive_now) >= 5:
                t5 = d - s + 1
            fails_today = [x for x in funded_live if x[1] == d]
            if len(fails_today) >= 2 and len([x for x in funded_live if x[1] is None or x[1] >= d]) == len(fails_today):
                same_day_wipe = True
            if policy == 'one_at_a_time' and not combines:
                alive = sum(1 for a, b in funded_live if b is None or b > d)
                if alive < 5 and d + 1 < end:
                    combines.append(d + 1)
            d += 1
        months_live = sum(np.ceil(max(((b if b is not None else end) - a), 1) / 21) for a, b in funded_live)
        fees += api * (np.ceil(H / 21))                    # one API subscription covers all accounts on one login
        out.append(dict(start=A['dates'][s], t5=t5, funded_opened=len(funded_live),
                        alive_at_end=sum(1 for a, b in funded_live if b is None), fees=fees, paid=paid, net=paid - fees,
                        all_failed_same_day=same_day_wipe))
    Rw = pd.DataFrame(out)
    t = Rw['t5']
    return dict(policy=policy, size=size, eval_mnq=eval_n, fund_mnq=fund_n, cushion=cushion, runs=len(Rw),
                p_five_in_60=round(float((t <= 60).mean()), 3), p_five_in_120=round(float((t <= 120).mean()), 3),
                p_five_in_250=round(float(t.notna().mean()), 3), median_sessions_to_five=float(t.median()) if t.notna().any() else None,
                mean_funded_opened=round(float(Rw['funded_opened'].mean()), 2), mean_alive_at_250=round(float(Rw['alive_at_end'].mean()), 2),
                mean_fees=round(float(Rw['fees'].mean()), 0), mean_paid=round(float(Rw['paid'].mean()), 0),
                mean_net=round(float(Rw['net'].mean()), 0), p_net_positive=round(float((Rw['net'] > 0).mean()), 3),
                p10_net=round(float(Rw['net'].quantile(.1)), 0), p90_net=round(float(Rw['net'].quantile(.9)), 0),
                share_all_failed_same_day=round(float(Rw['all_failed_same_day'].mean()), 3),
                by_start_year={int(y): round(float(g['net'].mean()), 0) for y, g in Rw.groupby(pd.to_datetime(Rw['start']).dt.year)})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    D = MD.rth('QQQ'); L = RG.day_labels(D)
    days = pd.to_datetime(pd.Series(D['days'])).values
    T = logs(D, L)
    G = speed_grid(T, days)
    G.to_csv(OUT / 'speed_grid.csv', index=False)
    base = G[(G.strategy == 'champion') & (G['size'] == '50K') & (G.eval_mnq == 1)].set_index('period')
    dev = G[G.period == 'dev']
    ok = dev[dev['pass_rate'] >= base.loc['dev', 'pass_rate']]
    pick = ok.sort_values(['pass_in_20', 'pass_rate', 'ev'], ascending=False).iloc[0]
    key = (pick['strategy'], pick['size'], int(pick['eval_mnq']))
    conf = G[(G.strategy == key[0]) & (G['size'] == key[1]) & (G.eval_mnq == key[2])].set_index('period')
    res = dict(baseline=base.reset_index().to_dict('records'), speed_pick=list(key), speed_pick_rows=conf.reset_index().to_dict('records'))
    # best within each plan at fixed pass constraint (descriptive)
    res['frontier_50K_champion'] = G[(G.strategy == 'champion') & (G['size'] == '50K') & (G.period == 'all')].to_dict('records')
    # funded settings for the chosen plan (and for the baseline plan)
    F1 = funded_grid(T[key[0]], days, key[1], key[2])
    F0 = funded_grid(T['champion'], days, '50K', 1) if key != ('champion', '50K', 1) else F1
    Fg = pd.concat([F1, F0]).drop_duplicates(subset=['size', 'eval_mnq', 'fund_mnq', 'cushion', 'period'])
    Fg.to_csv(OUT / 'funded_grid.csv', index=False)
    picks = {}
    for (size, en), g in Fg.groupby(['size', 'eval_mnq']):
        d = g[(g.period == 'dev') & (g['survival_120d'].fillna(0) >= 0.60)]
        if not len(d):
            d = g[g.period == 'dev']
        b = d.sort_values('paid_per_funded', ascending=False).iloc[0]
        picks[f'{size}_{en}'] = dict(fund_mnq=int(b['fund_mnq']), cushion=float(b['cushion']),
                                     conf=g[(g.period == 'conf') & (g.fund_mnq == b['fund_mnq']) & (g.cushion == b['cushion'])].iloc[0].to_dict(),
                                     all=g[(g.period == 'all') & (g.fund_mnq == b['fund_mnq']) & (g.cushion == b['cushion'])].iloc[0].to_dict())
    res['funded_picks'] = picks
    # five accounts: baseline plan with its funded pick, and the speed pick with its funded pick
    five = []
    for (strat, size, en) in {('champion', '50K', 1), key}:
        fp = picks[f'{size}_{en}']
        for pol in ('five_at_once', 'one_at_a_time', 'staggered'):
            r = five_accounts(T[strat], days, size, en, fp['fund_mnq'], fp['cushion'], pol)
            r['strategy'] = strat; five.append(r); print(r, flush=True)
    res['five_accounts'] = five
    (OUT / 'fastpass.json').write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ('baseline', 'speed_pick', 'speed_pick_rows')}, indent=0, default=str)[:5000])


if __name__ == '__main__':
    main()

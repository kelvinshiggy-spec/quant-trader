"""Assemble the preliminary ranked comparison (strategy stats, Topstep, funded, five-account income, verdict)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from qt.dual import sim as S
from . import income as I
from . import prop as P
from .run_prop import EXTRA, SEL
from .study import CONF, DEV, OUT


def income_y2(T, sessions, ev=3, fu=1):
    H = S.prepare(T, sessions)
    pe = S.pol(ev, 0); pf = S.pol(fu, 0, dps=0.0, consec_L=0, near_x=0.0)
    D = H['dates']; s0 = int(np.searchsorted(D, pd.Timestamp('2017-01-01').date()))
    rows = []
    for s in range(s0, len(D) - 500, 10):
        y1 = I.year(H, pe, pf, s, Hz=250); y2 = I.year(H, pe, pf, s, Hz=500)
        rows.append(dict(net=y2['net'] - y1['net'], fees=y2['fees'] - y1['fees'], evals=0, breaches=0, avg_funded=y2['avg_funded']))
    Y = pd.DataFrame(rows)
    return I.summarize(Y), round(float(np.mean([I.year(H, pe, pf, s)['net'] for s in range(s0, len(D) - 250, 10)])), 0)


def verdict(r):
    if not r['A']:
        return 'REJECT'
    if not r['B']:
        return 'REJECT'
    if not r['C']:
        return 'CONTINUE RESEARCH'
    return 'SHADOW TEST'


def main():
    scr = pd.read_csv(OUT / 'screen.csv')
    pr = json.loads((OUT / 'prop.json').read_text())
    sessions = P.sessions_all()
    rows = []
    for lab, (m, fam, name) in {**SEL, **EXTRA}.items():
        if lab not in pr['streams']:
            continue
        s = scr[(scr.micro == m) & (scr.fam == fam) & (scr.name == name)].iloc[0].to_dict()
        X = P.load_trades(m, fam, name)
        k = pr['streams'][lab]['contracts_per_unit']
        y2, y1 = income_y2(P.to_stream(X, k, lab), sessions)
        c = pr['streams'][lab]['conf']; d = pr['streams'][lab]['dev']
        rows.append(dict(candidate=lab, micro=m, family=fam, variant=name,
                         win=s['conf_win'], pf=s['conf_pf'], exp_usd=s['conf_mean'], per_week=s['conf_per_week'],
                         net_conf=s['conf_net'], maxdd_conf=s['conf_maxdd'], dev_mean=s['dev_mean'], dev_t=s['dev_t'],
                         dev_q=s['dev_q'], dev_rand_p=s['dev_rand_p'], conf_t=s['conf_t'], conf_rand_p=s['conf_rand_p'],
                         corr_noise=pr['corr'].get(lab, {}).get('conf', 1.0 if lab == 'MNQ Noise' else None),
                         ts_pass=c['pass_final'], ts_pass_ci=c['pass_final_ci'], ts_p2=c['pass_2'], ts_p5=c['pass_5'],
                         ts_p10=c['pass_10'], ts_p20=c['pass_20'], ts_fail20=c['fail_20'], ts_fail=c['fail_final'],
                         ts_median=c['median_sessions_to_pass'], funded120=c['funded_alive_120'],
                         dev_ts_pass=d['pass_final'], score_conf=c['score'], score_dev=d['score'],
                         y1_net=y1, y2_net_mean=y2['net_mean'], y2_monthly=round(y2['net_mean'] / 12, 0),
                         y2_p_loss=y2['p_losing_year'], contracts_per_unit=k,
                         A=bool(s['A']), B=bool(s['B']), C=bool(s['C'])))
        print(lab, flush=True)
    R = pd.DataFrame(rows)
    R['verdict'] = [verdict(r) for r in R.to_dict('records')]
    order = {'ELIGIBLE FOR APPROVAL': 0, 'SHADOW TEST': 1, 'CONTINUE RESEARCH': 2, 'REJECT': 3}
    R['_o'] = R['verdict'].map(order)
    R = R.sort_values(['_o', 'score_conf'], ascending=[True, False]).drop(columns='_o')
    R.to_csv(OUT / 'ranking.csv', index=False)
    return R


if __name__ == '__main__':
    print(main().to_string())

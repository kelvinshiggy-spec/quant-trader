"""Why did Topstep attempts started in 2025 fail?  Descriptive diagnosis of the FROZEN champion trade log
(no parameters changed, nothing selected here).  Topstep 50K Combine, 1 MNQ fixed, today's contract value.

python -m qt.masterbot.diag2025  ->  data/mb/diag2025.json + data/mb/diag2025_attempts.csv"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import regime as RG
from . import topstep_sim as TS

OUT = Path('data/mb')
WHY = {0: 'band/VWAP exit', 1: 'initial stop', 2: 'target', 3: 'end of day', 4: 'time exit', 5: 'moved stop'}


def attempts(A, size='50K', n=1):
    p = TS.plan(size); e = p['eval']
    rows = []
    for s in range(A['nd']):
        st, used, traded = TS._eval(s, A['nd'], A['tday'], A['pnl'], A['risk'], A['mae'], 0, 0, float(n), 50,
                                    float(e['target']), float(e['mdd']), 0.0, float(e['consistency']), int(e['min_days']),
                                    int(e.get('horizon_days') or 250))
        if st == 2 and s + used >= A['nd']:
            continue
        rows.append(dict(start=pd.Timestamp(A['dates'][s]), status=int(st), days=int(used), traded=int(traded)))
    return pd.DataFrame(rows)


def maxdd(x):
    c = np.cumsum(x); return float((c - np.maximum.accumulate(np.r_[0, c])[1:]).min())


def main():
    D = MD.rth('QQQ')
    days = pd.to_datetime(pd.Series(D['days']))
    X = pd.read_csv(OUT / 'trades_A_noise.csv', parse_dates=['date'])
    X['year'] = X['date'].dt.year
    X['hour'] = 9 + (30 + X['entry_min']) // 60
    lab = RG.day_labels(D); lab['date'] = pd.to_datetime(lab['date'])
    X = X.merge(lab[['date', 'trend', 'vol', 'gap', 'structure', 'abnormal']], on='date', how='left')
    daily = X.groupby('date')['usd_now'].sum().reindex(days.values, fill_value=0.0)
    res = {}
    # 1. per-year trade statistics (frozen trades)
    def ystats(g):
        dd = daily[daily.index.year == g.name]
        return pd.Series(dict(trades=len(g), win=(g['usd_now'] > 0).mean(), mean_R=g['R_net'].mean(), usd=g['usd_now'].sum(),
                              avg_win=g.loc[g.usd_now > 0, 'usd_now'].mean(), avg_loss=g.loc[g.usd_now <= 0, 'usd_now'].mean(),
                              risk_med=g['risk_usd_now'].median(), risk_p90=g['risk_usd_now'].quantile(0.9),
                              mae_p10=g['mae_usd_now'].quantile(0.1), share_stop=(g['why'] == 1).mean(),
                              day_sd=dd.std(), maxdd=maxdd(dd.values), long_R=g.loc[g.side == 1, 'R_net'].mean(),
                              short_R=g.loc[g.side == -1, 'R_net'].mean(), short_share=(g.side == -1).mean()))
    Y = X.groupby('year').apply(ystats)
    res['by_year'] = Y.round(3).reset_index().to_dict('records')
    # 2. Topstep 50K attempts by start month
    A = TS.prepare(X, days.values)
    At = attempts(A)
    At['ym'] = At['start'].dt.to_period('M').astype(str)
    At['y'] = At['start'].dt.year
    res['attempts_by_year'] = At.groupby('y').agg(starts=('status', 'size'), pass_rate=('status', lambda s: (s == 1).mean()),
                                                  fail_rate=('status', lambda s: (s == 0).mean()),
                                                  timeout=('status', lambda s: (s == 2).mean()),
                                                  med_days=('days', 'median')).round(3).reset_index().to_dict('records')
    res['attempts_2024_2026_by_month'] = At[At.y >= 2024].groupby('ym').agg(
        starts=('status', 'size'), pass_rate=('status', lambda s: (s == 1).mean()), fail_rate=('status', lambda s: (s == 0).mean()),
        med_days=('days', 'median')).round(3).reset_index().to_dict('records')
    At.to_csv(OUT / 'diag2025_attempts.csv', index=False)
    # where do 2025 attempts die: date of failure
    F = At[(At.y == 2025) & (At.status == 0)].copy()
    F['fail_date'] = [days.iloc[int(np.searchsorted(days.values, s.to_datetime64())) + d - 1] for s, d in zip(F.start, F.days)]
    res['fail_dates_2025_starts'] = F['fail_date'].dt.to_period('M').astype(str).value_counts().sort_index().to_dict()
    # 3. regimes: mix per year and R per regime per period
    for k in ('trend', 'vol', 'gap', 'structure'):
        mix = lab.assign(y=lab.date.dt.year).groupby('y')[k].value_counts(normalize=True).unstack().round(3)
        res[f'mix_{k}'] = mix.reset_index().to_dict('records')
        r = X.assign(p=np.where(X.year == 2025, '2025', np.where(X.year < 2025, '2016-24', '2026'))).groupby(['p', k])['R_net'].agg(['mean', 'size']).round(3)
        res[f'R_by_{k}'] = r.reset_index().to_dict('records')
    # 4. hours and exits
    res['R_by_hour'] = X.assign(p=np.where(X.year == 2025, '2025', np.where(X.year < 2025, '2016-24', '2026'))).groupby(['p', 'hour'])['R_net'].agg(['mean', 'size']).round(3).reset_index().to_dict('records')
    res['exits'] = X.assign(p=np.where(X.year == 2025, '2025', np.where(X.year < 2025, '2016-24', '2026')), why=X.why.map(WHY)).groupby(['p', 'why']).agg(
        share=('R_net', 'size'), mean_R=('R_net', 'mean'), usd=('usd_now', 'sum')).round(3).reset_index().to_dict('records')
    # 5. 2025 month by month
    m = X[X.year >= 2024].assign(ym=X.date.dt.to_period('M').astype(str)).groupby('ym').agg(
        trades=('R_net', 'size'), mean_R=('R_net', 'mean'), usd=('usd_now', 'sum'), risk_med=('risk_usd_now', 'median'))
    res['months_2024_2026'] = m.round(2).reset_index().to_dict('records')
    # 6. risk relative to the MLL: per-trade risk as share of $2,000
    res['risk_share_of_50k_mll'] = X.groupby('year')['risk_usd_now'].apply(lambda r: round(float((r / 2000).median()), 3)).to_dict()
    # 7. counterfactuals (descriptive only; no selection): 2025 without April, without the worst 10 days
    d25 = daily[daily.index.year == 2025]
    res['2025_total'] = round(float(d25.sum()), 0)
    res['2025_ex_april'] = round(float(d25[d25.index.month != 4].sum()), 0)
    res['2025_worst10_days'] = round(float(d25.nsmallest(10).sum()), 0)
    res['2025_best10_days'] = round(float(d25.nlargest(10).sum()), 0)
    (OUT / 'diag2025.json').write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ('by_year', 'attempts_by_year', 'fail_dates_2025_starts', '2025_total', '2025_ex_april',
                                            '2025_worst10_days', '2025_best10_days', 'risk_share_of_50k_mll')}, indent=0, default=str))


if __name__ == '__main__':
    main()

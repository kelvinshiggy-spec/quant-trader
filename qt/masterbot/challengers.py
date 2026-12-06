"""Noise Area challengers + risk-to-reward / stop / target / exit grid (spec sections 3 and 21), each ONE change vs the
frozen champion on QQQ (MNQ futures view, $ at today's contract value). Promotion test pre-registered in PROTOCOL.md.
Also: walk-forward choice of R:R, MFE/MAE analysis.  python -m qt.masterbot.challengers"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import research as R
from . import regime as RG

OUT = Path('data/mb')
RR = [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0]


def grid(D, L):
    up = (D['prev_ref'] > D['sma20'])
    ev = MD.econ_flags(D['days'])
    rv = MD.rvol_matrix(D, 14, 1.0)
    G = {}
    G['price_action_confirm'] = dict(kw=dict(pa=1))
    G['market_structure_confirm'] = dict(kw=dict(struct=1))
    G['relative_volume_gt_1'] = dict(kw=dict(rvol=1, rvol_mat=rv))
    for k in (1.0, 1.5, 2.5, 3.0):
        G[f'stop_{k}_bands'] = dict(kw=dict(stop_k=k), fam='stop_k', val=k)
    G['stop_2.0_bands'] = dict(kw={}, fam='stop_k', val=2.0, base=True)
    for k in (0.25, 0.5):
        G[f'stop_atr_{k}'] = dict(kw=dict(stop_mode=1, atr_k=k), fam='atr', val=k)
    for k in (0.0025, 0.005):
        G[f'stop_fixed_{k * 100:.2f}pct'] = dict(kw=dict(stop_mode=2, atr_k=k), fam='fixed', val=k)
    G['no_stop'] = dict(kw=dict(stop_k=0.0))
    for r in RR:
        if r == 1.5:
            G['rr_1:1.5'] = dict(kw={}, fam='rr', val=r, base=True)
        else:
            G[f'rr_1:{r}'] = dict(kw=dict(tgt_k=2.0 * r), fam='rr', val=r)
    G['no_target'] = dict(kw=dict(tgt_k=0.0))
    for b in (1.0, 2.0):
        G[f'breakeven_at_{b / 2:.1f}R'] = dict(kw=dict(be_k=b), fam='be', val=b)
    for t in (2.0, 3.0, 4.0):
        G[f'trail_{t / 2:.1f}R'] = dict(kw=dict(trail_k=t), fam='trail', val=t)
    G['partial_50pct_at_1R_then_BE'] = dict(kw=dict(partial=1.0))
    G['time_exit_14:00'] = dict(kw=dict(tex=270), fam='tex', val=270)
    G['time_exit_15:00'] = dict(kw=dict(tex=330), fam='tex', val=330)
    G['morning_checks_only'] = dict(kw=dict(last=149))
    G['afternoon_checks_only'] = dict(kw=dict(first=149))
    n = len(D['days'])
    def mask(skip):
        a = np.full(n, 2, np.int64); a[skip] = 0; return a
    G['skip_fomc'] = dict(allow=mask(ev['fomc']))
    G['skip_cpi_nfp'] = dict(allow=mask(ev['cpi'] | ev['nfp']))
    G['skip_abnormal'] = dict(allow=mask(L['abnormal'].to_numpy()))
    G['skip_breakout_day'] = dict(allow=mask(L['breakout_day'].to_numpy()))
    G['skip_small_gap'] = dict(allow=mask((L['gap'] == 'small').to_numpy()))
    G['trend_aligned_only'] = dict(allow=np.where(up, 1, -1).astype(np.int64))
    return G


def daily(X, days):
    s = X.groupby('date')['usd_now'].sum() if len(X) else pd.Series(dtype=float)
    return s.reindex(pd.to_datetime(pd.Series(days)).values, fill_value=0.0)


def main():
    D = MD.rth('QQQ'); L = RG.day_labels(D)
    base = R.run_noise(D, 'QQQ')
    bd = daily(base, D['days'])
    dates = bd.index.values
    dev = dates < R.DEV_END; conf = (dates >= R.DEV_END) & (dates < R.CONF_END)
    G = grid(D, L)
    rows = []
    trades = {}
    for name, g in G.items():
        kw = dict(g.get('kw', {}))
        X = R.run_noise(D, 'QQQ', allow=g.get('allow'), **kw)
        trades[name] = X
        dd = daily(X, D['days'])
        diff = (dd - bd).to_numpy()
        td = R.tstat(diff[dev])
        s = R.summary(X); sd_, sc_ = R.summary(X[X['date'].values < R.DEV_END]), R.summary(X[(X['date'].values >= R.DEV_END) & (X['date'].values < R.CONF_END)])
        rows.append(dict(config=name, fam=g.get('fam'), val=g.get('val'), base=bool(g.get('base')),
                         n=s['n'], win_rate=s['win_rate'], mean_R=s['mean_R'], pf=s['pf'], net_usd=s['net_usd'],
                         max_dd_usd=s['max_dd_usd'], realised_rr=s['realised_rr'], avg_hold_min=s['avg_hold_min'],
                         stop_rate=s['stop_rate'], target_rate=s['target_rate'],
                         dev_net=sd_['net_usd'], conf_net=sc_['net_usd'], dev_pf=sd_['pf'], conf_pf=sc_['pf'],
                         dev_maxdd=sd_['max_dd_usd'], conf_maxdd=sc_['max_dd_usd'],
                         dev_diff_per_day=float(diff[dev].mean()), dev_diff_t=td, dev_diff_p=R.pval(td, int(dev.sum())),
                         conf_diff_per_day=float(diff[conf].mean()), conf_diff_t=R.tstat(diff[conf]),
                         sharpe=float(dd.mean() / dd.std() * np.sqrt(252)) if dd.std() > 0 else None,
                         cost2x_net=R.summary(R.run_noise(D, 'QQQ', allow=g.get('allow'), cost_mult=2, **dict(g.get('kw', {}))))['net_usd']))
    T = pd.DataFrame(rows)
    nb = ~T['base']
    T.loc[nb, 'holm_p'] = R.holm(T.loc[nb, 'dev_diff_p'].fillna(1).to_numpy())
    bdd = R.max_dd(bd.to_numpy())
    # neighbours: within a numeric family, adjacent settings must also beat the champion on DEV
    T['neighbours_better'] = None
    for fam, g in T[T['fam'].notna()].groupby('fam'):
        g = g.sort_values('val')
        names = g['config'].tolist()
        for i, nm in enumerate(names):
            nbs = [names[j] for j in (i - 1, i + 1) if 0 <= j < len(names)]
            T.loc[T['config'] == nm, 'neighbours_better'] = bool(all(T.loc[T['config'] == x, 'dev_diff_per_day'].iloc[0] >= 0 for x in nbs))
    T['promote'] = (nb & (T['holm_p'] < 0.05) & (T['dev_diff_per_day'] > 0) & (T['conf_diff_per_day'] > 0)
                    & (T['max_dd_usd'] >= bdd) & (T['neighbours_better'].fillna(True).astype(bool)))
    T.to_csv(OUT / 'noise_challengers.csv', index=False)
    # walk-forward R:R: each year use the R:R with the best mean daily $ over all prior years (anchored)
    rrd = {r: daily(trades['rr_1:1.5' if r == 1.5 else f'rr_1:{r}'], D['days']) for r in RR}
    years = sorted(set(pd.DatetimeIndex(dates).year))
    wf, picks = [], {}
    for y in years[2:]:
        prior = pd.DatetimeIndex(dates).year < y
        best = max(RR, key=lambda r: rrd[r].to_numpy()[prior].mean())
        picks[int(y)] = best
        wf.append(rrd[best][pd.DatetimeIndex(dates).year == y])
    wf = pd.concat(wf)
    champ_same = bd[bd.index >= wf.index[0]]
    wf_res = dict(picks=picks, wf_net=float(wf.sum()), champion_net_same_years=float(champ_same.sum()),
                  wf_maxdd=R.max_dd(wf.to_numpy()), champion_maxdd=R.max_dd(champ_same.to_numpy()),
                  wf_sharpe=float(wf.mean() / wf.std() * np.sqrt(252)), champion_sharpe=float(champ_same.mean() / champ_same.std() * np.sqrt(252)))
    # MFE / MAE analysis on the champion
    X = base.copy()
    X['mfe_R'] = X['mfe'] / X['risk']; X['mae_R'] = X['mae'] / X['risk']
    after = []
    for r in X.itertuples():
        i, xb, s = r.sess, r.xb, r.side
        if xb >= 389:
            after.append(0.0); continue
        seg_h, seg_l = D['h'][i, xb + 1:], D['l'][i, xb + 1:]
        fav = (seg_h.max() - r.exit) if s == 1 else (r.exit - seg_l.min())
        after.append(max(fav, 0.0) / r.risk)
    X['post_exit_fav_R'] = after
    q = lambda s: {f'p{int(k * 100)}': round(float(s.quantile(k)), 3) for k in (0.1, 0.25, 0.5, 0.75, 0.9)}
    win, lose = X[X['usd_now'] > 0], X[X['usd_now'] <= 0]
    mm = dict(mfe_R_all=q(X['mfe_R']), mae_R_all=q(X['mae_R']), mae_R_winners=q(win['mae_R']), mfe_R_losers=q(lose['mfe_R']),
              share_losers_with_mfe_ge_1R=round(float((lose['mfe_R'] >= 1).mean()), 3),
              share_winners_with_mae_le_minus_0_5R=round(float((win['mae_R'] <= -0.5).mean()), 3),
              share_trades_reaching_target_1_5R=round(float((X['mfe_R'] >= 1.5).mean()), 3),
              stopped_then_target_reached_later=round(float(((X['why'] == 1) & (X['post_exit_fav_R'] >= 2.5)).sum() / max((X['why'] == 1).sum(), 1)), 3),
              signal_exit_missed_R_mean=round(float(X.loc[X['why'] == 0, 'post_exit_fav_R'].mean()), 3),
              target_exit_further_R_mean=round(float(X.loc[X['why'] == 2, 'post_exit_fav_R'].mean()), 3),
              exit_mix={str(k): int(v) for k, v in X['why'].value_counts().items()},
              mfe_capture=round(float((X['pnl'] / X['mfe'].where(X['mfe'] > 0)).median()), 3))
    X[['date', 'side', 'entry_min', 'hold_min', 'R_net', 'usd_now', 'mfe_R', 'mae_R', 'post_exit_fav_R', 'why']].to_csv(OUT / 'champion_mfe_mae.csv', index=False)
    json.dump(dict(walk_forward_rr=wf_res, mfe_mae=mm, champion_maxdd=bdd), open(OUT / 'challengers.json', 'w'), indent=1, default=str)
    pd.set_option('display.width', 250)
    print(T[['config', 'n', 'win_rate', 'mean_R', 'pf', 'net_usd', 'max_dd_usd', 'dev_diff_per_day', 'dev_diff_t', 'holm_p', 'conf_diff_per_day', 'neighbours_better', 'promote']].to_string())
    print(json.dumps(wf_res, default=str)); print(json.dumps(mm))


if __name__ == '__main__':
    main()

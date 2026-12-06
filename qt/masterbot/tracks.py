"""Tracks A / B / C, Topstep grids, regime map, Monte Carlo, personal-account analysis.
python -m qt.masterbot.tracks  (after track_a, challengers and orb_study)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import research as R
from . import regime as RG
from . import topstep_study as TSS
from .orb_study import ENTRIES, one

OUT = Path('data/mb')
IBKR_MARGIN = {'MNQ': 5923, 'MES': 3285, 'MYM': 1725, 'M2K': 1245, 'MGC': 4395, 'MCL': 1875, 'NQ': 59232, 'ES': 32847}


def orb_choice() -> dict:
    """The ORB configuration carried into Tracks B/C: a DEV passer if any (most robust = best neighbour median),
    otherwise the strongest pre-registered primary hypothesis (shadow only)."""
    p = OUT / 'orb_dev_passers_index.csv'          # stage 2 run on every index/futures-proxy stage-1 passer
    if p.exists():
        D = pd.read_csv(p)
        D = D[D['dev_pass'] & D['sym'].isin(['QQQ', 'SPY', 'IWM', 'DIA', 'GLD'])]
        if len(D):
            G = pd.read_parquet(OUT / 'orb_grid.parquet')
            if 'neighbour_median_dev_R' not in D:
                D = D.merge(G[['sym', 'm', 'entry', 'filter', 'stop', 'rr', 'neighbour_median_dev_R']], on=['sym', 'm', 'entry', 'filter', 'stop', 'rr'])
            # robustness on DEV only: the entry family with the most DEV passers (isolated cells in a family that is
            # negative overall are not robust), then the best neighbour median, then t
            fam = D['entry'].value_counts().idxmax()
            r = D[D['entry'] == fam].sort_values(['neighbour_median_dev_R', 'dev_t'], ascending=False).iloc[0]
            return dict(sym=r['sym'], m=int(r['m']), entry=r['entry'], filter=r['filter'], stop=r['stop'], rr=float(r['rr']),
                        first_only=0, last_entry=150, source=f'DEV passer (most robust: {fam} family, best neighbour median)')
    P = pd.read_csv(OUT / 'orb_primary.csv').sort_values('dev_t', ascending=False).iloc[0]
    return dict(sym=P['sym'], m=int(P['m']), entry='break', filter='gap', stop=P['stop'], rr=float(P['rr']),
                first_only=1, last_entry=360, source='primary hypothesis (failed validation; shadow only)')


def orb_trades(cfg) -> tuple[pd.DataFrame, dict]:
    D = MD.rth(cfg['sym']); feat = MD.orb_features(D, cfg['m'])
    e = [k for k, v in ENTRIES.items() if v == cfg['entry']][0]
    X = one(cfg['sym'], 'futures', cfg['m'], e, cfg['filter'], cfg['stop'], cfg['rr'], feat, D,
            first_only=cfg['first_only'], last_entry=cfg['last_entry'])
    return X, D


def combine(N: pd.DataFrame, O: pd.DataFrame, Do: dict, sym_o: str) -> pd.DataFrame:
    """Noise priority, one position per instrument group, confluence adds nothing. ORB enters only while Noise is flat;
    if Noise enters while an ORB trade is open, the ORB trade is closed at that bar's open (market, costs paid)."""
    f = R.FUT[sym_o]; usd = f['ratio'] * f['usd_pt']; hs = 0.5 * f['tick'] / f['ratio']; last = float(Do['c'][-1, -1])
    keep = []
    nb = {d: g[['eb', 'xb', 'side']].to_numpy() for d, g in N.groupby('date')}
    for r in O.itertuples():
        nt = nb.get(r.date)
        if nt is not None and any(a <= r.eb < b for a, b, _ in nt):
            continue                                                   # Noise in position: ORB not taken
        row = r._asdict()
        if nt is not None:
            later = [a for a, b, _ in nt if r.eb < a < r.xb]
            if later:
                t = int(min(later)); px = float(Do['o'][r.sess, t])
                pnl = r.side * (px - r.entry) - hs
                row.update(xb=t, exit=px, pnl=pnl, why=6)
                sc = last / r.entry
                row['usd_now'] = pnl * usd * sc - f['comm_ibkr']; row['usd'] = pnl * usd - f['comm_ibkr']
                row['R_net'] = row['usd_now'] / r.risk_usd_now
        keep.append(row)
    K = pd.DataFrame(keep).drop(columns=['Index'], errors='ignore')
    C = pd.concat([N.assign(strategy='noise'), K.assign(strategy='orb')], ignore_index=True)
    C['hold_min'] = (C['xb'] - C['eb'])
    return C.sort_values(['date', 'eb']).reset_index(drop=True)


def monte_carlo(X, n=2000, seed=3, col='usd_now'):
    rng = np.random.default_rng(seed)
    u = X[col].to_numpy(float)
    dd = np.array([R.max_dd(rng.permutation(u)) for _ in range(n)])
    return dict(trade_order_shuffles=n, maxdd_median=round(float(np.median(dd)), 0), maxdd_p95=round(float(np.quantile(dd, 0.05)), 0),
                maxdd_p99=round(float(np.quantile(dd, 0.01)), 0))


def block_boot_stats(X, days, n=500, seed=5):
    rng = np.random.default_rng(seed)
    d = X.groupby('date')['usd_now'].sum().reindex(pd.to_datetime(pd.Series(days)).values, fill_value=0.0).to_numpy()
    yrs, dds = [], []
    for _ in range(n):
        st = rng.integers(0, len(d) - 20, int(np.ceil(252 / 20)))
        y = np.concatenate([d[s:s + 20] for s in st])[:252]
        yrs.append(y.sum()); dds.append(R.max_dd(y))
    return dict(one_year_net_p5=round(float(np.quantile(yrs, 0.05)), 0), one_year_net_median=round(float(np.median(yrs)), 0),
                one_year_net_p95=round(float(np.quantile(yrs, 0.95)), 0), p_losing_year=round(float(np.mean(np.array(yrs) < 0)), 3),
                one_year_maxdd_median=round(float(np.median(dds)), 0), one_year_maxdd_p5=round(float(np.quantile(dds, 0.05)), 0))


def walk_forward_oos(X):
    """Anchored yearly walk-forward of the frozen rules: every year is scored with rules fixed before it (the champion
    has no re-fitted parameters, so walk-forward = per-year out-of-sample record)."""
    return {int(y): R.summary(g)['net_usd'] for y, g in X.groupby(pd.to_datetime(X['date']).dt.year)}


def personal(X, days, caps=(1000, 2500, 5000, 10000, 25000, 50000), risk_pct=(0.01, 0.02), sym='MNQ', seed=9):
    """Integer contracts sized from equity (risk_pct x equity / stop $), IBKR what-if initial margin per contract
    must fit in equity; compounding daily path; risk of ruin = P(equity < 50% of start within 1 year) by bootstrap."""
    d_trades = {d: g for d, g in X.groupby('date')}
    alld = pd.to_datetime(pd.Series(days)).values
    rng = np.random.default_rng(seed)
    out = []
    for cap in caps:
        for rp in risk_pct:
            def path(order):
                eq = cap; pk = cap; mdd = 0.0; ruin = False; daily = []; n_tr = 0; skipped = 0
                for di in order:
                    g = d_trades.get(alld[di]); pnl = 0.0
                    if g is not None:
                        for t in g.itertuples():
                            n = int(rp * eq // t.risk_usd_now)
                            n = min(n, int(eq // IBKR_MARGIN[sym]))
                            if n <= 0:
                                skipped += 1; continue
                            pnl += n * t.usd_now; n_tr += 1
                    eq += pnl; daily.append(pnl); pk = max(pk, eq); mdd = min(mdd, eq - pk)
                    if eq < 0.5 * cap:
                        ruin = True
                return eq, mdd, ruin, daily, n_tr, skipped
            last = np.arange(len(alld) - 252, len(alld))
            eq, mdd, ruin, daily, ntr, sk = path(last)
            ru = []; fin = []
            for _ in range(300):
                st = rng.integers(0, len(alld) - 20, 13)
                order = np.concatenate([np.arange(s, s + 20) for s in st])[:252]
                e2, m2, r2, _, _, _ = path(order)
                ru.append(r2); fin.append(e2 - cap)
            dl = np.array(daily)
            out.append(dict(capital=cap, risk_pct=rp, instrument=sym, ibkr_initial_margin=IBKR_MARGIN[sym],
                            last_12m_net=round(eq - cap, 0), last_12m_trades=ntr, last_12m_skipped_trades=sk,
                            last_12m_maxdd=round(mdd, 0), mean_daily=round(float(dl.mean()), 2),
                            mean_weekly=round(float(dl.mean() * 5), 2), mean_monthly=round(float(dl.mean() * 21), 2),
                            boot_1y_net_median=round(float(np.median(fin)), 0), boot_1y_net_p5=round(float(np.quantile(fin, 0.05)), 0),
                            risk_of_ruin_50pct_1y=round(float(np.mean(ru)), 3), feasible=bool(ntr > 0)))
    return out


def goals(X, days):
    d = X.groupby('date')['usd_now'].sum().reindex(pd.to_datetime(pd.Series(days)).values, fill_value=0.0)
    last = d.iloc[-252:]
    per = dict(all_years=float(d.mean()), last_12m=float(last.mean()))
    res = {}
    for g, daily in (('100_per_day', 100), ('200_per_day', 200), ('1000_per_week', 200)):
        res[g] = {k: dict(mnq_contracts_needed=math.ceil(daily / v) if v > 0 else None,
                          worst_drawdown_at_that_size=round(R.max_dd(d.to_numpy()) * math.ceil(daily / v), 0) if v > 0 else None,
                          share_of_days_meeting_goal_1_contract=round(float((d >= daily).mean()), 3))
                  for k, v in per.items()}
    res['avg_daily_per_mnq'] = {k: round(v, 2) for k, v in per.items()}
    return res


def regime_map(N, O, D_n, D_o):
    Ln, Lo = RG.day_labels(D_n), RG.day_labels(D_o)
    out = {}
    for col in ('trend', 'structure', 'vol', 'gap', 'consolidation', 'breakout_day', 'reversal_day', 'abnormal', 'event', 'open_mom'):
        rows = {}
        for name, X, L in (('noise', N, Ln), ('orb', O, Lo)):
            Y = X.merge(L[['date', col]], on='date', how='left')
            for k, g in Y.groupby(col):
                d, c, _ = R.split(g)
                rows.setdefault(str(k), {})[name] = dict(n=len(g), mean_R=round(float(g['R_net'].mean()), 4),
                                                         dev_R=round(float(d['R_net'].mean()), 4) if len(d) else None,
                                                         conf_R=round(float(c['R_net'].mean()), 4) if len(c) else None,
                                                         t=round(R.tstat(g['R_net']), 2))
        out[col] = rows
    return out


def main():
    res = {}
    Dn = MD.rth('QQQ')
    N = R.run_noise(Dn, 'QQQ')
    cfg = orb_choice()
    O, Do = orb_trades(cfg)
    C = combine(N, O, Do, cfg['sym'])
    days = Dn['days']
    res['orb_config'] = cfg
    for name, X in (('A_noise', N), ('B_orb', O), ('C_combined', C)):
        d, c, f = R.split(X)
        res[name] = dict(full=R.summary(X), dev=R.summary(d), conf=R.summary(c), by_year=walk_forward_oos(X),
                         monte_carlo=monte_carlo(X), block_bootstrap_1y=block_boot_stats(X, days),
                         daily_sharpe=round(float((lambda s: s.mean() / s.std() * np.sqrt(252))(
                             X.groupby('date')['usd_now'].sum().reindex(pd.to_datetime(pd.Series(days)).values, fill_value=0.0))), 3))
        X.to_csv(OUT / f'trades_{name}.csv', index=False)
    res['C_orb_trades_kept'] = int((C['strategy'] == 'orb').sum()); res['B_orb_trades'] = int(len(O))
    res['C_orb_truncated_by_noise'] = int((C['why'] == 6).sum())
    res['regime_map'] = regime_map(N, O, Dn, Do)
    # Topstep grids
    tg = {}
    for name, X in (('A_noise', N), ('B_orb', O), ('C_combined', C)):
        G = TSS.grid(X, days)
        G['track'] = name
        tg[name] = G
    G = pd.concat(tg.values())
    G.to_csv(OUT / 'topstep_grid.csv', index=False)
    best = []
    for (track, size), g in G.groupby(['track', 'size']):
        r = TSS.rank(g).iloc[0]
        best.append((track, size, r['sizing']))
    rob = []
    for track, size, sz in best:
        X = {'A_noise': N, 'B_orb': O, 'C_combined': C}[track]
        k, v = sz.split(':')
        rr = TSS.robustness(X, days, size, (k, float(v) if k != 'fixed' else int(v)), n_boot=60, n_rand=60)
        rr['track'] = track
        rob.append(rr)
    res['topstep_best_robustness'] = rob
    res['personal_A'] = personal(N, days)
    res['personal_C'] = personal(C, days)
    res['income_goals_A'] = goals(N, days)
    json.dump(res, open(OUT / 'tracks.json', 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('orb_config', 'C_orb_trades_kept', 'B_orb_trades')}, default=str))
    for nm in ('A_noise', 'B_orb', 'C_combined'):
        print(nm, {k: res[nm]['full'][k] for k in ('n', 'win_rate', 'mean_R', 't', 'pf', 'net_usd', 'max_dd_usd')}, res[nm]['daily_sharpe'])
    print(pd.DataFrame(rob).to_string())


if __name__ == '__main__':
    main()

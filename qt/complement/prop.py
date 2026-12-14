"""Stage D of qt/complement/PROTOCOL.md: Topstep 50K Combine + funded XFA at equal dollar risk, single markets and
multi-market rules (equal split, strongest-setup scanner, MNQ first), size frontier, correlation and losing-streak overlap.

Units: 1 unit = the median initial risk ($, today's value, incl. commission) of one MNQ Noise trade. A stream's trades
are rescaled by (MNQ median risk / stream median risk), so 3 units on any market risks what 3 MNQ risks on Noise.
Simulator: qt/dual/sim.py (pre-registered taper policy). Same-day trades on several markets are processed in entry
order with each trade's own worst open P&L (overlap approximation, stated in the report)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from qt.dual import sim as S
from qt.masterbot import research as R
from . import data as CD
from .study import CONF, DEV, OUT, daily, per

TS_DEV = ('2017-01-01', '2022-12-31')


def load_trades(micro, fam, name):
    return pd.read_parquet(OUT / 'trades' / f'{micro}_{fam}_{name}.parquet')


def unit_scale(X, ref_risk):
    return float(ref_risk / X['risk_usd'].median())


def to_stream(X, scale, tag):
    return pd.DataFrame(dict(date=pd.to_datetime(X['date']).dt.date, pnl=X['usd'] * scale,
                             mae=np.minimum(X['mae_usd'], 0) * scale, risk=X['risk_usd'] * scale,
                             entry_min=X['eb'], exit_min=X['xb'], strength=X['strength'], tag=tag,
                             strategy='noise'))


def sessions_all():
    N = CD.load('MNQ')
    return [pd.Timestamp(d).date() for d in N['days'][N['ok']]]


def ts_eval(T, sessions, p):
    H = S.prepare(T, sessions)
    out = {}
    for lab, per_ in (('dev', TS_DEV), ('conf', CONF)):
        Rr = S.run_all(H, p, *per_)
        e = S.eval_stats(Rr)
        e['pass_final_ci'] = S.boot_ci(Rr, 'pass_final')
        f = S.funded_all(H, S.pol(1, 0, dps=0.0, consec_L=0, near_x=0.0), *per_)
        e.update({f'funded_{k}': v for k, v in f.items()})
        e['score'] = round(e['pass_final'] + e['pass_20'] - e['fail_20'], 4)
        out[lab] = e
    return out


def scanner(T):
    """One position at a time across markets; ties at the same minute -> largest strength."""
    T = T.sort_values(['date', 'entry_min', 'strength'], ascending=[True, True, False])
    keep = []
    busy_day, busy_until = None, -1
    for idx, r in zip(T.index, T.itertuples()):
        if r.date != busy_day:
            busy_day, busy_until = r.date, -1
        if r.entry_min > busy_until:
            keep.append(idx); busy_until = r.exit_min
    return T.loc[keep]


def mnq_first(T, mnq_tag):
    """Causal MNQ priority: every MNQ trade is taken; another market's trade is taken only if MNQ is not in a position
    at that trade's entry minute (known in real time). The first draft filtered on "days without an MNQ trade", which
    is only known after the close (look-ahead) and inflated the range-fade combination; it is not used."""
    keep = []
    for d, g in T.groupby('date', sort=False):
        m = g[g['tag'] == mnq_tag]
        iv = list(zip(m['entry_min'], m['exit_min']))
        for idx, r in zip(g.index, g.itertuples()):
            if r.tag == mnq_tag or not any(a <= r.entry_min < b for a, b in iv):
                keep.append(idx)
    return T.loc[keep]


def streak_overlap(dmat: pd.DataFrame):
    """Share of losing days where >= 2 markets lose; worst common 20-day drawdown."""
    lose = (dmat < 0)
    traded = (dmat != 0)
    any_l = lose.any(axis=1)
    multi = (lose.sum(axis=1) >= 2)
    return dict(days_with_loss=int(any_l.sum()), share_multi_loss=round(float(multi[any_l].mean()), 3),
                both_traded_days=int((traded.sum(axis=1) >= 2).sum()))


def main(selection: dict):
    """selection: {label: (micro, fam, name)} streams to evaluate; must include 'MNQ Noise' = ('MNQ','N','noise')."""
    sessions = sessions_all()
    days_idx = pd.to_datetime(pd.Series(sessions))
    base = load_trades('MNQ', 'N', 'noise')
    ref = float(base['risk_usd'].median())
    res = dict(unit_risk_usd=round(ref, 1), streams={}, combos={}, frontier={}, corr={})
    streams = {}
    for lab, (m, fam, name) in selection.items():
        X = load_trades(m, fam, name)
        if len(X) == 0:
            continue
        k = unit_scale(X, ref)
        N = CD.load(m)
        streams[lab] = to_stream(X, k, lab)
        r = ts_eval(streams[lab], sessions, S.pol(3, 0))
        r['contracts_per_unit'] = round(k, 2)
        r['micro_notional'] = round(float(N['notional']), 0)
        res['streams'][lab] = r
        print('stream', lab, r['conf']['pass_final'], r['conf']['pass_20'], r['conf']['fail_20'], flush=True)
    # size frontier for the single streams (1, 2, 3 units)
    for lab, T in streams.items():
        fr = {}
        for n in (1, 2, 3):
            fr[n] = ts_eval(T, sessions, S.pol(n, 0, near_n=1))['conf']
        res['frontier'][lab] = fr
    # daily correlation and overlap among the primary markets' streams
    dm = {}
    for lab, T in streams.items():
        s = pd.Series(0.0, index=days_idx)
        g = T.groupby(pd.to_datetime(T['date']))['pnl'].sum()
        dm[lab] = s.add(g, fill_value=0.0)
    D = pd.DataFrame(dm)
    for lab in D:
        if lab == 'MNQ Noise':
            continue
        for a_, b_ in (('dev', DEV), ('conf', CONF)):
            x = D.loc[(D.index >= pd.Timestamp(b_[0])) & (D.index <= pd.Timestamp(b_[1]))]
            res['corr'].setdefault(lab, {})[a_] = round(float(x['MNQ Noise'].corr(x[lab])), 3)
        x = D.loc[(D.index >= pd.Timestamp(CONF[0])) & (D.index <= pd.Timestamp(CONF[1]))]
        off = x['MNQ Noise'] == 0
        # descriptive only: whether a day ends without a Noise trade is known after the close
        res['corr'][lab]['conf_pnl_on_noise_flat_days_descriptive'] = round(float(x.loc[off, lab].sum()), 0)
        res['corr'][lab]['conf_days_traded_on_noise_flat_days'] = int((x.loc[off, lab] != 0).sum())
        res['corr'][lab]['conf_pnl_on_noise_trade_days'] = round(float(x.loc[~off, lab].sum()), 0)
    return res, streams, D


def combos(streams: dict, groups: dict, sessions):
    """groups: {name: [labels]} -> equal split, scanner, MNQ-first for each group."""
    out = {}
    for g, labs in groups.items():
        labs = [l for l in labs if l in streams]
        if len(labs) < 2:
            continue
        allT = pd.concat([streams[l] for l in labs], ignore_index=True)
        split = allT.copy(); split[['pnl', 'mae', 'risk']] /= len(labs)
        out[f'{g} | equal split'] = ts_eval(split, sessions, S.pol(3, 0))
        out[f'{g} | all at full size'] = ts_eval(allT, sessions, S.pol(3, 0))
        out[f'{g} | strongest-setup scanner'] = ts_eval(scanner(allT), sessions, S.pol(3, 0))
        if 'MNQ Noise' in labs:
            out[f'{g} | MNQ priority (others only while MNQ flat)'] = ts_eval(mnq_first(allT, 'MNQ Noise'), sessions, S.pol(3, 0))
        print('combo', g, flush=True)
    return out


def noise_frontier(sessions, units=(1.0, 1.5, 2.0, 2.5, 3.0), flips=0):
    """MNQ Noise alone at fractional unit sizes (stream rescaled, same 3-unit policy): the risk-matched yardstick.
    flips > 0: zero-edge control (each trade's direction flipped at random, mean over `flips` seeds)."""
    X = load_trades('MNQ', 'N', 'noise')
    out = {}
    for u in units:
        T = to_stream(X, u / 3.0, 'MNQ Noise')
        if flips:
            acc = []
            for sd in range(flips):
                rng = np.random.default_rng(sd); f = rng.random(len(X)) < 0.5
                c = float(CD.load('MNQ')['comm']) * u / 3.0
                Tf = T.copy()
                Tf['pnl'] = np.where(f, -(T['pnl'] + c) - c, T['pnl'])
                Tf['mae'] = np.where(f, np.minimum(0, -(X['mfe_usd'] * u / 3.0 + c) - c), T['mae'])
                acc.append(ts_eval(Tf, sessions, S.pol(3, 0)))
            out[u] = {lab: {k: float(np.mean([a[lab][k] for a in acc])) for k in acc[0][lab]
                            if isinstance(acc[0][lab][k], (int, float)) and acc[0][lab][k] is not None}
                      for lab in ('dev', 'conf')}
        else:
            out[u] = ts_eval(T, sessions, S.pol(3, 0))
    return out

"""Run the personal capital growth model and write data/capital/*.json|csv.

python -m qt.capital.run [trades_csv]

Inputs: frozen champion trade log (data/mb/trades_A_noise.csv, copied from
/mnt/project-files/quant-trader/masterbot-2026-12-06/data/), configs in qt/capital/config/."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from qt.core import propsim as ps
from qt.masterbot.firms_funded import generic
from qt.masterbot.speed12 import daily_stop

from . import margin as M
from .sim import LadderCfg, PersonalCfg, block_paths, ladder, personal, settle

CFG = Path(__file__).resolve().parent / 'config'
OUT = Path('data/capital')


def load_cfg():
    return {k: json.loads((CFG / f'{k}.json').read_text()) for k in ('topstep_eval', 'topstep_xfa', 'personal_ibkr', 'growth_model')}


def series(trades_csv: str, ev: dict):
    T = generic(trades_csv)
    S1 = ps.daily(T)
    cal = list(S1['date'])
    per = ev['daily_profit_stop_usd'] / ev['contracts']
    SE = ps.daily(daily_stop(T, per), calendar=cal)
    SR = ps.daily(daily_stop(T, ev['daily_profit_stop_usd'] / ev['reduced_contracts']), calendar=cal)
    for X in (SE, SR):
        assert list(X['date']) == cal
    f = lambda S: (S['P'].to_numpy(np.float64), S['W'].to_numpy(np.float64))  # noqa: E731
    return np.array(cal), f(S1), f(SE), f(SR)


def haircut(s, h):
    """Remove h x the average trade-day P&L from every trade day (P and W); no-trade days stay flat."""
    if not h:
        return s
    P, W = s
    t = (P != 0) | (W != 0)
    m = h * P[t].mean()
    return (np.where(t, P - m, P), np.where(t, W - m, W))


def ladder_cfg(cfg) -> LadderCfg:
    ev, x = cfg['topstep_eval'], cfg['topstep_xfa']
    r, xr = ev['rules'], x['rules']
    return LadderCfg(eval_n=ev['contracts'], eval_reduced_n=ev['reduced_contracts'],
                     reduce_after_losing_days=ev['reduce_to_contracts_after_losing_days'], target=r['profit_target_usd'],
                     mll=r['max_loss_limit_usd'], dll=r['daily_loss_limit_usd'], consistency=r['consistency_best_day_share'],
                     min_days=r['min_trading_days'], monthly_fee=ev['monthly_fee_usd'], activation_fee=ev['activation_fee_usd'],
                     api_monthly=ev['api_monthly_usd'], fund_n=x['contracts'], cushion=x['payout_cushion_usd'],
                     win_days=xr['payout_needs_winning_days'], win_usd=xr['winning_day_min_usd'],
                     pay_pct=xr['payout_share_of_balance'], pay_cap=xr['payout_cap_usd'], min_payout=xr['min_payout_usd'],
                     split=xr['profit_split_trader'], start_slots=x['ladder']['start_slots'], max_slots=x['ladder']['max_slots'],
                     add_slot_per_open_slot=x['ladder']['add_slot_when_net_payouts_exceed_usd_per_open_slot'])


def run_ladders(idx, s1, se, sr, L: LadderCfg):
    n, H = idx.shape
    pay = np.zeros((n, H)); fee = np.zeros((n, H)); nf = np.zeros((n, H), np.int64)
    cnt = np.zeros((n, 4))
    t = L.tuple()
    for j in range(n):
        ix = idx[j]
        r = ladder(se[0][ix], se[1][ix], sr[0][ix], sr[1][ix], s1[0][ix], s1[1][ix], *t)
        pay[j], fee[j], nf[j] = r[0], r[1], r[2]
        cnt[j] = r[4:8]
    return pay, fee, nf, cnt


def q(a, p):
    return float(np.quantile(a, p))


def summarise(idx, s1, pay, fee, nf, cnt, g, pc: PersonalCfg, label: str):
    H = idx.shape[1]
    P1 = s1[0][idx]; W1 = s1[1][idx]
    rows = []
    yrs = H // 252
    ladder_rows = []
    for y in range(1, yrs + 1):
        e = y * 252
        gp = pay[:, :e].sum(1); gf = fee[:, :e].sum(1)
        ladder_rows.append(dict(source=label, year=y, payouts_p50=round(q(gp, .5)), payouts_mean=round(float(gp.mean())),
                                payouts_p10=round(q(gp, .1)), payouts_p90=round(q(gp, .9)), fees_mean=round(float(gf.mean())),
                                net_mean=round(float((gp - gf).mean())), net_p10=round(q(gp - gf, .1)),
                                p_net_loss=round(float((gp - gf < 0).mean()), 3),
                                funded_at_end_mean=round(float(nf[:, e - 1].mean()), 2),
                                p_zero_payouts=round(float((gp <= 0).mean()), 3)))
    policies = [(sh, 0.0) for sh in g['reinvest_shares']] + [(sh, pc.capital_per_contract) for sh in g.get('fill_first_then', [])]
    for tax in g['tax_sensitivity']:
        for share, full in policies:
            dep, kept, taxes, oop = settle(pay, fee, tax, share, g['transfer_delay_sessions'], full_until=full)
            snap = personal(P1, W1, dep, pc)
            for e, s in snap.items():
                E = s['E']; D = s['deposits']
                k_e = kept if e == H else None
                rows.append(dict(source=label, payout_tax=tax, reinvest=share,
                                 policy=(f'100% until ${full:,.0f} deposited, then {int(100 * share)}%' if full else f'{int(100 * share)}%'),
                                 year=e // 252,
                                 deposits_mean=round(float(D.mean())), deposits_p50=round(q(D, .5)),
                                 equity_p10=round(q(E, .1)), equity_p50=round(q(E, .5)), equity_mean=round(float(E.mean())),
                                 equity_p90=round(q(E, .9)),
                                 trading_pnl_p50=round(q(s['trade_pnl'], .5)), trading_pnl_mean=round(float(s['trade_pnl'].mean())),
                                 p_equity_below_deposits=round(float(((E < D) & (D > 0)).mean()), 3),
                                 p_trading=round(float((s['first'] >= 0).mean()), 3),
                                 first_trade_month_p50=(round(q(s['first'][s['first'] >= 0], .5) / 21, 1)
                                                        if (s['first'] >= 0).any() else None),
                                 contracts_p50=float(np.median(s['contracts'])), contracts_max=int(s['contracts'].max()),
                                 p_halted=round(float(s['halted'].mean()), 3),
                                 maxdd_p90=round(q(s['maxdd'][s['first'] >= 0], .9), 3) if (s['first'] >= 0).any() else None,
                                 personal_tax_mean=round(float(s['tax'].mean())),
                                 kept_after_tax_mean=round(float(kept.mean())) if k_e is not None else None,
                                 payout_tax_mean=round(float(taxes.mean())) if k_e is not None else None,
                                 out_of_pocket_p90=round(q(oop, .9)) if k_e is not None else None))
    return pd.DataFrame(ladder_rows), pd.DataFrame(rows)


def main(argv=None):
    a = argv or sys.argv[1:]
    trades = a[0] if a else 'data/mb/trades_A_noise.csv'
    cfg = load_cfg(); g = cfg['growth_model']; pers = cfg['personal_ibkr']
    OUT.mkdir(parents=True, exist_ok=True)
    D, s1, se, sr = series(trades, cfg['topstep_eval'])
    s0 = int(np.searchsorted(D, pd.Timestamp(g['history_from']).date()))
    s1h, seh, srh = [tuple(x[s0:] for x in s) for s in (s1, se, sr)]
    N = len(s1h[0])

    # 1. minimum safe capital per instrument
    qqq = float(pd.read_csv(trades)['entry'].iloc[-20:].mean())
    MC = M.min_capital_table(s1h[0], qqq)
    (OUT / 'min_capital.json').write_text(json.dumps(dict(source=M.SOURCE, qqq_price=round(qqq, 2), rows=MC), indent=1))
    mnq = next(r for r in MC if r['instrument'] == 'MNQ')
    cpc = float(pers['sizing']['capital_per_contract_usd'])
    if abs(cpc - mnq['safe']) > 0.15 * mnq['safe']:
        print(f'WARNING: personal_ibkr capital_per_contract {cpc} differs from computed safe {mnq["safe"]}', flush=True)

    L = ladder_cfg(cfg)
    pc = PersonalCfg(capital_per_contract=cpc, max_contracts=int(g.get('model_max_contracts', 10)),
                     add_after=pers['sizing']['add_contract_after_sessions_above_threshold'],
                     daily_loss_per_contract=pers['risk']['max_daily_loss_usd'],
                     reduce_dd=pers['risk']['reduce_one_contract_at_drawdown_pct'], halt_dd=pers['risk']['halt_at_drawdown_pct'],
                     tax=pers['taxes']['personal_trading_rate'], live_earliest=g['personal_live_earliest_session'],
                     start_capital=g['personal_starting_capital_usd'])
    H = g['horizon_sessions']
    outs = []
    s23 = int(np.searchsorted(D[s0:], pd.Timestamp('2023-01-01').date()))
    starts = np.arange(0, N - H, 21)
    for h in g['edge_haircuts']:
        a1, ae, ar = haircut(s1h, h), haircut(seh, h), haircut(srh, h)
        tag = 'backtest edge' if not h else f'edge cut {int(100 * h)}%'
        # a. block bootstrap 2017-2026
        idx = block_paths(g['bootstrap_paths'], H, N, g['block_sessions'], seed=23)
        outs.append(summarise(idx, a1, *run_ladders(idx, a1, ae, ar, L), g, pc, f'bootstrap 2017-2026, {tag}'))
        # b. real history: a 3-year window from every 21st session
        idx_h = starts[:, None] + np.arange(H)[None, :]
        outs.append(summarise(idx_h, a1, *run_ladders(idx_h, a1, ae, ar, L), g, pc,
                              f'history ({len(starts)} start months 2017-{str(D[s0 + starts[-1]])[:4]}), {tag}'))
        # c. recent regime only: bootstrap from 2023-2026 days
        sub = lambda s: tuple(x[s23:] for x in s)  # noqa: E731
        idx_r = block_paths(g['bootstrap_paths'], H, N - s23, g['block_sessions'], seed=29)
        outs.append(summarise(idx_r, sub(a1), *run_ladders(idx_r, sub(a1), sub(ae), sub(ar), L), g, pc,
                              f'bootstrap 2023-2026, {tag}'))
        print('done', tag, flush=True)
    LAD = pd.concat([o[0] for o in outs]); PER = pd.concat([o[1] for o in outs])
    LAD.to_csv(OUT / 'payout_stream.csv', index=False); PER.to_csv(OUT / 'reinvestment.csv', index=False)
    # baseline without Topstep: personal account funded only by starting capital (for comparison)
    print(LAD.to_string()); print(PER[(PER.payout_tax == g['payout_tax_rate'])].to_string())


if __name__ == '__main__':
    main()

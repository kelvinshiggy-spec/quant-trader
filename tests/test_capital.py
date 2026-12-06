"""Capital growth plan: ladder matches the existing lifecycle engine, cash-flow math, personal gating, live lock."""
import json
from pathlib import Path

import numpy as np

from qt.capital import gate
from qt.capital import margin as M
from qt.capital.sim import LadderCfg, PersonalCfg, ladder, personal, settle
from qt.core import propsim as ps
from qt.masterbot import rapid_eval as RE

CFG = Path('qt/capital/config')


def _series(n=900, seed=3):
    r = np.random.default_rng(seed)
    trade = r.random(n) < 0.8
    P = np.where(trade, r.normal(30, 300, n), 0.0)
    W = np.where(trade, np.minimum(P, 0) - np.abs(r.normal(0, 120, n)), 0.0)
    return P, W


def test_ladder_matches_rapid_eval_lifecycle():
    P, W = _series()
    PE, WE = P * 3, W * 3
    plan = ps.load_plan('topstep', 'combine_50k_nofee_dll')
    L = LadderCfg(start_slots=5, max_slots=5, add_slot_per_open_slot=1e12, reduce_after_losing_days=10 ** 6, cushion=2000.0)
    for s in (0, 100, 400):
        ix = np.arange(s, s + 250)
        r = RE.lifecycle(PE, WE, P, W, np.arange(len(P)), plan, s, H=250, slots=5, cushion=2000.0)
        q = ladder(P[ix], W[ix], P[ix], W[ix], P[ix], W[ix], *L.tuple())
        assert abs(q[0].sum() - r['paid']) < 1e-6
        assert abs(q[1].sum() - r['fees']) < 1e-6
        assert q[4] == r['evals']


def test_settle_taxes_and_reinvests_only_positive_net():
    pay = np.zeros((1, 63)); fee = np.zeros((1, 63))
    fee[0, 0] = 100.0; pay[0, 30] = 1000.0
    dep, kept, taxes, oop = settle(pay, fee, tax=0.35, share=0.5, delay=5)
    # period 1: -100 carried; period 2: 1000 - 100 = 900 taxed 35% -> 585 after tax, half reinvested
    assert abs(taxes[0] - 315.0) < 1e-9
    assert abs(dep.sum() - 292.5) < 1e-9 and abs(kept[0] - 292.5) < 1e-9
    assert abs(oop[0] - 100.0) < 1e-9


def test_personal_waits_for_gate_session_and_capital():
    H = 300
    P1 = np.full((2, H), 50.0); W1 = np.zeros((2, H))
    dep = np.zeros((2, H)); dep[0, 10] = 30000.0; dep[1, 10] = 10000.0
    snap = personal(P1, W1, dep, PersonalCfg(capital_per_contract=26000, live_earliest=63, tax=0.0))
    s = snap[252]
    assert s['first'][0] == 63          # funded early, but nothing trades before the forward-test window
    assert s['first'][1] == -1          # never reaches one contract's safe capital -> never trades
    assert abs(s['E'][1] - 10000.0) < 1e-9


def test_personal_daily_loss_stop_and_halt():
    H = 252
    P1 = np.full((1, H), -3000.0); W1 = np.full((1, H), -3000.0)
    dep = np.zeros((1, H)); dep[0, 0] = 26000.0
    s = personal(P1, W1, dep, PersonalCfg(capital_per_contract=26000, live_earliest=0, tax=0.0))[252]
    assert s['halted'][0]
    # $1,000/contract daily stop: 7 losing days of -1,000 reach -25% -> halted, equity stays above 19,000
    assert s['E'][0] >= 19000 - 1e-9


def test_live_disabled_by_default_and_locked_twice():
    cfg = json.loads((CFG / 'personal_ibkr.json').read_text())
    assert cfg['live_execution_enabled'] is False
    r = gate.evaluate(cfg, {})
    assert not r['allowed'] and r['max_contracts'] == 0
    full = dict(forward_trades=999, forward_sessions=999, forward_within_band=True, real_mnq_direction_agreement=1.0,
                risk_tests_passed=True, risk_drills_passed=True, account_equity_usd=10 ** 6)
    cfg2 = dict(cfg, live_execution_enabled=True,
                authorization=dict(authorized_by='test', authorized_on='2026-12-06', max_contracts_authorized=1))
    r2 = gate.evaluate(cfg2, full)
    assert not r2['allowed'] and r2['failed'] == ['adapter_allows_live_accounts']


def test_prop_profiles_disabled_and_sizing_above_margin():
    for f in ('topstep_eval.json', 'topstep_xfa.json'):
        assert json.loads((CFG / f).read_text())['enabled'] is False
    cfg = json.loads((CFG / 'personal_ibkr.json').read_text())
    assert cfg['sizing']['capital_per_contract_usd'] > 2 * M.IBKR_FUTURES['MNQ']['overnight_initial']
    assert cfg['sizing']['max_contracts'] == 1


def test_min_capital_table_orders_instruments():
    P, _ = _series(2000)
    rows = {r['instrument']: r for r in M.min_capital_table(P, 650.0)}
    assert rows['NQ']['safe'] > rows['MNQ']['safe'] > rows['MNQ']['margin_overnight_initial']
    assert not rows['MES']['eligible']

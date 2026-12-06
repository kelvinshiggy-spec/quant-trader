import datetime as dt
from pathlib import Path

import numpy as np
import pytest

from qt.masterbot import engine as E
from qt.masterbot.orchestrator import MasterBot, Signal, active_sessions
from qt.masterbot.risk_manager import Order, RiskManager, State, load
from qt.masterbot.sessions import SESSIONS

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 7, 15, 0, tzinfo=UTC)          # 10:00 ET


def st(**kw):
    s = State(equity=150000.0, last_bar_at=NOW - dt.timedelta(seconds=30))
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def order(**kw):
    d = dict(signal_id='a', strategy='noise', symbol='MNQ', side=1, entry=26000.0, stop=25900.0, usd_per_point=2.0, tick=0.25,
             requested=1)
    d.update(kw)
    return Order(**d)


def rm(**over):
    c = load('ibkr_paper'); c.update(over)
    return RiskManager(cfg=c)


def test_approves_normal_order():
    d = rm().check(order(), st(), NOW)
    assert d.approved and d.contracts == 1


@pytest.mark.parametrize('kw,state,why', [
    (dict(stop=None), {}, 'stop'),
    (dict(stop=26100.0), {}, 'stop'),
    ({}, dict(kill_switch=True), 'kill'),
    ({}, dict(connected=False), 'connection'),
    ({}, dict(day_pnl=-1000.0), 'daily'),
    ({}, dict(week_pnl=-2500.0), 'weekly'),
    ({}, dict(spread_ticks=10), 'spread'),
    ({}, dict(recent_slippage_ticks=[9, 9, 9]), 'slippage'),
    ({}, dict(positions={'MNQ': 1}), 'already open'),
    ({}, dict(positions={'MES': -1}), 'opposite'),
])
def test_rejections(kw, state, why):
    d = rm().check(order(**kw), st(**state), NOW)
    assert not d.approved and any(why in r for r in d.reasons)


def test_stale_data_and_duplicates():
    r = rm()
    d = r.check(order(), st(last_bar_at=NOW - dt.timedelta(minutes=10)), NOW)
    assert not d.approved and any('stale' in x for x in d.reasons)
    s = st(); o = order(); d = r.check(o, s, NOW); r.record(s, o, d)
    assert not r.check(o, s, NOW).approved


def test_never_enlarges_and_no_martingale():
    r = rm(max_contracts_per_trade=5, max_total_contracts=5, max_correlated_contracts=5)
    assert r.check(order(requested=3), st(), NOW).contracts == 3
    big = r.check(order(requested=3), st(consecutive_losses=4), NOW).contracts
    assert big <= 1                                   # shrinks after a loss streak, never grows
    assert r.check(order(requested=3), st(abnormal_day=True), NOW).contracts == 1


def test_loss_streak_pause():
    s = st(consecutive_losses=6, last_loss_at=NOW - dt.timedelta(minutes=5))
    assert not rm().check(order(), s, NOW).approved


def test_topstep_floor_buffer_shrinks_size():
    c = load('topstep_150k'); c.update(max_contracts_per_trade=5, max_total_contracts=5, max_correlated_contracts=5)
    r = RiskManager(cfg=c)
    s = st(equity=150000.0, prop_floor=149500.0, prop_max_micros=150)     # $500 left
    d = r.check(order(requested=5, stop=25950.0), s, NOW)                  # $100 + cost per contract
    assert d.contracts <= 2


def test_event_cap_and_flat_time():
    c = load('topstep_50k'); c.update(max_contracts_per_trade=50, max_total_contracts=50, max_correlated_contracts=50,
                                        max_risk_per_trade_usd=1e9, max_risk_per_trade_pct=1, prop_risk_frac_of_allowance=None)
    r = RiskManager(cfg=c)
    d = r.check(order(requested=50, stop=25999.0), st(minutes_to_event=1, prop_max_micros=50), NOW)
    assert d.contracts <= 25
    late = dt.datetime(2026, 12, 7, 21, 0, tzinfo=UTC)                     # 16:00 ET, Topstep flat 16:10
    assert not r.check(order(), st(last_bar_at=late), late).approved


def test_sessions_dst():
    winter = dt.datetime(2026, 12, 7, 14, 45, tzinfo=UTC)                 # 09:45 ET
    summer = dt.datetime(2026, 7, 7, 13, 45, tzinfo=UTC)                  # 09:45 EDT
    for t in (winter, summer):
        a = active_sessions(t, SESSIONS)
        assert 'ny_open_hour' in a and 'ny_rth_full' in a and 'london' in a
    assert 'tokyo' in active_sessions(dt.datetime(2026, 12, 7, 1, 0, tzinfo=UTC), SESSIONS)


def test_orchestrator_priority_and_shadow():
    bot = MasterBot(rm())
    n = Signal('noise', 'MNQ', 1, 26000.0, 25900.0, None, 2.0, 0.25, 1, 'n1')
    o = Signal('orb', 'MES', 1, 6800.0, 6790.0, None, 5.0, 0.25, 1, 'o1')
    s = bot.step(NOW, st(), [n, o], {'trend': 'bull'})
    d = {x['strategy']: x for x in s.decisions}
    assert d['noise']['approved'] and d['noise']['contracts'] == 1
    assert not d['orb']['approved'] and s.confluence                      # research mode + confluence logged
    s2 = bot.step(NOW, st(), [n], {}, data_issues=['gap in bars'])
    assert s2.action.startswith('stand aside') and not s2.decisions[0]['approved']
    assert bot.step(NOW, st(), [], {}).action == 'stand aside'
    off = dt.datetime(2026, 12, 7, 3, 0, tzinfo=UTC)                       # Tokyo time: noise not validated there
    s3 = bot.step(off, st(last_bar_at=off), [n], {})
    assert not s3.decisions[0]['approved']


def test_engine_noise_basic_no_lookahead():
    rng = np.random.default_rng(0)
    n, L = 40, 390
    c = 100 * np.exp(np.cumsum(rng.normal(0, 5e-4, (n, L)), 1))
    o = np.c_[c[:, :1], c[:, :-1]]; h = np.maximum(o, c) * 1.0002; l = np.minimum(o, c) * 0.9998
    v = np.ones((n, L)); tp = (h + l + c) / 3
    sig = np.full((n, L), 0.002); pc = c[:, 0] * 0.999
    ok = np.ones(n, np.bool_); allow = np.full(n, 2, np.int64)
    T = E.noise_kernel(o, h, l, c, v, tp, sig, pc, ok, allow, np.ones(n), np.zeros((1, 1), np.bool_), E.noise_params(), 0.0, 0.0, 0)
    assert len(T) > 0
    # entries happen only on check bars (every 30 bars) at the bar's open
    assert set((T[:, E.F_EB] % 30).astype(int)) <= {0}
    c2 = c.copy(); c2[:, 200:] *= 1.05                                    # change the future after bar 200
    o2 = np.c_[c2[:, :1], c2[:, :-1]]; h2 = np.maximum(o2, c2) * 1.0002; l2 = np.minimum(o2, c2) * 0.9998
    T2 = E.noise_kernel(o2, h2, l2, c2, v, (h2 + l2 + c2) / 3, sig, pc, ok, allow, np.ones(n), np.zeros((1, 1), np.bool_), E.noise_params(), 0.0, 0.0, 0)
    a = T[T[:, E.F_EB] < 180][:, [E.F_SESS, E.F_EB, E.F_SIDE]]
    b = T2[T2[:, E.F_EB] < 180][:, [E.F_SESS, E.F_EB, E.F_SIDE]]
    assert np.array_equal(a, b)                                           # decisions before bar 180 unchanged


@pytest.mark.skipif(not Path('data/ict/min1/QQQ.parquet').exists(), reason='needs QQQ minute data')
def test_engine_reproduces_frozen_champion():
    import pandas as pd
    from qt.masterbot import data as MD
    from qt.master.champion import trade_log
    from qt.propsys.sim import HS, TICK, load as pload
    D = MD.rth('QQQ')
    T = E.noise_kernel(D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['sig'], D['prev_ref'], D['ok'],
                       np.full(len(D['days']), 2, np.int64), np.nan_to_num(D['atr']), np.zeros((1, 1), np.bool_),
                       E.noise_params(), HS, TICK, 0)
    C = trade_log(pload('QQQ'))
    a = pd.Series(T[:, E.F_PNL]).groupby(pd.Series(D['days'][T[:, E.F_SESS].astype(int)])).sum()
    b = C.groupby('date')['pnl'].sum()
    assert len(T) == len(C) and float((a - b.reindex(a.index)).abs().max()) < 1e-9


def test_forward_topstep_virtual_pass_and_breach():
    import pandas as pd
    from qt.masterbot import forward as F
    days = [pd.Timestamp('2026-12-07') + pd.Timedelta(days=i) for i in range(6)]
    # 50K: target 3000, MLL 2000, consistency 55%: four +900 days pass on day 4 (best day 900 <= 55% of 3600)
    X = pd.DataFrame(dict(date=days[:4], usd=[900.0] * 4, mae_usd=[-50.0] * 4))
    r = F.topstep_virtual(X, days, '50K')
    assert r['passes'] == 1 and r['attempts'][0]['status'] == 'passed'
    # an intraday adverse excursion through the floor breaches even if the day closes green
    Y = pd.DataFrame(dict(date=days[:1], usd=[100.0], mae_usd=[-2100.0]))
    r = F.topstep_virtual(Y, days, '50K')
    assert r['breaches'] == 1


def test_masterbot_schedule_never_enables_live_or_unvalidated():
    import json
    from pathlib import Path
    s = json.loads((Path('qt/masterbot/config/schedule.json')).read_text())
    assert s['live_trading'] is False
    assert s['strategies']['orb']['mode'] != 'active'


def test_topstep_sim_pass_breach_and_fees():
    import pandas as pd
    from qt.masterbot import topstep_sim as TS
    days = pd.bdate_range('2017-01-02', periods=300)
    up = pd.DataFrame(dict(date=days, eb=0, usd_now=400.0, risk_usd_now=200.0, mae_usd_now=-50.0))
    r = TS.simulate(TS.prepare(up, days.values), '50K', ('fixed', 1), start_from='2017-01-02')
    assert r['pass_rate'] == 1.0 and r['median_days_to_pass'] == 8      # $3,000 target at $400/day
    assert r['fees_per_attempt'] >= 49 + 149                            # monthly fee + activation
    down = up.assign(usd_now=-400.0, mae_usd_now=-450.0)
    r = TS.simulate(TS.prepare(down, days.values), '50K', ('fixed', 1), start_from='2017-01-02')
    assert r['pass_rate'] == 0.0 and r['fail_rate'] == 1.0

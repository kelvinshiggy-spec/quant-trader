import copy
import datetime as dt

from qt.masterbot import accounts as AC


def mgr(**kw):
    cfg = copy.deepcopy(AC.load())
    for a in cfg['accounts']:
        a['enabled'] = True
    cfg.update(kw)
    sent = []
    return AC.Manager(cfg, submit=sent.append), sent


SIG = dict(id='s1', symbol='MNQ', side=1, stop_dist_usd_per_contract=450.0, stop_px=1.0, target_px=2.0)


def test_defaults_are_safe():
    cfg = AC.load()
    assert cfg['live_trading'] is False
    assert all(not a['enabled'] for a in cfg['accounts'])
    assert cfg['firms']['topstep']['automation']['live_funded'] is False
    m = AC.Manager(cfg)
    assert m.on_signal(SIG) == []


def test_replicates_once_per_account_no_duplicates():
    m, sent = mgr()
    assert len(m.on_signal(SIG)) == 5
    assert m.on_signal(SIG) == []
    assert len({i['order_ref'] for i in sent}) == 5


def test_no_hedge_across_accounts():
    m, sent = mgr()
    m.on_signal(SIG)
    assert m.on_signal(dict(SIG, id='s2', side=-1)) == []


def test_live_trading_and_kill_switch_block():
    m, _ = mgr(live_trading=True)
    assert m.on_signal(SIG) == []
    m, _ = mgr(kill_switch=True)
    assert m.on_signal(SIG) == []


def test_flat_time_and_stale_data():
    m, _ = mgr()
    assert m.on_signal(SIG, now_et=dt.time(15, 58)) == []
    m, _ = mgr()
    assert m.on_signal(SIG, data_age_s=600) == []


def test_suspends_near_loss_limit():
    m, _ = mgr()
    a = m.get('TS-1'); a.balance = -1600.0          # 50K MLL $2,000 -> $400 left < 1.25 x $450
    out = m.on_signal(SIG)
    assert all(i['account'] != 'TS-1' for i in out) and a.status == 'suspended'


def test_real_time_breach_and_pass_with_consistency():
    m, _ = mgr()
    m.on_fill_pnl('TS-1', -100, worst_open=-2100)
    assert m.get('TS-1').status == 'failed'
    a = m.get('TS-2')
    m.on_fill_pnl('TS-2', 2000); m.end_of_day()        # best day 2000 -> target 2000/0.55 = 3636
    m.on_fill_pnl('TS-2', 1200); m.end_of_day()
    assert a.status == 'active'
    m.on_fill_pnl('TS-2', 500); m.end_of_day()
    assert a.status == 'passed'


def test_live_funded_stops_bot_on_topstep():
    m, _ = mgr()
    m.promote('TS-3', 'funded')
    assert m.get('TS-3').status == 'active'
    m.promote('TS-3', 'live_funded')
    assert m.get('TS-3').status == 'stopped'
    assert all(i['account'] != 'TS-3' for i in m.on_signal(SIG))


def test_payout_flow_keeps_cushion():
    m, _ = mgr()
    m.promote('TS-4', 'funded')
    a = m.get('TS-4')
    for _ in range(5):
        m.on_fill_pnl('TS-4', 900); m.end_of_day()
    assert a.status == 'payout_ready'
    amt = m.record_payout('TS-4')
    assert 0 < amt <= 2000 and a.balance >= 2000 and a.floor() == 0.0


def test_replace_decision():
    assert AC.replace_decision(500, 200, 1000, True)['replace']
    assert not AC.replace_decision(-1, 200, 1000, True)['replace']
    assert not AC.replace_decision(500, 200, 100, True)['replace']

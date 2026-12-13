"""qt/dual: dual-strategy Topstep simulator, combination rules and the ORB shadow ledger (synthetic data only)."""
import numpy as np
import pandas as pd

from qt.dual import combine as C
from qt.dual import shadow as SH
from qt.dual import sim as DS
from qt.topstep import sim as TS


def _stream(seed=1, n_days=400):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range('2020-01-01', periods=n_days)
    rows = []
    for d in days:
        for k in range(rng.integers(0, 3)):
            pnl = rng.normal(40, 350)
            rows.append(dict(date=d, pnl=pnl, mae=min(0.0, pnl) - abs(rng.normal(0, 150)), risk=450.0,
                             entry_min=30 + 60 * k, strategy='noise'))
    return pd.DataFrame(rows), [d.date() for d in days]


def test_dual_sim_reproduces_topstep_sim_for_noise_only():
    T, sess = _stream()
    H1 = TS.prepare(T, sess); H2 = DS.prepare(T, sess)
    p1 = TS.policy(n=3, dps=1350, firm_dll=1000, consec_L=2, consec_mult=0.5, near_x=1000, near_n=1)
    p2 = DS.pol(3, 0, floor_buf=0.0)
    for s in range(0, 300, 7):
        a = TS.eval_run(p1, s, 100, H1['ptr'], H1['pnl'], H1['mae'], H1['risk'], 3000., 2000., .55, 2, H1['ncap'])
        b = DS.eval_run(p2, s, 100, H2['ptr'], H2['pnl'], H2['mae'], H2['eng'], H2['risk'])
        assert (a[0], a[1]) == (b[0], b[1])


def test_orb_contracts_only_apply_to_orb_trades():
    T, sess = _stream()
    T.loc[T.index % 2 == 0, 'strategy'] = 'orb'
    H = DS.prepare(T, sess)
    only_noise = DS.prepare(T[T['strategy'] == 'noise'], sess)
    for s in range(0, 200, 11):
        assert DS.eval_run(DS.pol(2, 0), s, 60, H['ptr'], H['pnl'], H['mae'], H['eng'], H['risk']) == \
            DS.eval_run(DS.pol(2, 0), s, 60, only_noise['ptr'], only_noise['pnl'], only_noise['mae'], only_noise['eng'], only_noise['risk'])


def test_dynamic_sizing_stays_between_1_and_3():
    from qt.dual.sim import _n
    for mode, f, R in (('room', 0.5, 0), ('risk', 0, 900), ('room_risk', 0.5, 900)):
        p = DS.pol(3, 0, size=mode, f=f, R=R, nmax=3, consec_L=0, near_x=0)
        for room in (10.0, 500.0, 2000.0, 9000.0):
            for risk in (100.0, 450.0, 2000.0):
                assert 1 <= _n(p, 0, 3000.0, 0, room, risk) <= 3
    p = DS.pol(3, 0, size='risk', R=900, near_x=1000, near_n=1)
    assert _n(p, 0, 500.0, 0, 2000.0, 300.0) == 1             # taper still applies near the target


def _D(n=3, L=390, seed=0):
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 0.05, (n, L)), 1)
    o = np.c_[c[:, :1], c[:, :-1]]
    h = np.maximum(o, c) + 0.02; l = np.minimum(o, c) - 0.02
    return dict(o=o, h=h, l=l, c=c, v=np.ones((n, L)), tp=(h + l + c) / 3, days=np.array(pd.bdate_range('2024-01-02', periods=n).date),
                ok=np.ones(n, bool), prev_ref=o[:, 0] - 0.5)


def _tr(sess, D, side, eb, xb, strategy):
    e = float(D['o'][sess, eb])
    return dict(sess=sess, date=np.datetime64(pd.Timestamp(D['days'][sess])), side=side, eb=eb, xb=xb, entry=e,
                exit=float(D['o'][sess, xb]), risk=0.5, pnl=side * (float(D['o'][sess, xb]) - e), mae=-0.1, mfe=0.1,
                why=0, strategy=strategy)


def test_merge_never_holds_two_positions_and_respects_priority():
    D = _D()
    N = pd.DataFrame([_tr(0, D, 1, 90, 200, 'noise'), _tr(1, D, 1, 30, 120, 'noise'), _tr(2, D, -1, 120, 300, 'noise')])
    O = pd.DataFrame([_tr(0, D, 1, 60, 389, 'orb'), _tr(1, D, -1, 60, 200, 'orb'), _tr(2, D, 1, 60, 389, 'orb')])
    for mode in ('noise_pri', 'first', 'orb_pri'):
        X = C.merge(N, O, D, mode)
        for _, g in X.groupby('sess'):
            g = g.sort_values('eb')
            assert (g['eb'].to_numpy()[1:] >= g['xb'].to_numpy()[:-1]).all(), mode
    X = C.merge(N, O, D, 'noise_pri')
    s0 = X[X['sess'] == 0].sort_values('eb')
    assert list(s0['strategy']) == ['orb', 'noise'] and int(s0.iloc[0]['why']) == 7 and s0.iloc[0]['xb'] == 90   # hand-over
    s2 = X[X['sess'] == 2].sort_values('eb')
    assert int(s2.iloc[0]['why']) == 6 and s2.iloc[0]['xb'] == 120                                            # opposite: closed
    assert list(X[X['sess'] == 1]['strategy']) == ['noise']                                                  # Noise first: ORB skipped
    F = C.merge(N, O, D, 'first')
    assert list(F[F['sess'] == 0]['strategy']) == ['orb'] and list(F[F['sess'] == 2]['strategy']) == ['orb']


def test_shadow_status_covers_every_session():
    D = _D(n=4)
    D['atr'] = np.ones(4); D['sma20'] = np.full(4, 100.0)
    D['prev_ref'] = D['o'][:, 0]                    # no gap on any day
    rows = SH.status_rows(D, dict(m=60, last_entry=150))
    assert len(rows) == 4 and {r['status'] for r in rows} == {'NO_GAP'}

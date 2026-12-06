import datetime as dt

import numpy as np
import pandas as pd

from qt.core import propsim as ps
from qt.propcmp.engine import challenge, funded


def _cal(n):
    return list(pd.bdate_range("2024-01-02", periods=n).date)


def _trades(day_pnls, mae=None):
    cal = _cal(len(day_pnls))
    rows = []
    for i, (d, p) in enumerate(zip(cal, day_pnls)):
        if p is None:
            continue
        rows.append(dict(date=d, pnl=float(p), mae=float(mae[i]) if mae is not None else min(0.0, p), mfe=max(0.0, p),
                         cost=1.0, contracts=1, entry=dt.time(10), exit=dt.time(11), entry_s=36000.0, exit_s=39600.0))
    return pd.DataFrame(rows), cal


def _first(T, cal, plan="flex_150k"):
    S = ps.daily(T, cal)
    ce, _ = ps._args(ps.load_plan("lucid", plan), 4500)
    return challenge(S["P"].to_numpy(), S["W"].to_numpy(), 0, len(S), 250, *ce, True)


def test_profile_matches_official_flex_150k():
    p = ps.load_plan("lucid", "flex_150k")
    assert (p["eval"]["target"], p["eval"]["mdd"], p["eval"]["lock"], p["eval"]["consistency"]) == (9000, 4500, 100, 0.40)
    f = p["funded"]
    assert (f["win_days"], f["win_usd"], f["caps"], f["min_payout"], f["split"], f["max_payouts"]) == (5, 250, [3000], 500, 0.9, 5)
    assert f["scaling"][0] == [0, 40] and p["common"]["flat_by_et"] == "16:45"


def test_steady_days_pass_when_target_reached():
    T, cal = _trades([1000.0] * 12)
    st, days = _first(T, cal)
    assert (st, days) == (1, 9)


def test_consistency_40pct_raises_the_target():
    T, cal = _trades([8000.0] + [500.0] * 40)          # best day 8000 -> need 20000 total
    st, days = _first(T, cal)
    assert st == 1 and days == 1 + 24


def test_intraday_mae_breach_fails():
    T, cal = _trades([-100.0, 500.0], mae=[-4600.0, 0.0])
    st, days = _first(T, cal)
    assert (st, days) == (0, 1)


def test_drawdown_locks_at_start_plus_100():
    # +4700 EOD -> MLL locked at +100; dropping to +150 survives, then to +50 fails
    T, cal = _trades([2350.0, 2350.0, -4550.0, -100.0])
    st, days = _first(T, cal)
    assert (st, days) == (0, 4)


def test_funded_payout_flex_150k():
    P = np.array([1000.0] * 20); W = np.zeros(20)
    _, cf = ps._args(ps.load_plan("lucid", "flex_150k"), 4500)
    fs, paid, npay, first, fail, famt = funded(P, W, 0, 20, *cf)
    # first eligible after 5 x $250 days, but balance must leave $4,500 cushion above +100 -> day 6 (bal 6000 -> 1400)
    assert first == 6 and abs(famt - 0.9 * 1400) < 1e-6 and fail == -1


def test_generic_loader_reads_ibkr_runner_trades(tmp_path):
    f = tmp_path / "trades.csv"
    pd.DataFrame([{"day": "2026-12-01", "qty": 1, "pnl_usd": 120.5, "fees": 1.24,
                   "entry_time": "2026-12-01T10:01:00-05:00", "exit_time": "2026-12-01T15:59:00-05:00"},
                  {"day": "2026-12-02", "qty": 1, "pnl_usd": -80.0, "fees": 1.24,
                   "entry_time": "2026-12-02T10:31:00-05:00", "exit_time": "2026-12-02T16:50:00-05:00"}]).to_csv(f, index=False)
    T = ps.load_trades(f)
    assert list(T["contracts"]) == [1, 1] and T["exit"][0] == dt.time(15, 59)
    c = ps.compliance(T, ps.load_plan())
    assert c["exits_after_flat_cutoff"] == 1 and not c["mae_known"] and c["contracts_ok"]


def test_evaluate_runs_end_to_end_and_gate_is_strict():
    rng = np.random.default_rng(1)
    pn = list(rng.normal(150, 600, 400))
    T, cal = _trades(pn, mae=[min(0, x) - 200 for x in pn])
    o = ps.evaluate(T, ps.load_plan(), calendar=cal, n_random=5, n_boot=5)
    assert o["gate"]["verdict"] in ("GO (paper only)", "NO-GO")
    assert set(o["gate"]["checks"]) >= {"pass_rate_gt_50pct", "beats_random_p_lt_0_05", "funded_survival_120d_gt_60pct",
                                        "payout_ev_positive"}


def test_two_round_challenge_and_frozen_sizing():
    import datetime as dt
    import pandas as pd
    from qt.core.propsim import contracts_for, load_plan, replay
    plan = load_plan("topstep", "challenge_3k")
    days = pd.bdate_range("2024-01-01", periods=40).date
    S = pd.DataFrame(dict(date=days, P=[400.0] * 40, W=[0.0] * 40, n=[1] * 40))
    r = replay(S, plan, starts_from=dt.date(2024, 1, 1))
    first = r["pass_rate_by_start_year"][2024]
    assert first > 0 and r["round1_pass_rate"] >= r["pass_rate"]
    assert r["expected_payout_per_funded_usd"] == 3000.0          # fixed payout, keep 100%
    assert contracts_for(load_plan("topstep", "limited_500k"), 646) == 5
    assert contracts_for(load_plan("topstep", "combine_150k"), 646) == 1


# ----------------------------------------------------------------------------------------------- Tradeify
def test_tradeify_profiles_match_official_150k():
    g = ps.load_plan("tradeify", "growth_150k")
    assert (g["eval"]["target"], g["eval"]["mdd"], g["eval"]["lock"], g["eval"]["dll"], g["eval"]["consistency"]) == (9000, 5000, None, 3750, None)
    assert (g["funded"]["consistency"], g["funded"]["buffer"], g["funded"]["caps"], g["funded"]["min_payout"]) == (0.35, 6500, [2500, 3000, 4000, 5000], 1500)
    s = ps.load_plan("tradeify", "select_flex_150k")
    assert (s["eval"]["mdd"], s["eval"]["consistency"], s["eval"]["min_days"], s["funded"]["caps"], s["funded"]["win_usd"]) == (4500, 0.4, 3, [4500], 250)
    l = ps.load_plan("tradeify", "lightning_150k")
    assert l["type"] == "instant" and l["funded"]["consistency_by_payout"] == [0.2, 0.25, 0.3] and l["funded"]["profit_goal_by_payout"] == [9000, 4500]
    assert ps.load_plan("tradeify", "select_daily_150k")["funded"]["buffer"] == 3600
    assert ps.contracts_for(l, 646) == 1 and ps.contracts_for(g, 646) == 1


def test_tradeify_eval_drawdown_never_locks():
    # Select 150K eval: +4700 then -4600 -> floor trails to +200 (no lock at +100 like Lucid), so -4600 fails
    T, cal = _trades([2350.0, 2350.0, -4600.0, 100.0])
    S = ps.daily(T, cal)
    ce, _ = ps._args(ps.load_plan("tradeify", "select_flex_150k"), 4500)
    st, days = challenge(S["P"].to_numpy(), S["W"].to_numpy(), 0, len(S), 250, *ce, True)
    assert (st, days) == (0, 3)


def test_lightning_first_payout_needs_goal_and_20pct_consistency():
    # 150K Lightning: goal 9000 and best day <= 20% of cycle profit -> 10 days of +1000 = 10000, best 10% -> payout day 9
    P = np.array([1000.0] * 12); W = np.zeros(12)
    f = ps.load_plan("tradeify", "lightning_150k")["funded"]
    st, paid, npay, first, fail = ps.funded_sched(P, W, 0, 12, 12, 5250.0, 100.0, 3000.0, 1.0, 1000.0, 0.9, 100.0, 5250.0, 0, 0.0,
                                                  np.array(f["caps"], float), np.array(f["consistency_by_payout"]), np.array(f["profit_goal_by_payout"], float))
    assert (first, npay) == (9, 1) and paid == 0.9 * 3000
    # one +4000 day breaks the 20% rule until total profit reaches 20000
    P2 = np.array([4000.0] + [1000.0] * 20)
    _, _, _, first2, _ = ps.funded_sched(P2, np.zeros(21), 0, 21, 21, 5250.0, 100.0, 3000.0, 1.0, 1000.0, 0.9, 100.0, 5250.0, 0, 0.0,
                                         np.array(f["caps"], float), np.array(f["consistency_by_payout"]), np.array(f["profit_goal_by_payout"], float))
    assert first2 == 17

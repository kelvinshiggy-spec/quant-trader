"""2026-12-02 prop comparison: firm execution policy (fail closed), new account profiles, and the replay engine."""
import numpy as np
import pytest

from qt.core.execution import LocalOnlyError, adapter_for, cloud_allowed
from qt.core.risk import Guard, load_accounts

CLOUD = {"QT_DEPLOYMENT": "cloud"}


def test_firm_execution_policy():
    assert not cloud_allowed("projectx", "Topstep")
    assert not cloud_allowed("ninjatrader", "Lucid")            # VPS policy not stated -> local only
    assert cloud_allowed("ninjatrader", "FundedNext")           # official: VPS allowed
    assert cloud_allowed("ibkr", None) and cloud_allowed("alpaca", None)
    assert not cloud_allowed("ninjatrader", "SomeUnknownFirm")
    with pytest.raises(LocalOnlyError):
        adapter_for("ninjatrader", env=CLOUD, firm="Lucid")
    with pytest.raises(LocalOnlyError):
        adapter_for("projectx", env=CLOUD, firm="Topstep")
    adapter_for("ninjatrader", env={"QT_DEPLOYMENT": "local"}, firm="Lucid")
    adapter_for("ninjatrader", env=CLOUD, firm="FundedNext")
    adapter_for("ibkr", env=CLOUD)


def test_new_profiles_and_lock():
    A = load_accounts()
    for k in ("lucid_150k_flex_challenge", "fundednext_150k_flex_challenge", "personal_ibkr_mnq", "topstep_100k_challenge"):
        assert k in A
    lu = A["lucid_150k_flex_challenge"]
    assert lu.profit_target == 9000 and lu.max_drawdown == 4500 and lu.drawdown_lock == 100.0 and not lu.verified
    g = Guard(lu); g.end_day(4700)
    assert g.floor == 100.0                                      # trails to start + $100, then stops
    assert Guard(A["topstep_150k_challenge"]).floor == -4500


def test_replay_engine_basics():
    from qt.propcmp.engine import challenge, funded
    P = np.full(300, 500.0); W = np.zeros(300)
    st, nd = challenge(P, W, 0, 300, 250, 3000.0, 2000.0, 0.0, 0.0, False, 0.4, 1, True)
    assert st == 1 and nd == 6                                   # 6 x 500 = 3,000 = max(3,000, 500 / 0.4)
    big = np.r_[[2000.0], P]; st3, nd3 = challenge(big, np.zeros(301), 0, 301, 250, 3000.0, 2000.0, 0.0, 0.0, False, 0.4, 1, True)
    assert st3 == 1 and nd3 == 7                                 # best day 2,000 -> need 5,000 = 2,000 + 6 x 500 (7 days)
    P2 = np.r_[[-2100.0], P]; st2, _ = challenge(P2, np.minimum(P2, 0), 0, 301, 250, 3000.0, 2000.0, 0.0, 0.0, False, 0.0, 1, True)
    assert st2 == 0
    fs, paid, npay, first, fday, famt = funded(P, W, 0, 300, 2000.0, 0.0, 0.0, False, 5, 150.0, 0, 0.5, 0.0, 125.0,
                                               0.9, 0.0, 0.0, 0, 2000.0, 0, 0.0, 0.0, np.array([5000.0]))
    assert fs == 1 and first == 5 and famt == pytest.approx(0.9 * 500)   # bal 2,500 - cushion 2,000 = 500

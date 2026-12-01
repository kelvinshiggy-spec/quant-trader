"""Owner-approved budget increase ($100 -> $1000, 2026-11-28): deposits are capital, never profit (synthetic)."""
import datetime as dt
import json

from deploy.make_env import _ceiling
from qt.books import Books
from qt.config import RiskLimits
from qt.db import DB
from qt.ledger import Ledger
from qt.options_book import OptionsBook
from tests.test_experimental import make


def test_ceiling_scales_dollar_thresholds():
    lim = json.loads(_ceiling({"STARTING_CAPITAL": "1000", "RISK_PER_TRADE_PCT": "0.25", "MAX_POSITIONS": "8"}))
    assert lim["starting_capital"] == 1000 and lim["risk_per_trade_pct"] == 0.25 and lim["max_positions"] == 8
    assert lim["profit_giveback_min_peak"] == 10.0 and lim["principal_floor"] == 950.0
    assert lim["max_daily_loss_pct"] == 2.0  # percentages unchanged
    try:
        _ceiling({"STARTING_CAPITAL": "50001"})  # owner-approved budget is $50k (2026-12-01)
        raise AssertionError("above the approved budget must be refused")
    except SystemExit:
        pass


def test_engine_tops_up_existing_ledger_and_marks(tmp_path, monkeypatch):
    e, db = make(tmp_path, monkeypatch)
    led = Ledger(100.0, "cash")
    led.settled_cash = 97.0
    led.realized_pnl = -3.0
    db.kv_set("ledger", led.to_dict())
    db.kv_set("marks", {"day": "2026-11-24", "day_start": 98.0, "week_start": 99.0, "peak": 101.0, "session_peak": 98.5})
    db.execute("INSERT INTO equity (ts, equity, cash, settled, unsettled) VALUES ('2026-11-23T20:00:00', 99, 99, 99, 0)")
    cj = _ceiling({"STARTING_CAPITAL": "1000"})
    e2, _ = make(tmp_path, monkeypatch, QT_RISK_CEILING_JSON=cj)
    L = e2.tm.ledger
    assert L.starting_cash == 1000.0 and abs(L.settled_cash - 997.0) < 1e-9 and L.realized_pnl == -3.0
    assert e2.marks["day_start"] == 998.0 and e2.marks["peak"] == 1001.0 and e2.marks["week_start"] == 999.0
    assert db.one("SELECT equity FROM equity")["equity"] == 999.0
    # idempotent: a restart does not deposit again
    e3, _ = make(tmp_path, monkeypatch, QT_RISK_CEILING_JSON=cj)
    assert e3.tm.ledger.starting_cash == 1000.0 and e3.marks["peak"] == 1001.0


def test_books_and_options_top_up(tmp_path):
    db = DB(tmp_path / "b.db")
    b = Books(db, RiskLimits())
    st = b.state("X")
    b._save("X", {**st, "marks": {"peak": 102.0, "day_start": 100.0}})
    ob = OptionsBook(db)
    ob._save(ob.state())
    big = RiskLimits(starting_capital=1000.0)
    b2 = Books(db, big)
    st = b2.state("X")
    assert st["ledger"]["starting_cash"] == 1000.0 and st["ledger"]["settled_cash"] == 1000.0
    assert st["marks"]["peak"] == 1002.0
    assert b2.stats()[0]["return_pct"] == 0.0
    ob2 = OptionsBook(db, capital=1000.0)
    assert ob2.state()["ledger"]["starting_cash"] == 1000.0 and ob2.stats()["return_pct"] == 0.0


def test_wide_quote_is_not_used_as_price(tmp_path, monkeypatch):
    """2026-11-30: a one-sided IEX quote (mid 1.4% under the market) fired PANW's software stop."""
    e, _ = make(tmp_path, monkeypatch)
    e.prices["PANW"] = 409.0
    monkeypatch.setattr(e.broker, "latest_quotes", lambda syms: {"PANW": {"bid": 397.5, "ask": 409.2}})
    e.refresh_quotes(["PANW"])
    assert e.prices["PANW"] == 409.0 and e.spreads["PANW"] > 100
    monkeypatch.setattr(e.broker, "latest_quotes", lambda syms: {"PANW": {"bid": 408.9, "ask": 409.1}})
    e.refresh_quotes(["PANW"])
    assert e.prices["PANW"] == 409.0 and e.spreads["PANW"] < 10


def test_owner_approved_risk_maxima():
    lim = json.loads(_ceiling({"STARTING_CAPITAL": "1000", "RISK_PER_TRADE_PCT": "2", "MAX_POSITION_ALLOC_PCT": "100",
                               "MAX_TOTAL_ALLOC_PCT": "100"}))
    assert lim["risk_per_trade_pct"] == 2.0 and lim["max_position_alloc_pct"] == 100.0
    assert lim["max_total_alloc_pct"] == 100.0 and lim["max_daily_loss_pct"] == 2.0  # loss limits untouched
    for bad in ({"RISK_PER_TRADE_PCT": "2.5"}, {"MAX_TOTAL_ALLOC_PCT": "150"}, {"MAX_DAILY_LOSS_PCT": "17"}, {"MAX_POSITIONS": "13"}):
        try:
            _ceiling(bad)
            raise AssertionError(f"{bad} must be refused")
        except SystemExit:
            pass

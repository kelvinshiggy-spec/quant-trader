"""TEST sleeve (qt/daytrade/test_orb.py): ORB rules, labelled orders, kept out of the NOISE records."""
import datetime as dt

import pandas as pd

from qt.daytrade.live import Cfg, DayTrader, ET
from qt.daytrade.test_orb import CONFIGS, scan
from qt.db import DB
from tests.test_daytrade_live import FakeBroker, at, DAY

OPEN = at(9, 30)


def minute_bars(sym, path, start=OPEN):
    """path: list of (o, h, l, c) per minute from the open."""
    return pd.DataFrame([{"symbol": sym, "t": pd.Timestamp(start) + pd.Timedelta(minutes=k), "o": o, "h": h, "l": l,
                          "c": c, "v": 1000.0} for k, (o, h, l, c) in enumerate(path)])


def flat_range(n, mid=100.0, w=0.5):
    return [(mid, mid + w, mid - w, mid)] * n


def test_spy_long_break_after_gap_up():
    c = CONFIGS["test_orb_spy"]
    path = flat_range(30) + [(100.0, 100.2, 99.9, 100.1)] * 5 + [(100.1, 100.8, 100.0, 100.7)]
    B = minute_bars("SPY", path)
    r = scan(c, B, OPEN, prev_close=99.0, now=at(10, 6, 10))
    assert r["state"] == "signal" and r["side"] == 1 and r["orh"] == 100.5


def test_spy_first_break_against_gap_means_no_trade():
    c = CONFIGS["test_orb_spy"]
    path = flat_range(30) + [(100.0, 100.1, 99.2, 99.3)] + [(99.3, 101.0, 99.3, 100.9)]
    r = scan(c, minute_bars("SPY", path), OPEN, prev_close=99.0, now=at(10, 2, 10))
    assert r["state"] == "none" and "against the gap" in r["why"]


def test_qqq_waits_for_range_and_respects_gap_direction():
    c = CONFIGS["test_orb_qqq"]
    assert scan(c, minute_bars("QQQ", flat_range(40)), OPEN, 99.0, at(10, 10))["state"] == "wait"
    path = flat_range(60) + [(100.0, 100.2, 99.0, 99.1)]       # downside break but the gap is up: no short
    assert scan(c, minute_bars("QQQ", path), OPEN, 99.0, at(10, 31, 10))["state"] == "wait"


def make(tmp_path, sig_path, sig="SPY", prev=99.0):
    def bars(symbols, tf, start, end, feed="sip", adjustment="split"):
        if tf == "1Day":
            days = pd.bdate_range(end=DAY - dt.timedelta(days=1), periods=20)
            return pd.concat([pd.DataFrame({"symbol": s, "t": [pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=5) for d in days],
                                            "o": prev, "h": prev + 1, "l": prev - 1, "c": prev, "v": 1e7}) for s in symbols])
        B = minute_bars(sig, sig_path)
        return B[(B["symbol"].isin(symbols)) & (B["t"] <= pd.Timestamp(end))]
    clock = {"now": at(9, 0)}
    b = FakeBroker()
    b.latest_quotes = lambda syms: {s: ({"bid": 100.79, "ask": 100.81} if s == sig else {"bid": 92.0, "ask": 92.02}) for s in syms}
    cfg = Cfg(orders=True, mnq_collect=False, noise=False, bg5=False, ibs=False, test=True)
    t = DayTrader(cfg, b, DB(tmp_path / "t.db"), bars=bars, assets=lambda: [], clock=lambda: clock["now"])
    return t, b, clock


def test_full_day_labelled_and_separate(tmp_path):
    path = flat_range(30) + [(100.0, 100.2, 99.9, 100.1)] * 5 + [(100.1, 100.8, 100.0, 100.7)] * 300
    t, b, clock = make(tmp_path, path)
    t.step()                                   # 09:00 prep
    assert t.load()["test"]["books"]["test_orb_spy"]["status"] == "watching"
    clock["now"] = at(10, 6, 10); t.step()     # break at 10:05 -> entry in VOO
    cid = f"test_orb_spy-{DAY}"
    o = b.orders[cid]
    assert o["symbol"] == "VOO" and o["side"] == "buy" and o["type"] == "market"
    # stop = range mid 100.0, ref 100.8 -> 0.8 SPY = 0.8 x 92.01/100.8 VOO; $100 risk -> 136 shares
    assert o["qty"] == 136
    b.fill(cid, 92.01)
    clock["now"] = at(10, 7); t.step()
    st = t.load()
    p = st["pos"]["VOO"]
    assert p["stop_cid"] and abs(p["stop_px"] - round(92.01 - p["dist"], 2)) < 1e-9 and "tgt_px" not in p
    clock["now"] = at(15, 57, 5); t.step()     # flat by the close
    xc = [k for k in b.orders if k.startswith("test_orb_spyx-")][0]
    b.fill(xc, 92.5)
    clock["now"] = at(15, 58); t.step()
    assert "VOO" not in t.load()["pos"]
    tt = t.db.kv_get("test_trades")
    assert len(tt) == 1 and tt[0]["sleeve"] == "test_orb_spy" and "excluded" in tt[0]["label"]
    assert not t.db.kv_get("noise_trades")
    assert "VOO" not in (t.db.kv_get("daytrade_symbols") or [])


def test_old_break_is_never_chased(tmp_path):
    path = flat_range(30) + [(100.1, 100.8, 100.0, 100.7)] * 300
    t, b, clock = make(tmp_path, path)
    clock["now"] = at(9, 10); t.step()
    clock["now"] = at(11, 0); t.step()         # break happened at 10:00, sleeve looks at 11:00
    assert not [k for k in b.orders if k.startswith("test_")]
    assert "before the sleeve was watching" in t.load()["test"]["books"]["test_orb_spy"]["why"]


def test_off_by_default():
    assert Cfg.from_env({}).test is False

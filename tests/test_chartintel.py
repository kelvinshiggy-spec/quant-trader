"""Chart intelligence (qt/chartintel): causality, detection, scoring, guard rails, coordinator invariants, hook."""
import datetime as dt
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import pytest

from qt.chartintel import evaluator as ev
from qt.chartintel import features as feat
from qt.chartintel import guard, mtf
from qt.chartintel.analyzer import ChartAnalyzer
from qt.chartintel.calibration import Calibrator
from qt.chartintel.data import bars_from_ib, rth
from qt.chartintel.live import ChartIntelHook
from qt.chartintel.master import MasterConfig, Signal, coordinate, load_config, prop_risk_check, system_trades
from qt.chartintel.strategy import ChartAIStrategy
from qt.chartintel.vision import VisionAnalyzer
from qt.markettime import session


def make_5m(n_sessions=30, seed=1, start=dt.date(2024, 1, 2)):
    rng = np.random.default_rng(seed)
    rows, d, px = [], start, 100.0
    while len({r[-1] for r in rows}) < n_sessions:
        s = session(d)
        if s:
            t = pd.Timestamp(s[0])
            while t + pd.Timedelta(minutes=5) <= pd.Timestamp(s[1]):
                o = px
                c = o * (1 + rng.normal(0, 0.002))
                h = max(o, c) * (1 + abs(rng.normal(0, 0.001)))
                lo = min(o, c) * (1 - abs(rng.normal(0, 0.001)))
                rows.append((t, o, h, lo, c, float(rng.integers(1000, 5000)), d))
                px = c
                t += pd.Timedelta(minutes=5)
        d += dt.timedelta(days=1)
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume", "session"]).set_index("ts")
    df.index = pd.DatetimeIndex(df.index).tz_convert("UTC")
    return df


@pytest.fixture(scope="module")
def bars():
    return make_5m()


@pytest.fixture(scope="module")
def built(bars):
    return mtf.build(bars, 5, ("5m", "15m", "1h"))


# ------------------------------------------------------------------ causality / alignment
def test_features_are_causal(bars):
    full = feat.compute(bars, intraday=True)
    cut = 900
    part = feat.compute(bars.iloc[:cut], intraday=True)
    cols = [c for c in part.columns if c != "session"]
    a, b = full.iloc[:cut][cols].astype(float), part[cols].astype(float)
    pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-9, atol=1e-9)


def test_mtf_alignment_uses_only_closed_bars(bars):
    full, _ = mtf.build(bars, 5, ("5m", "15m", "1h"))
    cut = 1000
    part, _ = mtf.build(bars.iloc[:cut], 5, ("5m", "15m", "1h"))
    cols = [c for c in part.columns if c.startswith(("15m_", "1h_", "1d_"))]
    pd.testing.assert_frame_equal(full.iloc[:cut][cols].astype(float), part[cols].astype(float),
                                  check_exact=False, rtol=1e-9, atol=1e-9)
    # 1h bar 9:30-10:30 must not be visible at the 10:25 base bar (ends 10:30 -> visible exactly at 10:30 close)
    day = bars["session"].iloc[0]
    o = pd.Timestamp(session(day)[0])
    r1 = full.loc[o + pd.Timedelta(minutes=50)]     # 10:20-10:25 bar
    r2 = full.loc[o + pd.Timedelta(minutes=55)]     # 10:25-10:30 bar ends with the first 1h bar
    assert np.isnan(r1["1h_close"]) and r2["1h_close"] == pytest.approx(full.loc[o + pd.Timedelta(minutes=55), "close"])


def test_daily_features_are_previous_session(built):
    f, frames = built
    d = frames["1d"]
    sess = f["session"].iloc[-1]
    prev = d.index[list(d.index).index(sess) - 1]
    assert f["1d_close"].iloc[-1] == pytest.approx(d.loc[prev, "close"])


# ------------------------------------------------------------------ detection on hand-made bars
def _df(ohlc):
    idx = pd.date_range("2024-01-02 15:00", periods=len(ohlc), freq="5min", tz="UTC")
    return pd.DataFrame(ohlc, columns=["open", "high", "low", "close"], index=idx).assign(volume=1000.0)


def test_bos_choch_and_sweep():
    # up-leg with swing high at bar 4, pull back, break above it (BOS up), then break the swing low (CHoCH down)
    seq = [(10, 10.2, 9.9, 10.1), (10.1, 10.4, 10.0, 10.3), (10.3, 10.6, 10.2, 10.5), (10.5, 10.8, 10.4, 10.7),
           (10.7, 11.0, 10.6, 10.8), (10.8, 10.9, 10.4, 10.5), (10.5, 10.6, 10.2, 10.3), (10.3, 10.4, 10.0, 10.2),
           (10.2, 10.5, 10.1, 10.4), (10.4, 10.7, 10.3, 10.6), (10.6, 11.3, 10.5, 11.2), (11.2, 11.4, 11.0, 11.1),
           (11.1, 11.2, 10.6, 10.7), (10.7, 10.8, 9.7, 9.8), (9.8, 9.9, 9.5, 9.6)]
    f = feat.compute(_df(seq), intraday=False, pivot_k=2)
    assert (f["bos"] == 1).any()
    assert (f["choch"] == -1).any() or (f["bos"] == -1).any()
    first_up = f.index[(f["bos"] == 1).to_numpy()][0]
    assert f.loc[first_up, "close"] > f.loc[first_up, "sh_last"] or f.loc[first_up, "close"] > 11.0


def test_fvg_detection():
    seq = [(10, 10.1, 9.9, 10.0)] * 5 + [(10.0, 10.2, 9.95, 10.15), (10.2, 10.9, 10.2, 10.85), (10.9, 11.2, 10.5, 11.1)]
    f = feat.compute(_df(seq), intraday=False, pivot_k=2)
    assert f["fvg_new"].iloc[-1] == 1           # low 10.5 > high two bars back 10.2


def test_engulfing_and_hammer():
    seq = [(10, 10.1, 9.8, 9.85), (9.8, 10.2, 9.75, 10.15), (10.0, 10.05, 9.5, 10.02)]
    c = feat.candles(_df(seq))
    assert c["c_bull_engulf"].iloc[1] == 1
    assert c["c_hammer"].iloc[2] == 1


# ------------------------------------------------------------------ evaluator
def test_score_bounds_symmetry_and_vetoes(built):
    f, _ = built
    row = f.iloc[-1]
    px, a = float(row["close"]), float(row["5m_atr"])
    long_ = ev.evaluate(row, ev.Candidate("X", "A_momentum", 1, px, px - a), "5m")
    short = ev.evaluate(row, ev.Candidate("X", "A_momentum", -1, px, px + a), "5m")
    for r in (long_, short):
        assert 0 <= r.score <= 100 and r.reasons and r.probability is None and r.probability_source == "uncalibrated"
    # directional components flip sign between a long and a short with the same geometry
    assert long_.components["htf_trend"] == pytest.approx(-short.components["htf_trend"])
    bad = ev.evaluate(row, ev.Candidate("X", "A_momentum", 1, px, px + a), "5m")
    assert bad.action == "NO_TRADE" and "bad_stop" in bad.vetoes
    conf = ev.evaluate(row, ev.Candidate("X", "A_momentum", 1, px, px - a), "5m", opposite=True)
    assert conf.action == "NO_TRADE" and "conflict" in conf.vetoes


def test_weights_fixed():
    assert sum(ev.WEIGHTS.values()) == 100 and ev.MIN_ROOM_R == 0.5


def test_calibrator_needs_data_and_is_monotone():
    c = Calibrator().fit([50] * 10, [1] * 10)
    assert not c.ready and c.label == "uncalibrated"
    rng = np.random.default_rng(0)
    s = rng.uniform(30, 80, 3000)
    y = (rng.uniform(size=3000) < (s - 20) / 100).astype(float)
    c = Calibrator().fit(s, y, before="2024-01-01")
    p = c.predict([35, 50, 65, 80])
    assert c.ready and np.all(np.diff(p) >= 0)
    assert Calibrator.from_json(c.to_json()).predict_one(60) == c.predict_one(60)


# ------------------------------------------------------------------ hallucination guard
def test_guard_blocks_invented_prices(built):
    f, _ = built
    row = f.iloc[-1]
    px, a = float(row["close"]), float(row["5m_atr"])
    rec = ev.evaluate(row, ev.Candidate("X", "A_momentum", 1, px, px - a, target=px * 3), "5m", threshold=0)
    _, errs = guard.enforce(rec, f, "5m")
    assert errs and rec.action == "NO_TRADE" and any("outside the traded range" in e for e in errs)
    rec2 = ev.evaluate(row, ev.Candidate("X", "A_momentum", 1, px, px - a), "5m")
    rec2.facts["5m_rsi"] = 99.0 if abs((row["5m_rsi"] or 0) - 99) > 1 else 1.0
    assert any("does not match" in e for e in guard.check(rec2, f, "5m"))


# ------------------------------------------------------------------ coordinator invariants
def _rec(action, score=60):
    return NS(action=action, score=score)


def test_coordinator_confirm_veto_and_risk_last():
    calls = []

    def risk(s):
        calls.append(s.symbol)
        return (s.symbol != "RISKY"), ["daily loss limit"]
    cfg = MasterConfig(mode="confirm")
    sigs = [Signal("AAA", "A_momentum", 1, 10, 9, rec=_rec("BUY")),
            Signal("BBB", "A_momentum", 1, 10, 9, rec=_rec("NO_TRADE")),
            Signal("CCC", "A_momentum", 1, 10, 9, rec=None),
            Signal("RISKY", "A_momentum", 1, 10, 9, rec=_rec("BUY"))]
    d = {x.signal.symbol: x for x in coordinate(sigs, {}, cfg, risk)}
    assert d["AAA"].accepted
    assert not d["BBB"].accepted and "chart AI" in d["BBB"].reasons[0]
    assert not d["CCC"].accepted                      # fails closed
    assert not d["RISKY"].accepted and d["RISKY"].reasons == ["risk: daily loss limit"]
    assert calls == ["AAA", "RISKY"]                  # risk runs for everything the AI would allow


def test_ai_can_never_override_hard_risk_or_add_size():
    cfg = MasterConfig(mode="both", ai_max_size_mult=3.0)
    assert cfg.ai_max_size_mult == 1.0
    sig = Signal("AAA", "AI_chart", 1, 10, 9, source="ai", rec=_rec("BUY", 99))
    d = coordinate([sig], {}, cfg, lambda s: (False, ["max drawdown halt"]))[0]
    assert not d.accepted and d.size_mult <= 1.0
    ok = coordinate([sig], {}, cfg, lambda s: (True, []))[0]
    assert ok.accepted and ok.size_mult <= 1.0


def test_coordinator_duplicates_conflicts_modes():
    cfg = MasterConfig(mode="shadow")
    sigs = [Signal("AAA", "A_momentum", 1, 10, 9, strength=2), Signal("AAA", "B_orb", 1, 10, 9, strength=1),
            Signal("BBB", "X", 1, 10, 9), Signal("BBB", "Y", -1, 10, 11), Signal("CCC", "Z", 1, 10, 9),
            Signal("DDD", "AI_chart", 1, 10, 9, source="ai")]
    d = coordinate(sigs, {"CCC": -1}, cfg)
    acc = [(x.signal.symbol, x.signal.strategy) for x in d if x.accepted]
    assert acc == [("AAA", "A_momentum")]
    why = {(x.signal.symbol, x.signal.strategy): x.reasons for x in d}
    assert any("duplicate" in r for r in why[("AAA", "B_orb")])
    assert any("conflicting" in r for r in why[("BBB", "X")])
    assert any("conflict: opposite" in r for r in why[("CCC", "Z")])
    assert any("independent mode is off" in r for r in why[("DDD", "AI_chart")])
    # shadow mode never filters on the AI's opinion
    d2 = coordinate([Signal("EEE", "A_momentum", 1, 10, 9, rec=_rec("NO_TRADE"))], {}, cfg)
    assert d2[0].accepted


def test_max_positions_and_restrictions():
    cfg = MasterConfig(mode="off", max_positions=2, blocked_symbols=["BAD"])
    d = coordinate([Signal("A1", "s", 1, 10, 9), Signal("A2", "s", 1, 10, 9), Signal("BAD", "s", 1, 10, 9)],
                   {"Z": 1}, cfg)
    assert [x.accepted for x in d] == [True, False, False]


def test_prop_rules_hard_check():
    from qt.core.risk import Guard, load_accounts
    g = Guard(load_accounts()["topstep_50k"])
    chk = prop_risk_check(g, lambda: -1000.0)          # daily loss limit hit
    d = coordinate([Signal("MNQ", "NOISE", 1, 10, 9)], {}, MasterConfig(mode="off"), chk)[0]
    assert not d.accepted and "account rules" in d.reasons[0]


def test_bad_mode_rejected_and_env_override(tmp_path):
    with pytest.raises(ValueError):
        MasterConfig(mode="yolo")
    p = tmp_path / "c.json"
    p.write_text('{"mode": "shadow"}')
    assert load_config(p, {"CHARTINTEL_MODE": "confirm"}).mode == "confirm"
    assert load_config().mode == "shadow"           # shipped default


def test_system_trades_one_position_per_symbol():
    t = pd.DataFrame({"symbol": ["A", "A", "A", "B"], "strategy_name": ["s1", "AI_chart", "s2", "s1"],
                      "entry_time": ["2024-01-02 15:00", "2024-01-02 15:00", "2024-01-02 16:00", "2024-01-02 15:05"],
                      "exit_time": ["2024-01-02 15:30", "2024-01-02 15:20", "2024-01-02 16:30", "2024-01-02 15:10"],
                      "r": [1, 1, 1, 1]})
    kept = system_trades(t, {"AI_chart": 1})
    assert list(kept["strategy_name"]) == ["s1", "s1", "s2"]


# ------------------------------------------------------------------ vision (optional, local, never trusted)
class FakeHTTP:
    def __init__(self, response):
        self.response = response

    def post(self, url, json):
        return NS(raise_for_status=lambda: None, json=lambda: {"response": self.response})


def test_vision_off_by_default_and_sanitized():
    assert not VisionAnalyzer().read(b"png").available
    raw = '{"trend": "down", "patterns": ["double_top", "moon_pattern", "4521.25"], "structure": "bos_down"}'
    v = VisionAnalyzer({"backend": "ollama"}, http=FakeHTTP(raw)).read(b"png", {"5m_trend": 1.0, "5m_last_break": 1.0})
    assert v.available
    assert v.labels == {"patterns": ["double_top"]}          # trend + structure contradicted the OHLCV facts
    assert any("moon_pattern" in x for x in v.dropped) and any("contradicts" in x for x in v.dropped)
    down = VisionAnalyzer({"backend": "ollama"}, http=FakeHTTP("not json")).read(b"png")
    assert not down.available


# ------------------------------------------------------------------ analyzer cache, AI strategy, IBKR bars
def test_analyzer_cache_and_snapshot(bars):
    an = ChartAnalyzer()
    s1 = an.snapshot("X", bars)
    s2 = an.snapshot("X", bars)
    assert s1 == s2 and an.hits == 1 and an.misses == 1
    assert s1["status"] == "ok" and set(s1["timeframes"]) >= {"5m", "15m", "1h", "1d"}
    assert an.snapshot("X", bars.head(10))["status"] == "insufficient data"


def test_ai_strategy_needs_chart_columns(bars):
    from qt.strategies.features import intraday_features
    from qt.chartintel.strategy import attach
    f = intraday_features(bars, None, None, 5)
    assert not ChartAIStrategy().signals(f)["entry"].any()
    ch, _ = mtf.build(bars, 5)
    g = attach(f, ch)
    sig = ChartAIStrategy().signals(g)
    e = sig["entry"].to_numpy()
    assert (sig.loc[e, "stop"] < g.loc[e, "close"]).all()


def test_ibkr_bars_and_rth():
    raw = [NS(date=pd.Timestamp("2024-01-02 14:30", tz="UTC") + pd.Timedelta(minutes=i), open=1.0, high=1.2, low=0.9,
              close=1.1, volume=10) for i in range(3)] + [NS(date=pd.Timestamp("2024-01-02 14:35", tz="UTC"),
                                                             open=1, high=0.5, low=0.9, close=1, volume=1)]
    df = bars_from_ib(raw)
    assert len(df) == 3 and list(df.columns) == ["open", "high", "low", "close", "volume"]
    pre = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
                       index=pd.DatetimeIndex(["2024-01-02 14:29", "2024-01-02 14:30", "2024-01-02 20:59",
                                               "2024-01-02 21:00"], tz="UTC"))
    assert len(rth(pre, 1)) == 2


def test_ibkr_source_refuses_live_port():
    from qt.chartintel.data import IBKRSource
    from qt.ibkr.adapter import IBKRAdapter, LiveAccountRefused
    ib = NS(isConnected=lambda: False)
    with pytest.raises(LiveAccountRefused):
        IBKRSource(IBKRAdapter(ib=ib, port=7496)).bars("SPY", "5m")


# ------------------------------------------------------------------ live hook
def _opp(sym="X", strategy="A_momentum", stop=None, **kw):
    return NS(symbol=sym, strategy=strategy, signal=True, stop=stop, target=None, status="EXECUTE", explanation={}, **kw)


def test_hook_shadow_never_vetoes_confirm_does(bars):
    px = float(bars["close"].iloc[-1])
    h = ChartIntelHook(cfg=MasterConfig(mode="shadow"))
    o = _opp(stop=px * 1.01)                 # invalid stop -> AI says NO_TRADE
    h.annotate("X", bars, None, [o], dt.datetime(2024, 3, 1, tzinfo=dt.timezone.utc))
    assert o.explanation["chart_ai"]["action"] == "NO_TRADE" and h.veto(o) is None
    hc = ChartIntelHook(cfg=MasterConfig(mode="confirm"))
    assert hc.veto(o) and "chart AI" in hc.veto(o)
    assert hc.veto(_opp(strategy="AI_chart")) is None
    assert hc.veto(_opp(sym="BTC/USD")) is None                   # not gated live
    assert "fails closed" in hc.veto(_opp())                       # 5-minute stock with no evaluation
    off = ChartIntelHook(cfg=MasterConfig(mode="off"))
    o2 = _opp(stop=px * 0.99)
    off.annotate("X", bars, None, [o2], dt.datetime(2024, 3, 1, tzinfo=dt.timezone.utc))
    assert "chart_ai" not in o2.explanation and off.veto(o2) is None


def test_api_chartintel_endpoint(tmp_path):
    from fastapi.testclient import TestClient
    from qt.api.app import create_app
    from qt.db import DB
    from tests.test_engine_api import settings
    s = settings(tmp_path)
    db = DB(s.db_path)
    db.kv_set("chartintel", {"mode": "shadow", "recommendations": [
        {"ts": "2026-12-05T15:00:00+00:00", "symbol": "SPY", "strategy": "B_orb", "ai_action": "NO_TRADE", "engine_status": "WATCH"},
        {"ts": "2026-12-05T15:05:00+00:00", "symbol": "QQQ", "strategy": "A_momentum", "ai_action": "BUY", "engine_status": "EXECUTE"}]})
    c = TestClient(create_app(s, db))
    assert c.get("/api/chartintel").status_code == 401
    c.post("/api/login", json={"username": "admin", "password": "correct horse battery"})
    r = c.get("/api/chartintel").json()
    assert r["mode"] == "shadow" and r["daily"][0] == {"day": "2026-12-05", "signals": 2, "ai_buy": 1, "ai_no_trade": 1, "executed": 1}


def test_hook_hides_probabilities_when_validation_says_uncalibrated(monkeypatch, bars):
    import qt.chartintel.live as L
    monkeypatch.setattr(L, "_verdict", lambda: {"probabilities": "uncalibrated (OOS Brier does not beat base rate)"})
    h = ChartIntelHook(cfg=MasterConfig(mode="shadow", calibration_file="qt/chartintel/results/calibration.json"))
    assert not h.cal.ready
    px = float(bars["close"].iloc[-1])
    o = _opp(stop=px * 0.99)
    h.annotate("X", bars, None, [o], dt.datetime(2024, 3, 1, tzinfo=dt.timezone.utc))
    assert o.explanation["chart_ai"]["probability"] is None
    assert o.explanation["chart_ai"]["probability_source"] == "uncalibrated"
    assert h.ai_signal("X", bars, None, bars) is None          # AI_chart not computed outside independent mode

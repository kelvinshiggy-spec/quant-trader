"""Live-engine hook. Default mode is SHADOW: every strategy signal gets a chart-intelligence recommendation that is
logged and shown on the dashboard, and no order changes. In confirm mode the hook can only turn an EXECUTE into a
REJECT; it never creates, enlarges or un-rejects a trade, and the guardian (hard risk limits) still runs after it.

State written for the dashboard (kv "chartintel"): mode, recent recommendations (accepted / rejected), latest
snapshot per symbol, cache stats, the validation verdict and the calibration table.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path

import pandas as pd

from .analyzer import ChartAnalyzer, describe
from .calibration import Calibrator
from .evaluator import Candidate
from .master import MasterConfig, load_config

log = logging.getLogger("chartintel")
VERDICT_FILE = Path(__file__).resolve().parent / "results" / "verdict.json"


def _verdict() -> dict:
    try:
        return json.loads(VERDICT_FILE.read_text())
    except (OSError, ValueError):
        return {"status": "not validated"}


class ChartIntelHook:
    MAX_RECS = 300
    LIVE_BARS = 800       # ~10 sessions of 5-minute bars: enough warm-up for 1h EMA50; daily context comes separately

    def __init__(self, db=None, cfg: MasterConfig | None = None, is_paper: bool = True):
        self.cfg = cfg or load_config()
        self.db = db
        self.is_paper = is_paper
        self.an = ChartAnalyzer(base_tf="5m", tfs=tuple(t for t in self.cfg.timeframes if t in ("5m", "15m", "1h")))
        self.cal = Calibrator()
        cp = Path(self.cfg.calibration_file) if self.cfg.calibration_file else None
        if cp is not None and not cp.is_absolute():
            cp = Path(__file__).resolve().parents[2] / cp
        if cp is not None and cp.exists():
            try:
                self.cal = Calibrator.from_json(cp.read_text())
            except (OSError, ValueError, TypeError) as e:
                log.warning("calibration file unreadable (%s); probabilities shown as uncalibrated", e)
        if not str(_verdict().get("probabilities", "")).startswith("calibrated"):
            self.cal.ready = False       # out-of-sample calibration failed: never show a number as a win probability
        self.recs: list[dict] = []
        self.snaps: dict[str, dict] = {}

    @property
    def enabled(self) -> bool:
        return self.cfg.consulted

    def annotate(self, symbol: str, rth_bars: pd.DataFrame, daily: pd.DataFrame | None, opps: list, now: dt.datetime):
        """Attach a recommendation to each signalling opportunity of one symbol (same bar). Never raises."""
        if not self.enabled:
            return
        try:
            sig = [o for o in opps if getattr(o, "signal", False) and getattr(o, "stop", None)]
            if not sig:
                return                   # analysis runs only when a strategy fires (keeps the small VM idle)
            rth_bars = rth_bars.tail(self.LIVE_BARS)
            f = self.an.frame(symbol, rth_bars, daily)
            if f.empty:
                for o in sig:
                    o.explanation["chart_ai"] = {"action": "NO_TRADE", "reasons": ["insufficient bars for analysis"],
                                                 "mode": self.cfg.mode}
                return
            self.snaps[symbol] = describe(symbol, f, "5m")
            for o in sig:
                cand = Candidate(symbol, o.strategy, 1, float(f["close"].iloc[-1]), float(o.stop), o.target,
                                 str(f.index[-1]))
                # stock strategies are long-only, so same-bar opposite signals cannot occur on this path
                rec = self.an.evaluate(symbol, rth_bars, cand, daily, self.cfg.threshold, self.cal, opposite=False)
                d = rec.to_dict() if rec else {"action": "NO_TRADE", "reasons": ["analysis unavailable"]}
                d["mode"] = self.cfg.mode
                o.explanation["chart_ai"] = d
        except Exception as e:  # noqa: BLE001 - analysis must never break the trading loop
            log.exception("chart intelligence failed for %s", symbol)
            for o in opps:
                if getattr(o, "signal", False):
                    o.explanation["chart_ai"] = {"action": "NO_TRADE", "reasons": [f"analysis error: {e}"],
                                                 "mode": self.cfg.mode, "error": True}

    def ai_signal(self, symbol: str, rth_bars: pd.DataFrame, daily, feats: pd.DataFrame) -> dict | None:
        """AI_chart (independent research strategy) on the latest closed bar: {entry, stop, strength} or None."""
        if not self.cfg.independent:
            return None                  # AI_chart is only computed when independent/both mode is switched on
        try:
            from .strategy import ChartAIStrategy, attach
            rth_bars = rth_bars.tail(self.LIVE_BARS)
            ch = self.an.frame(symbol, rth_bars, daily)
            if ch.empty:
                return None
            f = attach(feats.tail(len(ch)), ch)
            row = ChartAIStrategy().signals(f).iloc[-1]
            return {"entry": bool(row["entry"]), "stop": float(row["stop"]), "strength": float(row["strength"]),
                    "close": float(f["close"].iloc[-1])}
        except Exception:  # noqa: BLE001
            log.exception("AI_chart signal failed for %s", symbol)
            return None

    def veto(self, o) -> str | None:
        """Reason to refuse an EXECUTE (confirm/both modes only), else None. Fails closed in confirm mode."""
        if not self.cfg.confirm or getattr(o, "strategy", "") == "AI_chart":
            return None                     # AI_chart is the AI's own signal; confirmation applies to the strategies
        exp = getattr(o, "explanation", None) or {}
        ca = exp.get("chart_ai")
        if not ca:
            # live analysis covers the 5-minute stock path; daily and crypto signals are not gated live (yet)
            if "/" in o.symbol or exp.get("timeframe") not in (None, "5Min"):
                return None
            return "chart AI: no evaluation (confirm mode fails closed)"
        if ca.get("action") != "BUY":
            why = "; ".join(ca.get("reasons", [])[:2])
            return f"chart AI: {ca.get('action', 'NO_TRADE')} (score {ca.get('score', '?')}){': ' + why if why else ''}"
        return None

    def record(self, opps: list, now: dt.datetime):
        if not self.enabled:
            return
        for o in opps:
            ca = (getattr(o, "explanation", None) or {}).get("chart_ai")
            if not ca:
                continue
            self.recs.append({"ts": now.isoformat(), "symbol": o.symbol, "strategy": o.strategy,
                              "engine_status": o.status, "ai_action": ca.get("action"), "score": ca.get("score"),
                              "probability": ca.get("probability"), "probability_source": ca.get("probability_source"),
                              "entry": ca.get("entry"), "stop": ca.get("stop"), "target": ca.get("target"),
                              "rr": ca.get("rr"), "regime": ca.get("regime"), "reasons": ca.get("reasons", [])[:4],
                              "invalidation": ca.get("invalidation"), "mode": self.cfg.mode})
        self.recs = self.recs[-self.MAX_RECS:]
        self.publish(now)

    def publish(self, now: dt.datetime):
        if self.db is None:
            return
        self.db.kv_set("chartintel", {
            "ts": now.isoformat(), "mode": self.cfg.mode, "threshold": self.cfg.threshold,
            "paper": self.is_paper, "recommendations": self.recs[-100:], "snapshots": self.snaps,
            "cache": {"hits": self.an.hits, "misses": self.an.misses, "last_build_ms": round(self.an.last_ms, 1)},
            "calibration": {"ready": self.cal.ready, "label": self.cal.label}, "validation": _verdict()})

"""Master coordinator: deterministic rules that combine strategy signals, AI recommendations and hard risk checks.

Modes (qt/core/config/chartintel.json "mode", env CHARTINTEL_MODE):
  off          chart intelligence not consulted
  shadow       recommendations are computed and logged, decisions are NEVER changed (default)
  confirm      a strategy entry needs an AI BUY/SELL on the same side (AI can only veto)
  independent  AI_chart signals may trade as their own strategy; strategy entries are not filtered
  both         confirm + independent

Invariants (unit-tested):
  * the AI can veto or reduce size, never add size, widen a stop, or skip the hard risk check;
  * the hard risk check (guardian / prop rules) runs last for every accepted candidate;
  * one position per symbol; opposite-direction candidates on one symbol in the same bar are both refused;
  * a candidate in the direction of an open position is a duplicate; against it, a conflict.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pandas as pd

MODES = ("off", "shadow", "confirm", "independent", "both")
CFG_PATH = Path(__file__).resolve().parents[1] / "core" / "config" / "chartintel.json"


@dataclass
class MasterConfig:
    mode: str = "shadow"
    threshold: float = 50.0
    max_positions: int = 8
    one_position_per_symbol: bool = True
    block_opposite: bool = True
    ai_max_size_mult: float = 1.0         # AI may scale a position down (<= 1), never up
    allowed_symbols: list | None = None    # trading restriction: None = any
    blocked_symbols: list = field(default_factory=list)
    timeframes: list = field(default_factory=lambda: ["5m", "15m", "1h", "1d"])
    vision: dict = field(default_factory=lambda: {"backend": "none"})
    calibration_file: str = ""

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"chart intelligence mode must be one of {MODES}, got {self.mode!r}")
        self.ai_max_size_mult = min(1.0, max(0.0, float(self.ai_max_size_mult)))

    @property
    def confirm(self) -> bool:
        return self.mode in ("confirm", "both")

    @property
    def independent(self) -> bool:
        return self.mode in ("independent", "both")

    @property
    def consulted(self) -> bool:
        return self.mode != "off"


def load_config(path: Path | None = None, env=os.environ) -> MasterConfig:
    raw = {}
    p = Path(path or CFG_PATH)
    if p.exists():
        raw = {k: v for k, v in json.loads(p.read_text()).items() if not k.startswith("_")}
    if env.get("CHARTINTEL_MODE"):
        raw["mode"] = env["CHARTINTEL_MODE"].strip().lower()
    if env.get("CHARTINTEL_THRESHOLD"):
        raw["threshold"] = float(env["CHARTINTEL_THRESHOLD"])
    keep = MasterConfig.__dataclass_fields__
    return MasterConfig(**{k: v for k, v in raw.items() if k in keep})


@dataclass
class Signal:
    symbol: str
    strategy: str
    side: int
    entry: float
    stop: float
    target: float | None = None
    strength: float = 0.0
    source: str = "strategy"     # strategy | ai
    rec: object = None           # evaluator.Recommendation (optional)


@dataclass
class Decision:
    signal: Signal
    accepted: bool
    reasons: list
    size_mult: float = 1.0
    ai_action: str = ""


RiskCheck = Callable[[Signal], tuple]   # -> (approved: bool, reasons: list[str])


def prop_risk_check(guard, day_pnl_fn: Callable[[], float], extra: RiskCheck | None = None) -> RiskCheck:
    """Hard check from the account/prop rules (qt.core.risk.Guard: drawdown floor, daily loss limit, failed account),
    optionally chained with another hard check (e.g. the capital guardian). Used as `risk_check` in coordinate()."""
    def check(sig: Signal):
        if not guard.can_trade(day_pnl_fn()):
            return False, [f"account rules ({guard.rules.name}): drawdown / daily loss limit / status {guard.status}"]
        return extra(sig) if extra else (True, [])
    return check


def coordinate(signals: list[Signal], positions: dict, cfg: MasterConfig, risk_check: RiskCheck | None = None) -> list[Decision]:
    """Decide one bar's candidates. positions: symbol -> side (+1/-1) of open positions (incl. pending orders)."""
    out: list[Decision] = []
    by_sym: dict[str, list[Signal]] = {}
    for s in signals:
        by_sym.setdefault(s.symbol, []).append(s)
    n_open = len(positions)
    # strategies before AI, then stronger first: deterministic ordering
    order = sorted(signals, key=lambda s: (s.source != "strategy", -float(s.strength or 0), s.strategy, s.symbol))
    taken: dict[str, int] = {}
    for s in order:
        reasons = []
        ai_act = getattr(s.rec, "action", "") if s.rec is not None else ""
        sides = {x.side for x in by_sym[s.symbol]}
        if cfg.allowed_symbols is not None and s.symbol not in cfg.allowed_symbols:
            reasons.append("restricted: symbol not in allowed list")
        if s.symbol in cfg.blocked_symbols:
            reasons.append("restricted: symbol blocked")
        if s.source == "ai" and not cfg.independent:
            reasons.append("AI independent mode is off")
        if cfg.block_opposite and len(sides) > 1:
            reasons.append("conflicting signals on this symbol (buy and sell in the same bar)")
        held = positions.get(s.symbol)
        if held is not None:
            reasons.append("duplicate: position already open in this direction" if held == s.side
                           else "conflict: opposite position already open")
        if cfg.one_position_per_symbol and s.symbol in taken:
            reasons.append("duplicate: another signal on this symbol was accepted this bar")
        if cfg.confirm and s.source == "strategy":
            want = "BUY" if s.side > 0 else "SELL"
            if s.rec is None:
                reasons.append("chart AI: no evaluation available (confirm mode fails closed)")
            elif ai_act != want:
                reasons.append(f"chart AI: {ai_act or 'NO_TRADE'} (score {getattr(s.rec, 'score', '?')})")
        if not reasons and n_open + len(taken) >= cfg.max_positions:
            reasons.append(f"max positions ({cfg.max_positions}) reached")
        if not reasons and risk_check is not None:
            ok, why = risk_check(s)        # HARD limits: always last, never skipped, never overridden
            if not ok:
                reasons.extend(f"risk: {w}" for w in (why or ["rejected"]))
        accepted = not reasons
        if accepted:
            taken[s.symbol] = s.side
        size = cfg.ai_max_size_mult if (accepted and s.source == "ai") else 1.0
        out.append(Decision(s, accepted, reasons, min(1.0, size), ai_act))
    return out


def system_trades(trades: pd.DataFrame, priority: dict | None = None) -> pd.DataFrame:
    """Trade-level portfolio rule used in validation: one position per symbol across all strategies. Trades are taken
    in entry-time order (ties: strategy priority, then strategy name); a trade is skipped while another accepted trade
    on the same symbol is still open. Long-only books cannot hold opposite positions; a short (side -1) and a long on
    the same symbol never overlap because of the same rule."""
    if trades.empty:
        return trades
    t = trades.copy()
    t["e_ts"] = pd.to_datetime(t["entry_time"], utc=True)
    t["x_ts"] = pd.to_datetime(t["exit_time"], utc=True)
    pr = priority or {}
    t["prio"] = t["strategy_name"].map(lambda s: pr.get(s, 0))
    t = t.sort_values(["e_ts", "prio", "strategy_name"])
    busy_until: dict[str, pd.Timestamp] = {}
    keep = []
    for i, r in zip(t.index, t.itertuples(index=False)):
        u = busy_until.get(r.symbol)
        if u is not None and r.e_ts < u:
            keep.append(False)
            continue
        keep.append(True)
        busy_until[r.symbol] = r.x_ts
    return t[keep].drop(columns=["e_ts", "x_ts", "prio"])

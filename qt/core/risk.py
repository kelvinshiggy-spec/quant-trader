"""Account rules + sizing + prop-style guard, independent of strategy and broker."""
from __future__ import annotations
import json
import math
from dataclasses import dataclass
from pathlib import Path

CFG = Path(__file__).resolve().parent / "config"   # inside the package so the Docker image (COPY qt) ships it


@dataclass(frozen=True)
class AccountRules:
    name: str
    kind: str                     # prop | personal | paper
    start_balance: float
    max_drawdown: float
    drawdown_mode: str            # eod_trailing | intraday_trailing | static
    risk_frac: float
    max_contracts: int
    instrument: str
    platform: str
    profit_target: float | None = None
    daily_loss_limit: float | None = None
    consistency: float | None = None
    firm: str | None = None
    verified: bool = False
    mode: str = "challenge"           # challenge | funded | personal
    payout_cushion: float = 0.0       # funded: never withdraw below this balance above start
    monthly_fee: float = 0.0
    activation_fee: float = 0.0
    one_time_fee: float = 0.0
    drawdown_lock: float = 0.0        # EOD trailing max loss stops rising at start + this (Topstep 0, Lucid/FundedNext +100)


def load_accounts(path: Path | None = None) -> dict[str, AccountRules]:
    raw = json.loads(Path(path or CFG / "accounts.json").read_text())
    keep = AccountRules.__dataclass_fields__
    return {k: AccountRules(name=k, **{f: v for f, v in d.items() if f in keep}) for k, d in raw.items() if not k.startswith("_")}


def load_instruments(path: Path | None = None) -> dict:
    return {k: v for k, v in json.loads(Path(path or CFG / "instruments.json").read_text()).items() if not k.startswith("_")}


def size(unit_sigma_usd: float, rules: AccountRules) -> int:
    """Units (shares/contracts) so that one daily sigma of P&L = risk_frac x max drawdown, capped."""
    if not unit_sigma_usd or unit_sigma_usd <= 0 or not math.isfinite(unit_sigma_usd):
        return 0
    return max(0, min(int(rules.risk_frac * rules.max_drawdown // unit_sigma_usd), rules.max_contracts))


@dataclass
class Guard:
    """Tracks an account against its rules (balance relative to start)."""
    rules: AccountRules
    bal: float = 0.0
    peak: float = 0.0
    best_day: float = 0.0
    status: str = "active"        # active | passed | failed

    @property
    def floor(self) -> float:
        r = self.rules
        if r.drawdown_mode == "static":
            return -r.max_drawdown
        return min(self.peak - r.max_drawdown, r.drawdown_lock)

    def can_trade(self, day_pnl: float) -> bool:
        r = self.rules
        if self.status == "failed":
            return False
        if r.daily_loss_limit is not None and day_pnl <= -r.daily_loss_limit:
            return False
        return self.bal + day_pnl > self.floor

    def end_day(self, day_pnl: float):
        r = self.rules
        if self.bal + day_pnl <= self.floor:
            self.status = "failed"
        self.bal += day_pnl
        self.best_day = max(self.best_day, day_pnl)
        self.peak = max(self.peak, self.bal)
        # Topstep consistency (official): best day <= 55% of the profit target, otherwise the target rises to best/0.55
        need = r.profit_target and (max(r.profit_target, self.best_day / r.consistency) if r.consistency else r.profit_target)
        if self.status == "active" and need and self.bal >= need:
            self.status = "passed"

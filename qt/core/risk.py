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
        return min(self.peak - r.max_drawdown, 0.0)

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
        if (self.status == "active" and r.profit_target and self.bal >= r.profit_target
                and (r.consistency is None or self.best_day <= r.consistency * self.bal)):
            self.status = "passed"

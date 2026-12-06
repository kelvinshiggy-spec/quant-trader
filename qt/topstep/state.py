"""Persistent per-account risk state for the Topstep bot (survives restarts; atomic JSON writes).

Everything the compliance engine needs that the broker does not give us directly: the end-of-day peak (for the
trailing MLL), today's P&L, best day, trading days, loss streaks, used client order ids, the expected position and
balance (reconciliation), kill switch and suspension."""
from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(os.environ.get("QT_TOPSTEP_DIR", "data-local/topstep"))


@dataclass
class AccountState:
    account_id: str
    kind: str = "unknown"
    start_balance: float | None = None
    peak_eod: float | None = None
    day: str | None = None
    day_pnl: float = 0.0
    best_day: float = 0.0
    trading_days: int = 0
    traded_today: bool = False
    consec_losses: int = 0
    consec_loss_days: int = 0
    entries_today: int = 0
    last_order_at: str | None = None
    used_cids: list = field(default_factory=list)
    expected_position: int = 0
    expected_balance: float | None = None
    pending_entry: str | None = None
    open_risk_usd: float = 0.0
    kill_switch: bool = False
    suspended: bool = False
    suspend_reason: str = ""
    payouts: int = 0
    last_payout_date: str | None = None
    eod: list = field(default_factory=list)          # [(date, balance)]
    log: list = field(default_factory=list)          # last 200 compliance decisions / events

    # -------------------------------------------------------------- persistence
    @staticmethod
    def path(account_id: str, root: Path | None = None) -> Path:
        return Path(root or ROOT) / f"state_{account_id}.json"

    @classmethod
    def load(cls, account_id: str, root: Path | None = None) -> "AccountState":
        p = cls.path(account_id, root)
        if p.exists():
            d = json.loads(p.read_text())
            return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        return cls(account_id=str(account_id))

    def save(self, root: Path | None = None) -> Path:
        p = self.path(self.account_id, root)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.used_cids = self.used_cids[-1000:]
        self.log = self.log[-200:]
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(asdict(self), f, indent=1, default=str)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
        return p

    # -------------------------------------------------------------- lifecycle
    def roll(self, today: dt.date) -> None:
        """Start a new trading day (call once per session before trading)."""
        if self.day == today.isoformat():
            return
        if self.day is not None or self.traded_today:
            if self.traded_today:
                self.trading_days += 1
            self.best_day = max(self.best_day, self.day_pnl)
            self.consec_loss_days = self.consec_loss_days + 1 if self.day_pnl < 0 else (0 if self.day_pnl > 0 else self.consec_loss_days)
        self.day, self.day_pnl, self.traded_today, self.entries_today = today.isoformat(), 0.0, False, 0
        self.consec_losses = 0                    # the losing-trade breaker pauses for the rest of the session only

    def record_eod(self, today: dt.date, balance: float) -> None:
        """End-of-day broker balance (after the 3:10 PM CT flat): moves the trailing MLL peak."""
        self.eod.append((today.isoformat(), balance))
        self.eod = self.eod[-400:]
        self.peak_eod = balance if self.peak_eod is None else max(self.peak_eod, balance)
        self.expected_balance = balance

    def on_entry_sent(self, cid: str, now: dt.datetime, risk: float) -> None:
        self.used_cids.append(cid)
        self.pending_entry = cid
        self.entries_today += 1
        self.last_order_at = now.isoformat()
        self.traded_today = True
        self.open_risk_usd = risk

    def on_entry_filled(self, qty_signed: int) -> None:
        self.pending_entry = None
        self.expected_position = qty_signed

    def on_entry_dead(self) -> None:
        self.pending_entry = None
        self.open_risk_usd = 0.0

    def on_close(self, pnl: float, balance: float | None = None) -> None:
        self.expected_position = 0
        self.open_risk_usd = 0.0
        self.day_pnl += pnl
        self.consec_losses = self.consec_losses + 1 if pnl < 0 else 0
        if balance is not None:
            self.expected_balance = balance
        elif self.expected_balance is not None:
            self.expected_balance += pnl

    def note(self, now: dt.datetime, text: str) -> None:
        self.log.append((now.isoformat(timespec="seconds"), text))

    def suspend(self, reason: str) -> None:
        self.suspended, self.suspend_reason = True, reason

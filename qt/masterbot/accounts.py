"""Five-account manager: one master signal -> compliant per-account order intents, three operating modes
(evaluation / funded / live_funded), rule monitoring and payout tracking.  Broker-independent: orders go to a
`submit(intent)` callable (TopstepX adapter, IBKR paper, or a simulator).  Nothing here buys, opens or connects an
account; accounts in config/accounts.json stay disabled until Kelvin approves each one, and live_trading stays false.

Rules (Topstep, help.topstep.com read 2026-12-06): EOD-trailing max loss locked at the start balance, real-time breach,
55% consistency in the Combine, 2 minimum days, flat by 3:10 PM CT, up to 5 Express Funded accounts, copying across
one's own accounts allowed, hedging across accounts banned, API not allowed on Live Funded."""
from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from . import topstep_sim as TS

CFG = Path(__file__).resolve().parent / 'config' / 'accounts.json'
PLAN = {'topstep_50k': '50K', 'topstep_100k': '100K', 'topstep_150k': '150K'}


def load(path: Path = CFG) -> dict:
    return json.loads(Path(path).read_text())


@dataclass
class Account:
    id: str
    firm: str
    plan: str
    mode: str = 'evaluation'            # evaluation | funded | live_funded
    enabled: bool = False
    balance: float = 0.0                # P&L relative to the start balance
    peak_eod: float = 0.0
    day_pnl: float = 0.0
    best_day: float = 0.0
    trading_days: int = 0
    win_days: int = 0                   # winning days >= the firm's threshold since the last payout
    payouts: int = 0
    paid: float = 0.0
    after_payout: bool = False
    status: str = 'active'              # active | suspended | failed | passed | payout_ready | stopped
    traded_today: bool = False
    events: list = field(default_factory=list)

    # ------------------------------------------------------------------ rules
    def rules(self) -> dict:
        p = TS.plan(PLAN[self.plan])
        return p['eval'] if self.mode == 'evaluation' else p['funded']

    def floor(self) -> float:
        r = self.rules()
        if self.mode != 'evaluation' and self.after_payout:
            return 0.0
        return min(self.peak_eod - float(r['mdd']), 0.0)

    def allowance(self, open_pnl: float = 0.0) -> float:
        return self.balance + self.day_pnl + open_pnl - self.floor()

    def target_needed(self) -> float:
        r = TS.plan(PLAN[self.plan])['eval']
        need = float(r['target'])
        if r.get('consistency') and self.best_day > 0:
            need = max(need, self.best_day / float(r['consistency']))
        return need

    def note(self, kind: str, msg: str):
        self.events.append(dict(at=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), account=self.id, kind=kind, msg=msg))


class Manager:
    def __init__(self, cfg: dict | None = None, submit=None):
        self.cfg = cfg or load()
        self.accounts = [Account(**a) for a in self.cfg['accounts']]
        self.submit = submit or (lambda intent: None)
        self.sent: set[str] = set()                 # duplicate-order prevention (signal id x account)
        self.direction: dict[str, int] = {}         # instrument -> side held across ALL accounts (no hedging)

    # ------------------------------------------------------------------ permissions
    def automation_allowed(self, a: Account) -> bool | None:
        return self.cfg['firms'][a.firm]['automation'].get(a.mode)

    def can_trade(self, a: Account, now_et: dt.time | None = None, data_age_s: float = 0.0) -> tuple[bool, str]:
        if self.cfg.get('live_trading'):
            return False, 'live_trading must stay false (paper / simulated accounts only)'
        if self.cfg.get('kill_switch'):
            return False, 'kill switch on'
        if not a.enabled:
            return False, 'account disabled (needs Kelvin approval)'
        if a.status in ('failed', 'suspended', 'passed', 'stopped'):
            return False, f'status {a.status}'
        ok = self.automation_allowed(a)
        if ok is not True:
            return False, f'automation on {a.firm} {a.mode} is {"not allowed" if ok is False else "unconfirmed"}: manual only'
        if data_age_s > float(self.cfg.get('stale_data_seconds', 150)):
            return False, f'stale data ({data_age_s:.0f}s)'
        if now_et is not None:
            f = self.cfg['firms'][a.firm]
            h, m = map(int, f['flat_by_et'].split(':'))
            cut = (dt.datetime.combine(dt.date.today(), dt.time(h, m)) - dt.timedelta(minutes=int(f['no_entry_minutes_before_flat']))).time()
            if now_et >= cut:
                return False, 'too close to the firm flat time'
        return True, 'ok'

    def contracts(self, a: Account) -> int:
        return int(self.cfg['profiles'][a.mode][a.plan].get('contracts', 0))

    # ------------------------------------------------------------------ signals -> order intents
    def on_signal(self, sig: dict, now_et: dt.time | None = None, data_age_s: float = 0.0) -> list[dict]:
        """sig: id, symbol, side (+1/-1), stop_dist_usd_per_contract, stop_px, target_px."""
        out = []
        held = self.direction.get(sig['symbol'])
        if held is not None and held != sig['side']:
            for a in self.accounts:
                a.note('blocked', f"signal {sig['id']} opposite to the side already held on another account (hedging ban)")
            return out
        for a in self.accounts:
            key = f"{sig['id']}:{a.id}"
            if key in self.sent:
                continue
            ok, why = self.can_trade(a, now_et, data_age_s)
            if not ok:
                a.note('skip', why); continue
            n = self.contracts(a)
            prof = self.cfg['profiles'][a.mode][a.plan]
            stop = prof.get('daily_profit_stop_per_contract')
            if a.mode == 'evaluation' and stop and a.day_pnl >= stop * n:
                a.note('skip', 'evaluation daily profit stop reached'); continue
            risk = n * float(sig['stop_dist_usd_per_contract'])
            if n <= 0 or risk * float(self.cfg.get('suspend_when_allowance_below_risk_x', 1.25)) > a.allowance():
                a.status = 'suspended'
                a.note('suspended', f'remaining loss allowance ${a.allowance():.0f} too small for risk ${risk:.0f}')
                continue
            intent = dict(order_ref=key, account=a.id, symbol=sig['symbol'], side=sig['side'], qty=n,
                          stop_px=sig.get('stop_px'), target_px=sig.get('target_px'))
            self.sent.add(key)
            self.submit(intent)
            out.append(intent)
        if out:
            self.direction[sig['symbol']] = sig['side']
        return out

    def on_flat(self, symbol: str):
        self.direction.pop(symbol, None)

    # ------------------------------------------------------------------ P&L, end of day, payouts
    def on_fill_pnl(self, account_id: str, pnl: float, worst_open: float = 0.0):
        a = self.get(account_id)
        if a.balance + a.day_pnl + min(worst_open, 0.0) <= a.floor():
            a.status = 'failed'; a.note('failed', 'maximum loss limit touched (real-time)')
            return
        a.day_pnl += pnl; a.traded_today = True

    def end_of_day(self):
        for a in self.accounts:
            if a.status == 'failed':
                continue
            if a.traded_today:
                a.trading_days += 1
                a.best_day = max(a.best_day, a.day_pnl)
            win_usd = float(TS.plan(PLAN[a.plan])['funded']['win_usd'])
            if a.mode != 'evaluation' and a.day_pnl >= win_usd:
                a.win_days += 1
            a.balance += a.day_pnl
            if a.balance <= a.floor():
                a.status = 'failed'; a.note('failed', 'end-of-day balance at or below the loss floor')
            a.peak_eod = max(a.peak_eod, a.balance)
            a.day_pnl = 0.0; a.traded_today = False
            if a.mode == 'evaluation' and a.status == 'active':
                e = TS.plan(PLAN[a.plan])['eval']
                if a.balance >= a.target_needed() and a.trading_days >= int(e['min_days']):
                    a.status = 'passed'; a.note('passed', f'evaluation target met (${a.balance:.0f}); awaiting funded account')
            if a.mode == 'funded' and a.status in ('active', 'payout_ready'):
                if self.payout_amount(a) > 0:
                    if a.status != 'payout_ready':
                        a.note('payout_ready', f'payout available: ${self.payout_amount(a):.0f}')
                    a.status = 'payout_ready'

    def payout_amount(self, a: Account) -> float:
        f = TS.plan(PLAN[a.plan])['funded']
        if a.win_days < int(f['win_days']) or a.balance <= 0:
            return 0.0
        cushion = float(self.cfg['profiles']['funded'][a.plan].get('payout_cushion_usd', f['mdd']))
        amt = min(float(f['pct']) * a.balance, float(f['caps'][0]), a.balance - cushion)
        return amt if amt >= float(f['min_payout']) else 0.0

    def record_payout(self, account_id: str):
        """Called after Kelvin requested the payout on the firm's site (payout requests stay manual)."""
        a = self.get(account_id)
        amt = self.payout_amount(a)
        if amt <= 0:
            return 0.0
        a.balance -= amt; a.paid += amt * float(TS.plan(PLAN[a.plan])['funded']['split']); a.payouts += 1
        a.win_days = 0; a.after_payout = True; a.peak_eod = a.balance; a.status = 'active'
        a.note('payout', f'payout ${amt:.0f} recorded')
        return amt

    def promote(self, account_id: str, to: str):
        """Mode switch after the firm confirms it (evaluation -> funded, funded -> live_funded)."""
        a = self.get(account_id)
        a.mode = to; a.balance = 0.0; a.peak_eod = 0.0; a.best_day = 0.0; a.trading_days = 0; a.win_days = 0
        a.after_payout = False; a.status = 'active'
        if self.automation_allowed(a) is not True:
            a.status = 'stopped'
            a.note('stopped', f'{a.firm} {to}: automation not permitted/confirmed, the bot will not trade this account')
        else:
            a.note('mode', f'now {to}')

    def get(self, account_id: str) -> Account:
        return next(a for a in self.accounts if a.id == account_id)

    def kill(self, reason: str):
        self.cfg['kill_switch'] = True
        for a in self.accounts:
            a.note('kill', reason)


def replace_decision(ev_per_attempt: float, cost: float, bankroll: float, forward_ok: bool, reinvest_share: float = 0.3) -> dict:
    """Replace a failed account only if the research EV is positive, the forward test is on track, and the reinvest
    budget (share of payouts received) covers the cost."""
    budget = reinvest_share * bankroll
    ok = ev_per_attempt > 0 and forward_ok and budget >= cost
    why = [] if ok else [w for w, c in (('EV not positive', ev_per_attempt <= 0), ('forward test off track', not forward_ok),
                                        (f'reinvest budget ${budget:.0f} < cost ${cost:.0f}', budget < cost)) if c]
    return dict(replace=ok, reasons=why, budget=round(budget, 2))

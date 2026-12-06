"""Central risk manager for every strategy of the master bot (spec section 13). Pure logic, broker-independent:
the caller passes the account state and a proposed order; the manager answers approve / reject (with reasons) and the
number of contracts. It can only shrink or block an order, never enlarge one.

Rules (limits in qt/masterbot/config/risk.json, per account profile):
  mandatory stop-loss; max risk per trade ($ and % of equity / of the remaining prop loss allowance); max daily loss;
  max weekly drawdown; max total contracts; max correlated contracts (instrument groups); max simultaneous positions;
  duplicate-order protection (signal id); consecutive-loss pause; volatility protection (abnormal day -> size floor or
  skip); abnormal spread; slippage pause; stale data; connection loss; economic events (no size above the event cap
  near a scheduled release, Topstep rule); Topstep max-loss buffer; Topstep flat time; emergency kill switch.
Never: martingale (size never rises after a loss), averaging down (no second entry against an open position on the
same group), revenge trading (cool-down after a loss streak), profit caps (none unless a firm rule says so)."""
from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

CFG = Path(__file__).resolve().parent / 'config' / 'risk.json'
GROUPS = {'equity_index': {'MNQ', 'NQ', 'MES', 'ES', 'MYM', 'YM', 'M2K', 'RTY', 'QQQ', 'SPY', 'DIA', 'IWM'},
          'metals': {'MGC', 'GC', 'SIL', 'SI'}, 'energy': {'MCL', 'CL'}, 'crypto': {'MBT', 'MET'},
          'fx': {'M6E', '6E', 'M6B', '6B', '6J'}}


def group_of(sym: str) -> str:
    for g, s in GROUPS.items():
        if sym in s:
            return g
    return sym


def load(profile: str, path: Path | None = None) -> dict:
    raw = json.loads(Path(path or CFG).read_text())
    base = dict(raw['default'])
    base.update(raw['profiles'].get(profile, {}))
    base['profile'] = profile
    return base


@dataclass
class Order:
    signal_id: str
    strategy: str
    symbol: str
    side: int                      # +1 long, -1 short
    entry: float
    stop: float | None
    usd_per_point: float           # $ per 1.00 price move per contract
    tick: float
    requested: int | None = None   # contracts asked for (None: size from risk)
    expected_px: float | None = None


@dataclass
class State:
    equity: float                               # account equity now
    day_pnl: float = 0.0                        # realised + open today
    week_pnl: float = 0.0
    positions: dict = field(default_factory=dict)   # symbol -> signed contracts
    consecutive_losses: int = 0
    last_loss_at: dt.datetime | None = None
    seen_signals: set = field(default_factory=set)
    connected: bool = True
    last_bar_at: dt.datetime | None = None
    spread_ticks: float | None = None
    recent_slippage_ticks: list = field(default_factory=list)
    abnormal_day: bool = False
    vol_pct: float | None = None
    minutes_to_event: float | None = None       # minutes to the next scheduled high-impact release (abs)
    kill_switch: bool = False
    prop_floor: float | None = None             # prop account: balance level that breaches the max loss
    prop_max_micros: int | None = None


@dataclass
class Decision:
    approved: bool
    contracts: int
    reasons: list
    checks: dict

    def as_dict(self):
        return dict(approved=self.approved, contracts=self.contracts, reasons=self.reasons, checks=self.checks)


class RiskManager:
    def __init__(self, profile: str = 'ibkr_paper', cfg: dict | None = None):
        self.c = cfg or load(profile)

    # ------------------------------------------------------------------ sizing
    def size(self, o: Order, s: State) -> int:
        c = self.c
        risk1 = abs(o.entry - o.stop) * o.usd_per_point + c['cost_per_contract_usd'] if o.stop else math.inf
        budget = c['max_risk_per_trade_usd']
        if c.get('max_risk_per_trade_pct'):
            budget = min(budget, c['max_risk_per_trade_pct'] * s.equity)
        if s.prop_floor is not None and c.get('prop_risk_frac_of_allowance'):
            budget = min(budget, c['prop_risk_frac_of_allowance'] * max(s.equity - s.prop_floor, 0.0))
        n = int(budget // risk1) if risk1 > 0 and math.isfinite(risk1) else 0
        if o.requested is not None:
            n = min(n, int(o.requested)) if c.get('requested_is_cap', True) else int(o.requested)
        if s.consecutive_losses >= c['loss_streak_reduce_at']:
            n = min(n, max(1, n // 2))                       # shrink after losses: never martingale
        if s.abnormal_day or (s.vol_pct is not None and s.vol_pct >= c['vol_pct_reduce_at']):
            n = min(n, c['abnormal_day_max_contracts'])
        return max(0, min(n, c['max_contracts_per_trade']))

    # ------------------------------------------------------------------ checks
    def check(self, o: Order, s: State, now: dt.datetime) -> Decision:
        c = self.c
        R: list[str] = []
        k: dict = {}

        def need(cond: bool, name: str, why: str):
            k[name] = bool(cond)
            if not cond:
                R.append(why)

        need(not s.kill_switch, 'kill_switch', 'emergency kill switch is on')
        need(s.connected, 'connection', 'broker connection lost')
        age = (now - s.last_bar_at).total_seconds() if s.last_bar_at else math.inf
        need(age <= c['stale_data_seconds'], 'fresh_data', f'stale market data ({age:.0f}s old)')
        need(o.stop is not None and (o.entry - o.stop) * o.side > 0, 'stop_loss', 'no valid protective stop')
        need(o.signal_id not in s.seen_signals, 'duplicate', 'duplicate signal / order')
        need(s.day_pnl > -c['max_daily_loss_usd'], 'daily_loss', 'daily loss limit reached')
        need(s.week_pnl > -c['max_weekly_drawdown_usd'], 'weekly_loss', 'weekly drawdown limit reached')
        cool = s.consecutive_losses >= c['loss_streak_pause_at'] and s.last_loss_at is not None and \
            (now - s.last_loss_at).total_seconds() < c['loss_streak_pause_minutes'] * 60
        need(not cool, 'loss_streak', 'cool-down after consecutive losses')
        need(s.spread_ticks is None or s.spread_ticks <= c['max_spread_ticks'], 'spread', 'abnormal spread')
        sl = s.recent_slippage_ticks[-c['slippage_window']:]
        need(not sl or sum(sl) / len(sl) <= c['max_avg_slippage_ticks'], 'slippage', 'recent slippage too high')
        need(not (s.abnormal_day and c['skip_abnormal_days']), 'abnormal_day', 'abnormal market day')
        open_pos = {k_: v for k_, v in s.positions.items() if v}
        need(len(open_pos) < c['max_positions'] or o.symbol in open_pos, 'max_positions', 'max simultaneous positions')
        same = open_pos.get(o.symbol, 0)
        need(same == 0, 'one_position_per_symbol', 'position already open in this symbol (no adding / averaging down)')
        g = group_of(o.symbol)
        corr = [(sym, q) for sym, q in open_pos.items() if group_of(sym) == g]
        need(not any(q * o.side < 0 for _, q in corr), 'no_conflict', 'opposite position open in a correlated instrument')
        if c.get('flat_by_et'):
            hh, mm = map(int, c['flat_by_et'].split(':'))
            need(_et_minutes(now) < hh * 60 + mm - c['no_entry_minutes_before_flat'], 'trading_hours', 'too close to the mandatory flat time')
        n = self.size(o, s)
        if s.minutes_to_event is not None and s.minutes_to_event <= c['event_window_minutes']:
            cap = c['event_max_contracts']
            if s.prop_max_micros:
                cap = min(cap, int(s.prop_max_micros * c['event_max_share_of_firm_max']))
            n = min(n, cap)
            k['event_cap'] = cap
        corr_n = sum(abs(q) for _, q in corr)
        n = min(n, max(0, c['max_correlated_contracts'] - corr_n))
        tot = sum(abs(q) for q in open_pos.values())
        n = min(n, max(0, c['max_total_contracts'] - tot))
        if s.prop_max_micros is not None:
            n = min(n, max(0, s.prop_max_micros - tot))
        if s.prop_floor is not None and o.stop is not None:
            loss = abs(o.entry - o.stop) * o.usd_per_point * n + c['cost_per_contract_usd'] * n
            room = s.equity - s.prop_floor - c['prop_floor_buffer_usd']
            while n > 0 and loss > room:
                n -= 1
                loss = abs(o.entry - o.stop) * o.usd_per_point * n + c['cost_per_contract_usd'] * n
            k['prop_room_usd'] = round(room, 2)
        need(n > 0, 'size', 'risk budget allows 0 contracts')
        ok = not R
        return Decision(ok, n if ok else 0, R, k)

    def record(self, s: State, o: Order, d: Decision):
        """Remember an approved signal so a repeat is refused (duplicate-order protection)."""
        if d.approved:
            s.seen_signals.add(o.signal_id)


def _et_minutes(now: dt.datetime) -> int:
    try:
        from zoneinfo import ZoneInfo
        t = now.astimezone(ZoneInfo('America/New_York')) if now.tzinfo else now
    except Exception:  # pragma: no cover
        t = now
    return t.hour * 60 + t.minute

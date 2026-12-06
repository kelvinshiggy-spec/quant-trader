"""Master-bot decision logic (spec sections 14 and 22): one pass per decision time.

  1 verify data integrity           -> no trade if stale / gappy / disconnected
  2 identify the regime             -> logged with every signal (no validated regime gate exists: none is applied)
  3 scan Noise Champion             -> frozen rules (qt/core/noise_area.py), the only strategy allowed to trade
  4 scan ORB                        -> research / shadow mode only unless config says 'active' (DEV-passed, forward shadow; see schedule.json)
  5 central risk manager            -> approve / shrink / reject every order
  6 Noise priority                  -> on any conflict the Noise signal wins
  7 ORB independent                 -> only when 'active', flat in the group and risk capacity remains
  8 confluence                      -> recorded, never adds size
  9 no conflicting / duplicate positions (risk manager)
 10 nothing qualifies               -> no trade (logged as 'stand aside')

Session awareness: the active session is identified from the clock (qt/masterbot/sessions.SESSIONS, DST-aware); a
strategy may act only in sessions listed for it in config/schedule.json, which holds ONLY combinations that passed
validation (today: Noise Champion on MNQ in the New York regular session). Everything else is monitored, never traded.
No parameter is ever changed by this code (no self-modification)."""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from .risk_manager import Decision, Order, RiskManager, State, group_of

SCHEDULE = Path(__file__).resolve().parent / 'config' / 'schedule.json'


def load_schedule(path: Path | None = None) -> dict:
    return json.loads(Path(path or SCHEDULE).read_text())


def active_sessions(now: dt.datetime, sessions: dict) -> list[str]:
    out = []
    for name, (tz, start, mins) in sessions.items():
        t = now.astimezone(ZoneInfo(tz))
        hh, mm = map(int, start.split(':'))
        off = (t.hour * 60 + t.minute - (hh * 60 + mm)) % 1440
        if off < mins:
            out.append(name)
    return out


@dataclass
class Signal:
    strategy: str            # 'noise' | 'orb'
    symbol: str              # execution symbol (MNQ, MES, ...)
    side: int
    entry: float
    stop: float
    target: float | None
    usd_per_point: float
    tick: float
    requested: int | None = None
    signal_id: str = ''
    meta: dict = field(default_factory=dict)


@dataclass
class Step:
    at: str
    session: list
    regime: dict
    data_ok: bool
    data_issues: list
    signals: list
    decisions: list
    confluence: bool
    action: str


class MasterBot:
    def __init__(self, risk: RiskManager, schedule: dict | None = None, sessions: dict | None = None):
        self.risk = risk
        self.sched = schedule or load_schedule()
        from .sessions import SESSIONS
        self.sessions = sessions or SESSIONS

    def mode(self, strategy: str) -> str:
        return self.sched['strategies'].get(strategy, {}).get('mode', 'off')

    def allowed(self, strategy: str, symbol: str, sess: list[str]) -> bool:
        st = self.sched['strategies'].get(strategy, {})
        return st.get('mode') == 'active' and any(
            c['symbol'] == symbol and c['session'] in sess for c in st.get('validated', []))

    def step(self, now: dt.datetime, state: State, signals: list[Signal], regime: dict,
             data_issues: list[str] | None = None) -> Step:
        sess = active_sessions(now, self.sessions)
        data_issues = list(data_issues or [])
        if not state.connected:
            data_issues.append('broker disconnected')
        decisions = []
        noise = [s for s in signals if s.strategy == 'noise']
        orb = [s for s in signals if s.strategy == 'orb']
        conf = any(n.side == o.side and group_of(n.symbol) == group_of(o.symbol) for n in noise for o in orb)
        if data_issues:
            for s in signals:
                decisions.append(dict(strategy=s.strategy, symbol=s.symbol, side=s.side, approved=False, contracts=0,
                                      mode=self.mode(s.strategy), reasons=['data integrity: ' + '; '.join(data_issues)]))
            return Step(now.isoformat(), sess, regime, False, data_issues, [vars(s) for s in signals], decisions, conf,
                        'stand aside (data)')
        taken_groups: dict[str, int] = {}
        for s in noise + orb:                                    # Noise first = priority
            mode = self.mode(s.strategy)
            d: dict = dict(strategy=s.strategy, symbol=s.symbol, side=s.side, mode=mode, confluence=conf)
            g = group_of(s.symbol)
            if g in taken_groups and s.strategy != 'noise':
                d.update(approved=False, contracts=0,
                         reasons=['Noise Champion has priority in this instrument group' if taken_groups[g] != s.side
                                  else 'confluence recorded; no extra exposure'])
                decisions.append(d); continue
            o = Order(s.signal_id or f'{s.strategy}:{s.symbol}:{now:%Y%m%d%H%M}:{s.side}', s.strategy, s.symbol, s.side,
                      s.entry, s.stop, s.usd_per_point, s.tick, s.requested)
            dec: Decision = self.risk.check(o, state, now)
            if mode != 'active' or not self.allowed(s.strategy, s.symbol, sess):
                d.update(approved=False, contracts=0, shadow_contracts=dec.contracts if dec.approved else 0,
                         reasons=[f'{s.strategy} is in {mode} mode or not validated for {s.symbol} in {sess}'] + dec.reasons)
            else:
                d.update(dec.as_dict())
                if dec.approved:
                    self.risk.record(state, o, dec)
                    taken_groups[g] = s.side
            decisions.append(d)
        act = 'trade' if any(x.get('approved') for x in decisions) else ('stand aside' if not signals else 'no qualified trade')
        return Step(now.isoformat(), sess, regime, True, [], [vars(s) for s in signals], decisions, conf, act)

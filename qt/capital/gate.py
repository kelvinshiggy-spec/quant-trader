"""Personal IBKR live-execution gate. Live trading in the personal account is allowed ONLY when every check passes.

Default answer: NOT allowed. Two independent locks:
  1. this gate (config flag + Kelvin's written authorization + forward/data/risk evidence), and
  2. qt/ibkr/adapter.py, which in this build refuses any non-paper IBKR account (ids not starting with DU) and the
     live ports 4001/7496. Removing lock 2 is a reviewed code change, not a setting.

python -m qt.capital.gate [evidence.json]   -> prints which checks pass/fail."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import margin as M

CFG = Path(__file__).resolve().parent / 'config' / 'personal_ibkr.json'


def load(path: Path = CFG) -> dict:
    return json.loads(Path(path).read_text())


def adapter_allows_live() -> bool:
    """Lock 2: the IBKR adapter in this build is paper-only."""
    from qt.ibkr.adapter import is_paper_account
    return is_paper_account('U1234567')     # a live-style id; False while the adapter is paper-only


def evaluate(cfg: dict | None = None, evidence: dict | None = None) -> dict:
    cfg = cfg or load()
    ev = evidence or {}
    g = cfg['forward_gates']
    auth = cfg.get('authorization') or {}
    checks = {
        'config_live_execution_enabled': bool(cfg.get('live_execution_enabled')),
        'kelvin_authorization_written': bool(auth.get('authorized_by')) and bool(auth.get('authorized_on'))
                                        and int(auth.get('max_contracts_authorized') or 0) >= 1,
        'forward_paper_trades': int(ev.get('forward_trades') or 0) >= int(g['min_forward_paper_trades']),
        'forward_paper_sessions': int(ev.get('forward_sessions') or 0) >= int(g['min_forward_sessions']),
        'forward_within_backtest_band': bool(ev.get('forward_within_band')),
        'genuine_market_data_check': float(ev.get('real_mnq_direction_agreement') or 0) >= 0.95,
        'risk_tests_passed': bool(ev.get('risk_tests_passed')) and bool(ev.get('risk_drills_passed')),
        'account_equity_covers_one_contract': float(ev.get('account_equity_usd') or 0)
                                              >= float(cfg['sizing']['min_equity_to_trade_usd']),
        'sizing_covers_ibkr_margin': float(cfg['sizing']['capital_per_contract_usd']) > M.IBKR_FUTURES['MNQ']['overnight_initial'],
        'adapter_allows_live_accounts': adapter_allows_live(),
    }
    failed = [k for k, v in checks.items() if not v]
    return dict(allowed=not failed, checks=checks, failed=failed,
                max_contracts=int(auth.get('max_contracts_authorized') or 0) if not failed else 0)


def main(argv=None):
    a = argv or sys.argv[1:]
    ev = json.loads(Path(a[0]).read_text()) if a else {}
    r = evaluate(evidence=ev)
    print('PERSONAL LIVE TRADING:', 'ALLOWED' if r['allowed'] else 'DISABLED')
    for k, v in r['checks'].items():
        print(f"  [{'x' if v else ' '}] {k}")
    return 0 if r['allowed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

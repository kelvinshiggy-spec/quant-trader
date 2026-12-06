"""Express Funded payout eligibility (Standard path) and the payout -> personal IBKR reinvestment ledger.

TopstepX has no API to request a payout, so the bot only TELLS the owner when a payout is due and how much to ask
for (status / notifications); the owner requests it in the Topstep dashboard and then records it here
(`python -m qt.topstep payout ID AMOUNT`), which drops the bot's MLL to the account start (Topstep: $0 after any
payout) and books the after-tax share for the personal IBKR account (policy from the capital plan, PR #12:
100% of after-tax payouts until IBKR holds $26,000, then 50%). Personal live trading stays disabled; the ledger is
bookkeeping only."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .compliance import load_json

REINVEST = dict(tax_rate=0.35, target_usd=26000.0, share_before=1.0, share_after=0.5)


def standard_eligibility(st, balance: float, cushion: float = 2500.0, dll_checkout: bool = True, rules=None) -> dict:
    """st: AccountState of an XFA (eod list of (date, balance), payouts, start_balance)."""
    r = (rules or load_json("topstep_rules.json"))["plans"]["50K"]["payouts"]
    s = r["standard"]
    since = st.eod
    last = getattr(st, "last_payout_date", None)
    if last:
        since = [x for x in st.eod if x[0] > last]
    prev = None
    wins, net = 0, 0.0
    base = st.start_balance if not last else None
    for d, b in since:
        ref = prev if prev is not None else (base if base is not None else b)
        day = b - ref
        wins += day >= s["win_day_min"]
        net += day
        prev = b
    profit = balance - (st.start_balance or 0.0)
    cap = s["cap_with_checkout_dll"] if dll_checkout else s["cap"]
    amt = min(s["pct_balance"] * profit, cap, profit - cushion)
    ok_days = wins >= s["win_days"]
    ok_net = net > 0 or st.payouts == 0
    eligible = ok_days and ok_net and amt >= r["min"]
    why = [] if eligible else [w for w, c in ((f"{wins}/{s['win_days']} winning days >= ${s['win_day_min']}", not ok_days),
                                              ("net P&L since last payout not positive", not ok_net),
                                              (f"amount ${amt:.0f} < ${r['min']} after keeping the ${cushion:.0f} cushion",
                                               amt < r["min"])) if c]
    return dict(eligible=bool(eligible), amount=round(max(amt, 0.0), 2), trader_share=round(max(amt, 0.0) * r["split"], 2),
                winning_days=int(wins), net_since_last=round(net, 2), why_not=why)


def record_payout(st, amount: float, when: dt.date, ledger_path: Path | None = None) -> dict:
    """Owner confirms a payout was taken: MLL -> account start for good, peak reset, ledger updated."""
    st.payouts += 1
    st.last_payout_date = when.isoformat()
    st.expected_balance = (st.expected_balance or 0.0) - amount
    st.peak_eod = st.expected_balance
    split = load_json("topstep_rules.json")["plans"]["50K"]["payouts"]["split"]
    return book(amount * split, when, ledger_path) if ledger_path else {}


def book(trader_usd: float, when: dt.date, path: Path) -> dict:
    L = json.loads(path.read_text()) if path.exists() else {"ibkr_usd": 0.0, "kept_usd": 0.0, "tax_usd": 0.0, "rows": []}
    tax = trader_usd * REINVEST["tax_rate"]
    after = trader_usd - tax
    room = max(REINVEST["target_usd"] - L["ibkr_usd"], 0.0)
    to_ibkr = min(after, room) * REINVEST["share_before"] + max(after - room, 0.0) * REINVEST["share_after"]
    L["ibkr_usd"] += to_ibkr
    L["kept_usd"] += after - to_ibkr
    L["tax_usd"] += tax
    L["rows"].append(dict(date=when.isoformat(), trader_usd=round(trader_usd, 2), tax_reserve=round(tax, 2),
                          to_ibkr=round(to_ibkr, 2), kept=round(after - to_ibkr, 2)))
    L["personal_live_trading"] = "DISABLED (qt/capital gate + paper-only IBKR adapter)"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(L, indent=1))
    return L

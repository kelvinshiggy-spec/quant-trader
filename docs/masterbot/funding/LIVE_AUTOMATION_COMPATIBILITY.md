# Live automation compatibility (2026-12-06)

Question: can the same bot keep trading automatically through Evaluation -> Funded (simulated) -> Live Funded
(real firm capital)? Only official sources count; "simulated funded automation" is not taken to mean live is allowed.

| Stage | Topstep | Tradeify | Vest Markets |
|---|---|---|---|
| Evaluation | **Yes**: custom bots via the TopstepX/ProjectX API (no HFT) | Yes, if sole owner, live video check, not used at any other firm | **No**: "API trading is not currently available on any Vest Capital account" |
| Funded (simulated) | **Yes** (Express Funded; up to 5; copying across own accounts allowed) | Yes (same conditions); microscalping rule for payouts | No |
| Live Funded (real capital) | **No: the API is not allowed on Live Funded accounts.** Call-up is discretionary; one Live account; XFA balances move into it | **Not addressed** for Elite Live (mandatory once selected; all sim accounts close) -> needs written confirmation | No |
| Runs from Kelvin's Mac | Yes: ProjectX REST + SignalR, Python, native on macOS ($14.50/month with code) | No official API; only via NinjaTrader 8 in Windows, a paid webhook bridge or Rithmic/CQG vendor conformance | - |
| Cloud / VPS | Prohibited (orders must come from the trader's own device) | Live video of enabling the code on your own PC | - |
| Trade copying to own accounts | Allowed | Not addressed; they scan for similar orders on other accounts | - |

## What this means

- **The bot cannot keep trading automatically on actual live funded capital at any of the three firms** as their
  rules stand today. At Topstep the bot runs through Combine and Express Funded (where payouts are real money), and
  must stop on any account called up to Live; Kelvin would trade Live by hand or decline the call-up if Topstep allows
  that (needs written confirmation).
- The account manager enforces this: `live_funded` mode on Topstep switches the account to `stopped` and the bot
  never sends it an order (`tests/test_accounts.py::test_live_funded_stops_bot_on_topstep`).
- Written confirmation to request before any purchase: Topstep (API copying to 5 own XFAs; what happens to bot
  accounts on a Live call-up); Tradeify (bots on Elite Live; own-account copying; accepted Mac route).

Sources: help.topstep.com (API, multiple XFAs 8284218, trade copier 8284140, Live Funded rules), help.tradeify.co
10468318 (guidelines for traders), docs.vestmarkets.com/vest-capital/overview; all read 2026-12-05/06.

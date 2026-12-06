# Topstep automation integration (spec section 11)

Status 2026-12-06: **designed and coded as a draft, never connected to a Topstep account.** Nothing was bought. No
Topstep order has ever been sent. Topstep stays the only prop firm; Lucid and all others are dropped.

## 1. What Topstep allows (official help centre, read 2026-12-06; details in `qt/core/config/firms/topstep.json`)

| Question | Answer | Consequence for the bot |
|---|---|---|
| Are bots / automated strategies allowed? | Yes, through the TopstepX platform's API (ProjectX Gateway). HFT is not allowed. | The frozen champion trades 0-6 times a day and holds ~105 min: not HFT. |
| Official API | ProjectX Gateway API: REST + real-time hubs, any language. $29/month, $14.50 with code `topstep`. | Python on Kelvin's Mac talks to it directly; no Windows, no NinjaTrader. |
| Where may orders come from? | The trader's own device. **VPS, VPN and remote/cloud servers are prohibited.** | The cloud VM may only show dashboards and logs. Orders must come from the Mac. The adapter refuses to start when `QT_DEPLOYMENT=cloud`. |
| Practice account | Free simulated 150K Practice account while any Combine subscription is active; the API docs say to test there first. | First Topstep step = practice account, not a Combine. |
| Trading Combine | API allowed. | Bot may trade a Combine after practice testing. |
| Express Funded (XFA) | API allowed. | Bot may trade an XFA. |
| **Live Funded** | **API not allowed.** | If Topstep ever calls the account up to Live, the bot must stop; manual trading only. |
| Products | CME/CBOT/NYMEX/COMEX futures on the Topstep list (MNQ, NQ, MES, ES, MYM, M2K, MGC, MCL, ...). No ETFs, stocks, spot FX or crypto. | Only MNQ (and other listed futures) can be traded there; the QQQ signal stays the data source. |
| Hours | Flat by 3:10 PM CT (4:10 PM ET); auto-liquidation then. | The champion is flat at 3:59 PM ET already. |
| Copying IBKR orders into Topstep | Not possible: Topstep accounts are only reachable through TopstepX. | Topstep execution is a separate adapter; IBKR orders are never routed to Topstep. |

## 2. Costs (verified prices, Dec 6 2026; Kelvin's decision, not bought)

| Item | Monthly | One-off |
|---|---|---|
| ProjectX API | $14.50 (code `topstep`) | |
| Trading Combine 50K / 100K / 150K | $49 / $99 / $199 until passed | |
| Activation after passing (Standard path) | | $149 |
| Cheapest way to paper trade on Topstep itself | $49 + $14.50 = **$63.50 per month** (50K Combine unlocks the free 150K Practice account) | |

## 3. Code

| File | Role | State |
|---|---|---|
| `qt/projectx/adapter.py` | TopstepX execution adapter with the same interface as `SimFuturesAdapter`, so the broker-independent runner drives it unchanged. Endpoints: `Auth/loginKey`, `Account/search`, `Contract/search`, `Order/place|search|cancel`, `Position/searchOpen|closeContract`. | DRAFT (Dec 6). Unit-tested against a fake server (`tests/test_projectx.py`); field names marked UNVERIFIED until the first real response. |
| `qt/masterbot/risk_manager.py` profiles `topstep_50k/100k/150k` | Contract caps, risk as a share of the **remaining** loss allowance (not the advertised balance), $250 floor buffer, daily and weekly caps, flat by 4:10 PM ET with no entries in the last 15 minutes. | Tested (`tests/test_masterbot.py`). |
| `qt/core/execution.ensure_allowed_here` | Refuses to place Topstep orders from the cloud. | In place. |

Safety switches in the adapter:
- trades only accounts of an allowed kind; default is the **practice** account only (`TOPSTEP_ACCOUNT_KIND=practice`); a Combine must be switched on deliberately; funded/Live accounts are refused;
- ProjectX has no OCA groups outside its "Auto OCO Brackets" account mode, so the adapter places a stop and a target and cancels the twin as soon as one fills; if both ever fill it flattens at market and reports it;
- no good-after-time leg: the runner itself closes at 3:59 PM ET, and Topstep auto-liquidates at 3:10 PM CT.

## 4. How the master bot would run on Topstep (once Kelvin approves a purchase)

1. Kelvin buys the cheapest Combine ($49/month 50K) and the API ($14.50/month), and creates an API key in TopstepX.
2. Kelvin types the key into `python -m qt.local ibkr-setup`-style prompts on the Mac (never in chat).
3. The bot runs **only on the free Practice account** for at least 20 sessions alongside the IBKR paper bot; fills are
   compared with IBKR paper and the backtest (same checks as the IBKR rehearsal).
4. Only after that, and only with Kelvin's written approval, the Combine account kind is switched on.

## 5. What is still unverified

- Real ProjectX response fields, order-status enum and practice-account naming (adapter marks them UNVERIFIED).
- Fill quality on TopstepX practice vs CME.
- Whether Topstep classifies a stop+target pair managed by software as acceptable (no rule against it was found).

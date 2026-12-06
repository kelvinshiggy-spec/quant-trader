# Prop firm comparison: Topstep, Tradeify, Vest Markets (2026-12-06)

Paper research only. Nothing bought. Rules from official pages read on 2026-12-05/06 (sources at the end); prices
and plan details marked "third-party" could not be read on an official page. Backtest numbers use the same frozen
champion trade log (QQQ 1-minute proxy, 1 MNQ, today's contract value, starts 2017-2026) for every firm
(`qt/masterbot/firms_funded.py`, `speed12.py`).

## Verdict

**Topstep is the best of the three for this bot, but no firm supports the full goal of automated trading on actual
live funded capital.** Topstep is the only one with an official API that runs natively on a Mac, it allows 5 Express
Funded accounts and copying across one's own accounts, and the backtest is a near tie with Tradeify. Its hard limit:
the API is not allowed on Live Funded accounts, so the bot must stop if Topstep calls an account up to Live.
Tradeify forbids using the same bot at another firm and has no API that works from a Mac. Vest Markets allows no API
trading on any account and does not trade CME futures.

## Firms and official sites

| Firm | Official site | What it is |
|---|---|---|
| Topstep | topstep.com, help.topstep.com | Futures prop firm; Trading Combine -> Express Funded (simulated) -> Live Funded (real capital) |
| Tradeify | tradeify.co, help.tradeify.co | Futures prop firm; Select / Growth evaluations, Lightning instant-funded; Elite Live |
| Vest Markets (Vest Capital) | vestmarkets.com, docs.vestmarkets.com | Perpetual-futures exchange (USDC margin) with a prop programme; not CME |

## Rules that matter for a 1-2 day pass, five accounts and live automation

| Rule | Topstep Combine 50K / 100K / 150K | Tradeify Select (Flex/Daily) | Tradeify Growth | Tradeify Lightning (instant) | Vest Capital |
|---|---|---|---|---|---|
| Pass in 1 day allowed? | **No** (min 2 days) | **No** (min 3 days) | **Yes** (min 1 day) | no evaluation | not stated |
| Minimum days | 2 | 3 | 1 | - | not stated |
| Profit target | $3,000 / $6,000 / $9,000 | $3,000 / $6,000 / $9,000 | $3,000 / $6,000 / $9,000 | none to start; per-payout goals | 5-20% |
| Consistency (evaluation) | best day <= 55% of profit (target rises) | 40% | none | 20-30% per payout | not stated |
| Max loss (evaluation) | $2,000 / $3,000 / $4,500 EOD trailing, real-time breach, locks at start | $2,000 / $3,000 / $4,500 EOD trailing, never locks in eval | $2,000 / $3,500 / $5,000 | $2,000 / $3,500 / $5,250 | 6-8% static |
| Daily loss limit | none (optional DLL path) | none | soft $1,250 / $2,500 / $3,750 | soft $1,250 / $2,250 / $3,000 | none since Nov 23 2026 |
| Price | $49 / $99 / $199 per month + $149 activation (no-activation path $85 / - / $229) | $174 / $265 / $369 one-time (third-party) | $145 / $255 / $369 (third-party) | $492 / $660 / $796 (third-party) | one-time; Instant = drawdown amount |
| Reset | new monthly subscription | $119 / $169 / $239 (third-party) | $95 / $169 / $229 (third-party) | - | not stated |
| Max funded accounts | 5 Express Funded at once; 1 Live Funded | 5 | 5 | 5 | not stated |
| Custom bots | yes, via TopstepX/ProjectX API, no HFT | yes if sole owner, live video check, **not at other firms** | same | same | **no API on any account** |
| API / Mac | official ProjectX REST + SignalR, Python, Mac OK ($29/month, $14.50 with code) | no API; Tradovate / Rithmic / WealthCharts platforms only | same | same | none |
| Trade copying across own accounts | allowed (help centre) | not addressed (needs written confirmation); Tradeify scans for similar orders on other accounts | same | same | - |
| Hedging across accounts | banned | banned (all accounts involved fail) | banned | banned | - |
| Local vs cloud | own device only; VPS/VPN/remote servers prohibited | live video of enabling the code on your own PC | same | same | - |
| Automation on real live capital | **not allowed** (API banned on Live Funded) | Elite Live: bots **not addressed** (needs written confirmation) | same | same | no |
| First payout | 5 winning days >= $150 (50K), 50% of balance, cap $2,000 / $3,000 / $5,000, min $125, 90% | Flex: 5 winning days >= $150-250, 50%, cap $2,500 / $3,500 / $4,500; Daily: daily | 5 days, 35% consistency, balance buffer | per-payout profit goal | claim any time |
| Later payouts | same cycle; loss floor moves to $0 after the first payout | same | caps rise per payout | caps rise | - |
| Split | 90% | 90% | 90% | 90% | 70-95% |
| Move to live | discretionary call-up; one Live account; XFA balances transfer in; Live starts at 20% of the balance | Elite Live after 3 payouts on one account or 10 in total, **mandatory once selected**, all sim accounts close | same | same | - |
| Direct-to-funded | none | Lightning (instant funded) | - | yes | Instant accounts |

## Backtest on the same trade log (1 MNQ unless stated, starts 2017-2026)

| Plan | Pass | Pass 90% band | Funded alive 120 days | Funded with a payout | Paid per funded | Fees per attempt | EV per attempt |
|---|---|---|---|---|---|---|---|
| **Topstep 50K Combine** | **81.8%** | 54-81% | **72.8%** | 87% | $3,364 | $544 | **+$2,208** |
| Topstep 100K | 76.8% | 35-74% | 86.7% | 79% | $3,336 | $1,221 | +$1,342 |
| Topstep 100K, 2 MNQ | 68.9% | 42-67% | 54.9% | 71% | $5,625 | $675 | +$3,201 |
| Topstep 150K, 2 MNQ | 81.9% | 49-81% | 74.1% | 59% of attempts | $7,308 | $1,636 | +$4,349 |
| Tradeify Select Flex 50K | 78.0% | 45-73% | 68.6% | 76% | $3,031 | $174 | +$2,190 |
| Tradeify Growth 50K | 82.1% | 51-81% | 73.2% | 59% | $1,342 | $145 | +$956 |
| Tradeify Lightning 50K (instant; "pass" = first payout) | 74.8% | 31-75% | 86.4% | 75% | $2,687 | $492 | +$2,195 |
| Tradeify Lightning 100K | 88.4% | 45-95% | 98.8% | 88% | $3,635 | $660 | +$2,975 |
| Vest Markets | not simulated: the bot cannot run there (no API; USDC perpetuals, not CME) | | | | | | |

All Topstep and Tradeify plans fail Kelvin's gate on at least one lower bound (pass or survival). Every plan's
attempts started in 2025 mostly failed (Topstep 50K 2.4%, Tradeify Select Flex 50K 2.4%, Growth 50K 29%).

## Needs written confirmation before any purchase

1. Topstep: that the same bot copying one signal to up to 5 of Kelvin's own Express Funded accounts through the API is
   fine (help centre allows copying; confirm for API bots), and what happens to the bot's XFAs on a Live call-up.
2. Tradeify: whether bots are allowed on Elite Live; whether copying across one's own Tradeify accounts is allowed
   (they scan for similar orders); which API/route would be accepted from a Mac.
3. Vest Markets: nothing to confirm; out.

Sources: help.topstep.com articles 8284218 (multiple XFAs), 8284140 (trade copier), Live Funded rules page,
API/ProjectX pages (read 2026-12-06, see `qt/core/config/firms/topstep.json`); help.tradeify.co article 10468318
(guidelines for traders) and the plan articles listed in `docs/TRADEIFY_VS_TOPSTEP.md`; docs.vestmarkets.com/vest-capital/overview.

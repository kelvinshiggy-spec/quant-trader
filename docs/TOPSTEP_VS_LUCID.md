# Topstep vs Lucid: head-to-head for the frozen Noise Area bot (2026-12-06)

Research only. Nothing bought, no account opened, the frozen strategy and the running IBKR paper bot were not touched.

## Pick: Topstep 150K Trading Combine (Standard path, Standard XFA payouts)

Topstep wins because it is the only one of the two where this bot can legally trade, from Kelvin's Mac, through an
official API, and it can be paper traded on Topstep's own platform before any real attempt. On the backtest the two are
tied on pass rate. Topstep keeps more funded accounts alive and pays more over a year, but it costs about 3.5x more in fees.

**Kelvin's deployment gate is still NOT met on either firm** (the bootstrap lower bound on pass rate is 42% for Topstep
and 36% for Lucid, under the 50% line). So no real challenge purchase is recommended yet.

## Backtest (same simulator, same trade log, same assumptions)

Frozen champion trade log 2016-2026 (QQQ proxy, 1 MNQ, rescaled to today's volatility, sigma $646/day), every start
day from 2017-01-01, evaluation and then funded account from the next session, intraday drawdown checked with each
trade's worst open P&L. Random baseline = the same trades with a coin-flip direction. Simulator `qt/core/propsim.py`,
rules as data in `qt/core/config/firms/topstep.json` and `lucid.json`. Fees now include monthly subscriptions,
activation and the API for every month the bot trades.

| Plan | Pass | Pass 90% band | Random | Median days | Funded alive 120d | Paid per funded | Payouts | Fees per attempt | EV per attempt | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| **Topstep 150K Combine** | **65.2%** | 42-72% | 14% | 106 | **75.7%** | $7,128 | 4.75 | $1,325 | **+$3,326** | NO-GO |
| Topstep 150K, payouts capped at 5 (call-up stress) | 65.2% | | | | 75.7% | $4,614 | | $1,326 | +$1,685 | NO-GO |
| Topstep 150K, Consistency payout path | 65.2% | 42-72% | 14% | 106 | 76.7% | $5,273 | 1.55 | $1,330 | +$2,110 | NO-GO |
| Topstep 150K, No-activation-fee path | 65.2% | 42-72% | 14% | 106 | 75.7% | $7,128 | 4.75 | $1,389 | +$3,262 | NO-GO |
| Topstep 150K, starts 2023+ | 53.8% | 24-82% | 15% | 95 | 69.7% | $5,550 | 3.37 | $1,102 | +$1,885 | NO-GO |
| Topstep 100K Combine | 51.7% | 33-56% | 15% | 62 | 53.2% | $4,721 | 3.02 | $501 | +$1,941 | NO-GO |
| Topstep 50K Combine | 41.3% | 27-46% | 19% | 28 | 20.7% | $2,498 | 1.83 | $196 | +$835 | NO-GO |
| Topstep Labs 150K Static (90-day expiry) | 4.5% | 1-9% | 1% | 43 | 89.0% | $8,576 | 5.09 | $329 | +$57 | NO-GO |
| **Lucid Flex 150K** | **63.7%** | 36-68% | 13% | 118 | 68.6% | $4,580 | 3.09 | $379 | **+$2,537** | NO-GO |
| Lucid Flex 150K, starts 2023+ | 50.2% | 21-81% | 14% | 108 | 45.4% | $3,022 | 2.08 | $379 | +$1,139 | NO-GO |
| Lucid Pro 150K (rules partly assumed) | 65.1% | 42-72% | 14% | 104 | 76.4% | $3,556 | 1.48 | $365 | +$1,949 | NO-GO |
| Lucid Flex 100K | 50.3% | 30-53% | 13% | 75 | 55.6% | $3,684 | 2.41 | $215 | +$1,637 | NO-GO |

Downside per attempt (150K): chance an attempt loses money overall is 51% on Topstep and 49% on Lucid. The typical
(median) attempt nets -$214 on Topstep and +$210 on Lucid. The worst attempt costs $2,562 on Topstep (monthly fees
while grinding) and $379 on Lucid. The first payout comes a median 44 sessions after passing on Topstep and 52 on Lucid.

Reproduction: Lucid Flex 150K gives 63.7% / +$2,537, identical to Dec 2 and Dec 5. Topstep 150K pass 65.2% / 106 days
matches the Dec 2 comparison (65% / 106 days).

## Side by side (official pages read 2026-12-06 / 2026-12-05)

| | Topstep | Lucid |
|---|---|---|
| Bots allowed | Yes, through the TopstepX/ProjectX API (no HFT) | Yes ("automated trading systems ... permitted") |
| Official API | **Yes**, REST + real-time hubs, any language. $29/month, $14.50 with code `topstep` | **None** |
| Runs on Kelvin's Intel Mac | **Yes, natively** (Python talks to the API) | Only NinjaTrader 8 inside Windows (VM or Boot Camp) + a NinjaScript bridge that is not built |
| Where orders may come from | Own computer only. VPS/VPN/remote servers banned (the cloud may log and show dashboards) | Not stated, so treated as own computer only |
| Paper trading on the firm itself | **Free Practice account** (simulated 150K) while any Combine subscription is active; the API docs say to test on it | None. The paid evaluation is the only simulated account |
| 150K rules | Target $9,000, max loss $4,500 end-of-day trailing (locks at start), consistency 55%, 2 min days, flat by 4:10 PM ET | Target $9,000, max loss $4,500 end-of-day trailing (locks at +$100), consistency 40%, flat by 4:45 PM ET |
| 150K cost | $199/month until passed + $149 activation + API $14.50/month | One-time ~$379 (third-party price; lucidtrading.com unreachable) |
| Funded payouts | 5 days of $150+, 50% of balance up to $5,000, 90/10, no payout count limit | 5 days of $250+, 50% of profit up to $3,000, 90/10, 5 payouts then moved live |
| Live stage | Discretionary call-up; **API not allowed on Live Funded** (the bot would have to stop) | After 5 payouts; bot status on Lucid live unknown |
| Verified | Rules, prices, API, practice: official help centre | Rules official; prices and VPS policy unverified |

## How to paper trade and backtest on Topstep

1. Backtest: done above. Re-run any time on any trade log (for example the IBKR paper runner's `trades.csv`):
   `python -m qt.core.propsim TRADES.csv --firm topstep --plan combine_150k [--sigma-now 646] --out r.json`
2. Free paper trading continues on IBKR (real MNQ, running on the Mac). It costs $0 and needs nothing new.
3. Paper trading on Topstep's own platform needs money: the cheapest route is a 50K Combine at $49/month plus the API at
   $14.50/month ($63.50/month, cancel any time). That unlocks the free 150K Practice account, and the bot trades only
   that account. The adapter (`qt/projectx/adapter.py`) is drafted from the official docs and tested against a fake
   gateway. By default it trades only the Practice account. It refuses Live Funded and refuses to run from the cloud.
   Its field names must be checked against the first real responses before it places an order.
4. A real 150K Combine attempt stays off until the deployment gate is met (forward evidence, then a re-run here).

## What changed in the code

- `qt/core/config/firms/topstep.json`: Topstep rules, prices, API, practice and Mac route as data, with sources.
- `qt/core/propsim.py`: per-plan evaluation expiry, and full fee model (monthly, activation, platform/API per month).
  Lucid results are unchanged.
- `qt/projectx/adapter.py` (+ `tests/test_projectx.py`): draft TopstepX adapter with the same interface as the IBKR
  adapter; `adapter_for("projectx")` now returns it.

## Unverified

- Topstep XFA 150K scaling chart is an image (only 1 MNQ is traded, so it never binds); ProjectX order-status and
  position-type enums and the account names for Practice/Combine; whether the Practice account has real-time data.
- Topstep Labs Static Combine: minimum days and XFA winning-day rule not stated (assumed 2 days and 5 x $150).
- Lucid prices and VPS policy (unchanged from Dec 5).
- All results use the QQQ-proxy trade log, not real MNQ fills.

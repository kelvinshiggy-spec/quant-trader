# Personal capital growth plan: Topstep payouts into a personal IBKR account

6 December 2026. Model and configs only. **Personal live execution is DISABLED** and stays disabled until the gates in
section 5 pass and Kelvin authorizes it in writing. Nothing here buys, connects or trades anything.

Code: `qt/capital/` (configs in `qt/capital/config/`). Rerun: `python -m qt.capital.run`. Gate status:
`python -m qt.capital.gate`. Data: `docs/capital/data/`.

## The plan in brief

1. **Payout engine:** Topstep 50K, No-Activation-Fee path with the $1,000 daily loss limit ($85/month + $14.50 API).
   Start with **one** Combine. Open another only when payouts already received, after all fees, exceed $1,500 for
   every slot already open. Stop at 5 Express Funded Accounts. Scaling is paid for by payouts and never comes out of
   pocket after the first Combine.
2. **Personal account:** IBKR, **MNQ only**, frozen Noise champion. Trading starts at 1 MNQ once the account holds
   **$26,000** (one contract's safe capital). It adds one contract per extra $26,000, and each step needs Kelvin's
   approval.
3. **Recommended reinvestment:** send **100% of after-tax payouts until the IBKR account holds $26,000, then 50%**.
   This reaches the first live contract as fast as 100% does, then lets Kelvin keep half.
4. **Expectations:** year 1 is mostly about passing Combines. The median payout for the year is $2,450, and there is a
   29% chance fees exceed payouts. The stream grows once 3 to 5 XFAs are running. In the central case the personal
   account holds about $22k after 3 years and starts trading in the third year. If the live edge is half the backtest,
   the whole plan is roughly 4 to 5 times slower.

## 1. The three configurations

| | Topstep Combine (`topstep_eval.json`) | Topstep Express Funded (`topstep_xfa.json`) | Personal IBKR (`personal_ibkr.json`) |
|---|---|---|---|
| Instrument / size | MNQ, 3 contracts | MNQ, 1 contract | MNQ, 1 contract per $26,000 (cap 1 until approved) |
| Daily stops | No new entries after +$1,350 on the day; $1,000 DLL (flatten) | $1,000 DLL (flatten) | $1,000 per contract (flatten); weekly $2,500 |
| Loss-streak rule | Drop to 1 MNQ after 2 losing days, restore after a winning day | none | -15% from peak: one contract less; -25%: halt and manual review |
| Account limits | $3,000 target, $2,000 trailing MLL, 55% consistency, 2 days min | $2,000 MLL, locks at $0 after first payout | Size against IBKR **overnight** margin |
| Payouts | none | Standard path, as soon as eligible, keep $2,500 cushion, $4,000 cap, 90% split | none |
| Enabled | **false** | **false** | **false** (two locks, section 5) |

The Combine and XFA settings mirror the "Get the bot ready for Topstep 50K" thread (`qt/topstep/config/topstep_bot.json`
on its branch). If its file changes, its values win and this model should be rerun.

## 2. Minimum safe starting capital per instrument

The margins come from IBKR's official US-resident futures margin page (risk-based, stored copy dated 2026-10-26, read
today). IBKR's intraday margin window for index futures ends at 15:45 ET, and the champion can hold until 15:59 ET, so
the binding number is the **overnight** initial margin.

Drawdowns come from a 3-year block bootstrap of the champion's 2017-2026 daily P&L **with the edge cut in half**,
because live results are usually worse than a backtest. The **Minimum** column is margin plus the 99th-percentile
drawdown. The **Safe** column is the larger of Minimum and the 95th-percentile drawdown divided by 30%, so a very bad
stretch costs at most about 30% of the account.

| Instrument | IBKR initial margin (overnight / intraday) | 95th / 99th pct 3-yr drawdown (half edge) | Minimum | **Safe** | Usable? |
|---|---|---|---|---|---|
| **MNQ** (1 contract) | $6,406 / $4,484 | $7,607 / $9,440 | $15,800 | **$25,400 (config $26,000)** | **Yes, the recommended instrument** |
| NQ (1 contract = 10 MNQ) | $64,058 / $44,841 | $76,068 / $94,395 | $158,500 | $253,600 | Yes, but only from about $250k |
| QQQ shares (82 shares = 1 MNQ of P&L), cash account | full price, about $54,000 | same as MNQ | $54,000 | $108,000 | Not efficient: no leverage, sales settle next day, and $0.35-$1 per-order minimums eat small sizes |
| MES / ES / MYM / M2K | $3,447 / $34,469 / $1,765 / $1,246 overnight | n/a | n/a | n/a | **No**: the champion only works on Nasdaq |

At 1 MNQ the backtest averaged $7,344 a year (half edge: $3,672). On $26,000 that is about 28% a year, or 14% at half
edge, with a worst historical drawdown of $5,058. Futures are not subject to the pattern-day-trader rule. FINRA has
replaced the $25k day-trading minimum for margin accounts (Notice 26-10, effective 2026-06-04, firms may phase in until
2027-10-20); IBKR's date for this is not verified.

## 3. Payout stream (trader's 90% share, cumulative, before tax)

Ladder from one Combine to at most 5 XFAs. There are 2,000 five-year paths per row. This code reproduces the existing
five-account lifecycle engine (`qt/masterbot/rapid_eval.lifecycle`) to the cent in a unit test.

| Scenario | Year 1 median (10th-90th) | Year 3 median | Year 5 median (10th-90th) | Fees, 5 yrs | Chance payouts < fees after 1 / 3 / 5 yrs | XFAs running at year 5 |
|---|---|---|---|---|---|---|
| Backtest edge, 2017-2026 days | $2,450 ($0-$7.7k) | $38,800 | $100,300 ($49.6k-$152k) | $4,200 | 29% / 2% / 0% | 4.7 |
| Backtest edge, 2023-2026 days only | $1,790 | $27,500 | $82,800 ($35.6k-$130k) | $4,000 | 33% / 2% / 0% | 4.7 |
| Real history, 59 start months 2017-2021 | $2,730 | $48,200 | $110,300 | $2,600 | 17% / 0% / 0% | 4.9 |
| **Half edge (stress), 2017-2026** | $200 | $6,200 | $20,100 ($3.7k-$64.9k) | $7,000 | 61% / 30% / 19% | 3.0 |
| Half edge, 2023-2026 days only | $0 | $4,000 | $10,300 | $6,400 | 72% / 40% / 31% | 2.5 |

Kelvin's own money at risk is small: 90% of paths never need more than $1,122 of fees beyond payouts ($3,599 at half
edge).

## 4. Reinvesting 25 / 50 / 75 / 100% of after-tax payouts

Central case: backtest edge, 2017-2026 days, payout tax 35%. Topstep fees are deducted before tax. Personal-account
gains are taxed at 23% yearly. Nothing trades live before month 3 or below $26,000. The figures are medians with
10th-90th percentiles.

| Policy | IBKR account after 3 yrs | After 5 yrs | Trading live by yr 3 / yr 5 | Kelvin keeps after tax (5 yrs) | Max drawdown, 90th pct |
|---|---|---|---|---|---|
| 25% | $5,400 | $15,400 ($6.7k-$23.7k) | 0% / 5% | $47,600 | n/a |
| 50% | $10,800 | $32,600 ($13.5k-$60.2k) | 7% / 63% | $32,300 | 8% |
| 75% | $16,300 | $52,800 ($20.2k-$97.7k) | 25% / 84% | $16,900 | 9% |
| 100% | $21,700 | $73,700 ($27.5k-$136k) | 41% / 91% | $1,600 | 10% |
| **100% until $26k, then 50%** | $21,700 | $53,100 ($26.9k-$89.7k) | **41% / 91%** | **$19,700** | 10% |

- **Half-edge stress, same policies:** the 5-year median ranges from $2,200 (25%) to $8,700 (100%). Only 22% of paths
  reach $26,000 and trade at all, even at 100%. No path was halted.
- **Recent days only (2023-2026), 100% until $26k then 50%:** $44,200 after 5 years, with 84% of paths trading live.
- **Tax sensitivity at 100%, year 5:** 25% tax gives $86,400 with 93% trading; 35% gives $73,700 with 91%; 45% gives
  $61,000 with 87%.
- Until it can trade, most of the personal account's balance is deposits. Its own trading adds about $12k to $16k by
  year 5 in the central case.

## 5. Gates before any personal live trade (`qt/capital/gate.py`)

All of these must be true:

- `live_execution_enabled` is true and Kelvin's name, date and maximum contracts are written in `personal_ibkr.json`.
- 60 or more forward paper trades over 63 or more sessions, inside the backtest's expected band.
- Genuine market data check: real IBKR MNQ bars agree with the QQQ-proxy trades on at least 95% of directions.
- Risk tests and paper drills pass: kill switch, daily stop, flatten by 15:59 and margin refusal.
- The account holds at least $26,000.
- **Second lock:** the IBKR adapter in this build refuses every non-paper account and the live ports. Turning it on is
  a reviewed code change, not a setting.

Today `python -m qt.capital.gate` reports **DISABLED**, with 9 of 10 checks failing.

## 6. What Kelvin does, step by step

Nothing is needed today. When the Topstep plan is running:

1. **When the bot shows an XFA as payout-ready:** request the payout in the Topstep dashboard. The model assumes you
   request as soon as an account is eligible.
2. **When a payout lands:** move 35% (or your own tax estimate) into a separate savings account for taxes. Payouts
   are contractor income, so ask a tax professional about quarterly estimated payments.
3. **Send the reinvestment share to IBKR:** in IBKR Client Portal, open Transfer & Pay, then Transfer Funds, then
   Deposit, and choose a bank transfer. Under the recommended policy, send everything left after tax until the account
   holds $26,000, then half.
4. **Before the account reaches $26,000:** in IBKR Client Portal, check that the live account has US futures trading
   permission (Settings, then Trading Permissions). Keep the paper account DUR417331 running the forward test.
5. **When the account holds $26,000 and the gates pass:** I'll send you one decision card. Going live needs your
   written authorization and a reviewed code change, and starts at 1 MNQ.

## Caveats (read these)

- **Topstep Live call-up:** Topstep can move a consistent trader to a Live Funded account. All XFAs then close, you
  cannot decline, and the API cannot trade Live. That ends the automated payout stream. The model ignores call-ups, so
  read years 3 to 5 as "if no call-up".
- The P&L is a QQQ 1-minute proxy of MNQ at today's contract value. The real MNQ check agreed on 47 of 49 trades. The
  2017-2026 data was examined during development, so only forward results are unseen.
- Tax rates are assumptions, not tax advice. All of them can be changed in `growth_model.json` and
  `personal_ibkr.json`.
- IBKR margins change daily. Re-check on the official page before going live.

Sources: [IBKR futures margin, US residents](https://ndcdyn.interactivebrokers.com/en/trading/margin-futures-fops.php?hm=us&ex=us&rgt=0&rsk=1&pm=0&rst=101004110808&relp=25377),
[IBKR futures intraday margin](https://www.interactivebrokers.com/en/trading/marginRequirements/marginFuturesIntradayCA.php),
[IBKR futures commissions](https://www.interactivebrokers.com/en/pricing/commissions-futures.php),
[IBKR stock commissions](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php),
[FINRA Regulatory Notice 26-10](https://www.finra.org/rules-guidance/notices/26-10). Topstep rules were re-read
2026-12-06 (`qt/core/config/firms/topstep.json`).

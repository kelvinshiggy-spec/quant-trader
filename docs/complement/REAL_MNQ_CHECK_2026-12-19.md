# Real MNQ check: Dec 19

Noise re-run on real MNQ futures prices from TopstepX (read-only download, approved Dec 18), compared trade by trade with the QQQ backtest, then the Combine odds redone from today's balance. Nothing in the Combine bot changed.

## Answer in short

* **Noise works the same way on real MNQ.** It produced the same trades on the same days, and the result over 8 weeks was positive: 39 trades, +$3,547 at 1 MNQ, about $91 per trade.
* **Real results came in about $12 per trade below the QQQ backtest**, but that gap is within noise. The 90% range runs from about -$46 to +$19 per trade, and the trades on the same day at the same minute differ by a median of only -$4.
* **From today's balance at 1 MNQ:**
  * With the central real-MNQ estimate of -$12 per trade, the odds are about 46% pass, 33% fail and 21% stall (2023-26 history). Over 2017-22 history they are 61% pass and 36% fail.
  * With backtest costs they are 67% / 23% / 10%.
  * The median time to pass is about 4 to 6 months.
* **Still no sizing or risk rule beats plain 1 MNQ** under either cost assumption, so the recommendation is no change.
* **A full real-futures revalidation of 2016-26 is not possible for free.** TopstepX only keeps about 2 months of history, and older contracts returned nothing. To keep the evidence growing, the read-only download should be repeated each Saturday and the new bars kept.

## What was downloaded and its quality

| Source | Coverage | Sessions | Notes |
|---|---|---|---|
| TopstepX 1-min (today) | Oct 20 - Dec 18 | 44 | 41 complete; Oct 20 partial (download start), Nov 26-27 holiday short days |
| TopstepX 1-min (Dec 6 pull) | Oct 7 - Dec 4 | 43 | identical trades on the overlapping days |
| Yahoo 1-min / 5-min | Nov 20 / Oct 21 - Dec 18 | 20 / 41 | cross-check only; Yahoo switches contract mid-session on Dec 14 |

* Older contracts (Sep and Jun 2026) returned 0 bars without an error, so TopstepX serves roughly the last 2 months only.
* There are no duplicate bars or impossible prices. Nine one-minute jumps of more than 1% all fall outside trading hours (evening reopen, pre-market, after the close), so none affects a Noise signal.
* **Contract roll on Dec 11 (Dec to Mar contract):** the March contract trades about 282 points higher. The backtest does not adjust for that, so Dec 11 (and the volatility estimate for some days after it) mixes two contracts. Dec 11 is therefore left out of the gap estimate. The live bot trades the March contract directly, so it is not affected.

## Real MNQ vs QQQ backtest, same sessions (Oct 27 - Dec 18)

| | Trades | Profit at 1 MNQ | Per trade |
|---|---|---|---|
| Real MNQ (TopstepX) | 39 | +$3,547 | +$91 |
| QQQ backtest | 39 | +$3,998 | +$103 |
| Gap, excluding the Dec 11 roll day | 38 | -$564 | -$15 (90% range -$46 to +$19) |

* 36 of 39 trades had the same day, entry minute and direction.
* Most matched trades differ by under $25. The gap comes from a few exits that happened at different times, in both directions: Dec 4 -$266, Nov 9 -$242, Dec 16 -$239 (real only), but Nov 5 +$525 and Dec 10 +$159.
* Two days (Nov 5 and Nov 20) made $3,852 of the $3,547 total. Eight weeks is too short to judge the edge on its own.

## Combine odds from today's balance ($50,018.02, loss limit $48,018.02, best day $829.76, 4 days)

All rows are at 1 MNQ, with no change to the strategy.

| Cost assumption | History | Pass | Fail | Stall | Median days | Pass within 10/20/40/60 | Fees |
|---|---|---|---|---|---|---|---|
| Backtest | 2023-26 | 67% | 23% | 10% | 89 | 0 / 0 / 1 / 16% | $332 |
| Backtest | 2017-22 | 89% | 9% | 2% | 96 | 1 / 5 / 15 / 25% | $292 |
| Real estimate (-$12/trade) | 2023-26 | 46% | 33% | 21% | 122 | 0 / 0 / 0 / 1% | $432 |
| Real estimate (-$12/trade) | 2017-22 | 61% | 36% | 3% | 94 | 1 / 4 / 13 / 19% | $314 |

* Trades per week: about 4.6. Median worst drawdown along the way: about $1,500 to $2,100.
* Fees are $49 per month for the Combine plus $14.50 per month for the API, until the attempt ends.
* The Topstep rules modelled are the current ones: $3,000 target, $2,000 trailing loss limit (end of day, locks at the start balance), $1,000 daily limit, 55% consistency, 2 days minimum. Costs are $1.24 round-trip fees plus half a tick of spread per side, and a full tick extra on stops.

## Sizing and risk rules on the real-MNQ estimate

* All 10 pre-registered rules were re-run with the -$12 per trade estimate. None qualifies in both periods.
* Bigger or adaptive size passes faster in some cases but fails more often. For example, risking 33% of the room gives a median of 73 days to pass but a 59% chance of failing in 2023-26.
* The safety checks cut failures to 0-13% but leave 43-73% of accounts stalled.

## Other research

* The Asia/London/New York data download on the Mac is slow (Dukascopy limits). Gold is done, with 2018 to be retried. The Dow is in progress, with 2019-2021 to be retried. The Nasdaq has not started. It should finish around Monday night, running at the lowest priority and never touching the bot.
* Forward count: 5 Combine trades so far. The preliminary review comes at 20.

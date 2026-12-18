# Weekly research report: Dec 14-18 (final)

Complementary strategies, a real-MNQ check, Combine odds from today's balance, and sizing and risk rules. Research only: nothing here changed the Combine bot.

## Actionable findings

* **The Combine is up slightly for the week.** Friday made +$303.26. Balance is $50,018.02, the loss limit is now $48,018.02, the target is $2,981.98 away, and there are 4 trading days.
* **The biggest risk to the plan is that the real MNQ edge looks smaller than the QQQ backtest.** Two overlapping real-MNQ checks from Oct to Dec cover 31 and 49 trades. In both, the QQQ stand-in overstated profit by about $10 to $19 per trade, while trades lined up almost every time.
* With a $10 haircut, the 1 MNQ pass odds from today fall from about 67% to 53%. With $19 they fall to about 22%. Measuring this gap properly is the top research priority.
* **No sizing or risk rule beats plain 1 MNQ.** Ten rules were pre-registered and tested from today's balance: bigger size with a cushion, size by stop distance, two safety checks, stopping after a loss, and combinations. None was better in both test periods.
* Rules that pass faster also fail more often. The safety checks cut failures but leave between about 1 in 5 and 3 in 4 accounts stalled.
* **There is still no validated way to trade more often.** Noise is the only strategy that works in both periods. The month-end and range-fade ideas stay in shadow.
* **Recommendation:** keep 1 MNQ Noise unchanged, and approve one read-only step. The bot's own Topstep data connection would download as much real MNQ 1-minute history as TopstepX provides, with no orders and saving only to the research folder. It is the only $0 way to replace the QQQ stand-in with real futures over a longer period.

## Actual Combine this week (bot files, reconciled)

| Day | Contracts | Result | Note |
|---|---|---|---|
| Mon Dec 14 | 3 MNQ | -$1,009.32 | 2 losing trades; the 2nd was closed by Topstep's $1,000 daily loss limit |
| Tue Dec 15 | 1 MNQ | $0 | no signal |
| Wed Dec 16 | 1 MNQ | -$105.74 | 15:30 ET long; the QQQ stand-in gave no signal |
| Thu Dec 17 | 1 MNQ | +$829.76 | filled 13 points better than the signal |
| Fri Dec 18 | 1 MNQ | +$303.26 | 11:30 ET long, exit 15:59 ET, fees $1.24 |
| **Week** | | **+$18.02** | Friday's balance reconciles to within $0.02 |

* There were no errors and no P&L corrections, only two internet blips outside trading hours.
* Forward count: 5 Combine trades of the 20 needed for the preliminary review. Even 20 trades will not prove profitability.

## Real MNQ vs the QQQ stand-in

| Check | Trades | Real MNQ | QQQ stand-in | Gap per trade | Agreement |
|---|---|---|---|---|---|
| Oct 7 - Dec 4, TopstepX 1-min | 31 | +$2,027 | +$2,613 | -$19 | first direction 100% |
| Oct - Dec 4, Yahoo 1/5-min | 49 | +$3,559 | +$4,069 | -$10 | win/loss 96% |

* Real MNQ Noise made money in both checks: on the 31 trades, profit factor 1.47 and 48% wins. Two big days (Nov 5 and Nov 20) carried it, and the other 16 days lost about $1,826.
* Two months cannot revalidate 2016-22 and 2023-26. Long MNQ history is not available for free. Dukascopy (downloading on your Mac now) is Nasdaq index CFD data: it trades closer to futures hours than QQQ, but it is still not futures.

## Combine odds from today's balance: 1 MNQ, by cost assumption

Every historical start date is replayed from today's state: $50,018.02, loss limit $48,018.02, best day $829.76, 4 trading days. Stall means neither passed nor failed within 250 trading days. Fees are $49 for the Combine plus $14.50 for the API per month, until the attempt ends.

| System | Pass | Fail | Stall | Median days | Pass in 10/20/40/60 days | Fees |
|---|---|---|---|---|---|---|
| Backtest costs, 2023-26 | 67% | 23% | 10% | 89 | 0 / 0 / 1 / 16% | $332 |
| Backtest costs, 2017-22 | 89% | 9% | 2% | 96 | 1 / 5 / 15 / 25% | $292 |
| Real-MNQ gap $10, 2023-26 | 53% | 32% | 15% | 118 | 0 / 0 / 0 / 3% | $411 |
| Real-MNQ gap $10, 2017-22 | 63% | 34% | 2% | 92 | 1 / 4 / 13 / 20% | $311 |
| Real-MNQ gap $19, 2023-26 | 22% | 49% | 29% | 132 | 0 / 0 / 0 / 0% | $453 |
| Real-MNQ gap $19, 2017-22 | 49% | 47% | 4% | 94 | 1 / 4 / 12 / 17% | $306 |

* The bot takes about 4.5 trades a week. The typical worst drawdown along the way is about $1,500. The 90th percentile is about $2,100 to $4,200, counting give-back after new highs.
* At 1 MNQ a pass takes months in every scenario: about 4 to 6 months at the median.
* These odds use only start dates with a full year of data after them. That is slightly lower than the 71% in Thursday's preview, which used a less strict sample.

## Sizing and risk rules vs 1 MNQ (backtest costs)

The rules were pre-registered in PROTOCOL_PHASE3.md. To qualify, a rule had to beat 1 MNQ in BOTH periods in one of two ways:
* pass at least 3 points more often without failing more than 2 points more often, or
* pass 20% faster without a lower pass rate.

In addition, its stall rate could be no more than 5 points worse, and a bootstrap interval had to show the gain is not chance.

| Candidate | 2023-26 pass / fail / stall | Median days | Pass within 60 | 2017-22 pass / fail | Verdict |
|---|---|---|---|---|---|
| 1 MNQ (now) | 67 / 23 / 10% | 89 | 16% | 89 / 9% | baseline |
| Never reach the loss limit | 64 / 1 / 35% | 84 | 16% | 77 / 4% | REJECT (stalls) |
| Never below $48,400 | 65 / 13 / 22% | 86 | 16% | 86 / 6% | REJECT |
| 2 MNQ if room >= $2.5k | 64 / 23 / 13% | 90 | 19% | 70 / 27% | REJECT |
| 2 MNQ if room >= $3k | 65 / 23 / 11% | 93 | 13% | 86 / 11% | REJECT |
| Risk 25% of room (1-3) | 67 / 29 / 4% | 71 | 24% | 84 / 13% | REJECT (more fails) |
| Risk 33% of room (1-3) | 67 / 31 / 1% | 63 | 32% | 82 / 15% | REJECT (more fails) |
| 2 MNQ if stop < $300 | 47 / 46 / 7% | 46 | 35% | 81 / 19% | REJECT |
| Stop after a loss | 58 / 32 / 10% | 98 | 9% | 67 / 26% | REJECT |
| Risk 25% + loss-limit check | 64 / 1 / 35% | 71 | 24% | 77 / 5% | REJECT (stalls) |
| 2 MNQ small stop + stop after loss | 46 / 53 / 1% | 49 | 33% | 71 / 29% | REJECT |

* The verdict is the same with the $10 and $19 real-MNQ haircuts: nothing qualifies. Bigger size only trades failure risk for speed.
* More frequent Noise checks were tested on Dec 13 and lost money, so they were not tested again.

## Shadow test and other markets

* Mon-Thu shadow results, per $438 risk unit: MNQ Noise +$336, MNQ ORB +$666, MYM Noise +$1,628, MGC Noise -$5. Friday's shadow will be added when the free data feed posts it. One week is a log, not evidence.
* Verdicts are unchanged:
  * MNQ Noise stays ACTIVE.
  * ORB, turn-of-month and the MNQ range fade stay in SHADOW.
  * The multi-market scanner and every MGC/MYM/MES/M2K/MCL/M6E/SIL/MBT strategy stay REJECTED.
* Nothing is ELIGIBLE FOR APPROVAL.

## Mac research status

* It runs on your Mac in ~/Downloads/qt-research only, at the lowest priority, and never touches the bots. It is downloading 10 years of 24-hour prices for gold, the Dow, the Nasdaq, the S&P, oil and the euro from Dukascopy for the Asia/London/New York tests.
* The source is slow, about 15 seconds per day-file, so the download takes about 2 days (until around Sunday afternoon). The analysis runs after that.
* It may still be running at low priority at Monday's open. If it is stopped, finished years are kept. Keep the Mac on the charger.

## Next week

* With your OK, download the read-only real-MNQ history and re-run every number above on real futures.
* Asia/London/New York results from the Mac when the download finishes.
* Keep logging the Combine and the shadow candidates, with a preliminary review at 20 Combine trades.

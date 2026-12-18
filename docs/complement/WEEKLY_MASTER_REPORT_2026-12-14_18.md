# Weekly research report: Dec 14-18

Complementary strategies, shadow tests and Combine odds. Written Fri Dec 18, 12:30 PM PT, before Friday's close. Friday's Combine result will be added once the bot sends it. Research only: nothing here changed the Combine bot.

## Bottom line

* **Nothing is eligible for approval.** MNQ Noise is still the only strategy that passes both test periods (2016-22 and 2023-26). It stays the only active strategy.
* **No validated way to trade more often yet.** The best extra ideas (month-end index trades, a Nasdaq range fade) worked in 2023-26 but not in 2016-22. They would add about 1 to 1.5 trades a week. They stay in shadow.
* **The Combine is alive.** It is down $285 for the week through Thursday: balance $49,714.74, $1,714.74 above the loss limit, 3 trading days.
* **From here at 1 MNQ:** about 71% pass and 20% fail, but the median time to pass is about 94 trading days (roughly 4 to 5 months).
* **Real fills look fine.** Thursday's entry filled 13 points better than the signal price. Monday's extra loss came from Topstep's $1,000 daily loss limit closing the second trade early, not from slippage. The real concern is that the QQQ stand-in does not always match real MNQ: on Wednesday the bot correctly traded a real MNQ signal that QQQ never gave. Next week's comparisons will use real MNQ prices.

## Actual Combine this week

| Day | Contracts | Real result | Shadow model (QQQ proxy) | Note |
|---|---|---|---|---|
| Mon Dec 14 | 3 MNQ | -$1,009.32 | 2 trades, -$285 per MNQ (x3 = -$854) | 2nd trade closed by Topstep's $1,000 daily loss limit |
| Tue Dec 15 | 1 MNQ | $0 | no Noise trade | match |
| Wed Dec 16 | 1 MNQ | -$105.74 | no Noise trade | real MNQ signalled at 15:30 ET, QQQ did not |
| Thu Dec 17 | 1 MNQ | +$829.76 | +$853 per MNQ | filled 13 pts better than signal; gap is QQQ vs MNQ |
| Fri Dec 18 | 1 MNQ | pending | pending | added after the close |
| **Week to Thu** | | **-$285.30** | | |

* Balance before Friday: $49,714.74. Target $53,000 (needs $3,285.26). Loss limit $48,000 (room $1,714.74). Trading days: 3 (minimum met).
* No bot errors on the trading days. Wednesday and Thursday were read from the Mac files afterwards, because monitoring was paused by usage limits. The Mac also slept overnight twice, so keep it plugged in with the lid open.

## Combine odds from today's balance (1 MNQ)

Replay of every historical start date from the current state: $49,714.74, best day $829.76, 3 trading days. Same trade stream and breach model as the original plan. "Stuck" means neither passed nor failed after 250 trading days (the safety check skips almost every signal once the room is small).

| System | Pass | Fail | Stuck | Median days to pass | Pass within 40 days | Trades skipped |
|---|---|---|---|---|---|---|
| No safety check, 2023-26 | 71% | 20% | 9% | 94 | 2% | 0% |
| No safety check, 2017-22 | 84% | 13% | 3% | 106 | 13% | 0% |
| Never reach $48,000, 2023-26 | 69% | 1% | 30% | 95 | 2% | 38% |
| Never reach $48,000, 2017-22 | 74% | 6% | 20% | 106 | 11% | 29% |
| Never below $48,400, 2023-26 | 68% | 7% | 25% | 92 | 2% | 34% |
| Never below $48,400, 2017-22 | 78% | 6% | 16% | 102 | 13% | 25% |

* Compared with Thursday morning (balance $48,990), Thursday's win moved the no-check pass odds from 57% to 71% and the fail odds from 33% to 20%.
* At 1 MNQ the account needs about 26 weeks of average results to make $3,285. Passing within 20 trading days is close to 0% in every version. The Combine fee keeps running meanwhile.
* The safety-check choice is open in the bot thread. Both checks cut failures sharply, but they leave about 1 in 4 accounts stalled.

## Funded stage and payouts (unchanged)

* The current funded plan (1 MNQ, keep a $2,500 cushion, no daily stop) is still the best tested. In 2023-26: 83% still alive after 120 days, 78% get at least one payout, and the average paid out is $2,822 over 250 days.
* With five copied accounts, 8.5% of two-year paths see 2 or more accounts breached within the same 10 days, because they all take the same trades.
* Income odds from the first report still stand. In a steady second year: about 68% chance of $1k a month, 34% of $2.5k, 4% of $5k, and about 0% of $10k (pre-tax, five copied accounts).

## Shadow test: Mon-Thu, priority markets

Every opportunity was logged, including days when Noise did not trade. Profit is per risk unit ($438 of risk, about 1 MNQ Noise trade). Four days prove nothing on their own; this is a log, not evidence.

| Candidate | Trades | Result per unit | Trades on Noise-quiet days |
|---|---|---|---|
| MNQ Noise (active) | 3 | +$336 | 0 |
| MNQ ORB (shadow) | 1 | +$666 | 0 |
| MNQ late breakout | 2 | +$531 | 2 |
| MNQ gap fade 5m | 1 | +$671 | 1 |
| MNQ range fade 120m | 2 | +$54 | 2 |
| MYM Noise | 6 | +$1,628 | 2 |
| MYM range fade 60m | 2 | -$888 | 1 |
| MGC Noise | 6 | -$5 | 3 |
| MGC ORB | 3 | +$1,074 | 1 |
| MGC range fade 60m | 3 | -$1,347 | 2 |

* MYM Noise had a good week (+$1,628 per unit). Over 2016-26 it is about zero per trade, so one good week does not change its verdict.
* The shadow log is recomputable at any time and is stored with the report files (shadow/ledger.csv).

## Searching for more trades per week

All 153 pre-registered tests, ranked by 2023-26 strength. To qualify, a candidate has to work in 2016-22 first (selection period) and then again in 2023-26.

| Candidate | Trades / week | 2016-22 t-stat | 2023-26 t-stat | 2023-26 $ per unit | Verdict |
|---|---|---|---|---|---|
| MNQ Noise | 4.7 | 3.98 | 3.06 | +$27 | ACTIVE |
| MES turn of month | 1.0 | 0.63 | 2.46 | +$59 | SHADOW |
| MNQ turn of month | 1.0 | 0.82 | 2.30 | +$55 | SHADOW |
| MYM turn of month | 1.0 | 0.23 | 1.79 | +$42 | SHADOW |
| M2K gap fade 5m | 1.3 | -0.27 | 1.76 | +$44 | REJECT |
| MGC ORB | 2.1 | -1.15 | 1.71 | +$59 | REJECT |
| MNQ range fade 120m | 1.6 | 0.69 | 1.56 | +$38 | SHADOW |
| MNQ ORB | 2.2 | 3.66 | 0.82 | +$26 | SHADOW |
| MES Noise | 5.1 | 2.37 | 0.77 | +$7 | REJECT |
| MGC Noise | 4.7 | -1.15 | 0.79 | +$7 | REJECT |

* A t-stat around 2 or more is needed to trust a result. Only Noise clears it in both periods.
* More frequent Noise checks were tested on Dec 13 and lost money, so 12 decision checks a day stays as designed.
* Scanning MNQ, MGC and MYM and taking only the strongest setup lowered the Combine pass rate (29% vs 52% for MNQ alone at equal risk).

## Verdicts

| Candidate | Verdict | Why |
|---|---|---|
| MNQ Noise | ACTIVE (unchanged) | Passes both periods and beats random entries |
| MNQ ORB | SHADOW TEST | Passed 2016-22, failed 2023-26 |
| Turn of month (MNQ, MES, MYM) | SHADOW TEST | Strong in 2023-26 only; may be a recent pattern |
| MNQ range fade 120m | SHADOW TEST | 2023-26 only, weak |
| Asia/London sessions, real futures | CONTINUE RESEARCH | Not run yet: needs the Mac online and your go-ahead message |
| MNQ+MGC+MYM scanner | REJECT | Lower pass rate than MNQ alone |
| MGC, MYM, MES, M2K, MCL, M6E, SIL, MBT strategies | REJECT | Nothing passes both periods |
| MGC NR7 | REJECT | Failed the multiple-testing check; about $7 per trade in 2023-26 |
| Pre-open drift, late breakout | REJECT | No edge after costs |
| 2 MNQ / step-sizing Combine plans | NOT PROPOSED | None reached 65% pass with a similar timeline; you chose 1 MNQ |

* **ELIGIBLE FOR APPROVAL: none.**

## Next week

* Compare every Combine trade with the model on real MNQ prices from the bot instead of the QQQ stand-in. The Wednesday mismatch is the priority.
* Note for the odds: at 3 MNQ on Monday, two losing trades hit the $1,000 daily loss limit in one day. At 1 MNQ that would take a much larger move.
* Keep shadow-logging every candidate above, including on Noise-quiet days.
* Run the real-futures and Asia/London tests on the Mac when it's online and you send "start the Mac research".
* Make sure the bot's Topstep rule check is renewed before Monday. Its rule file was dated Dec 6 and blocks new entries after Dec 20 unless it is re-verified (the bot thread owns this).

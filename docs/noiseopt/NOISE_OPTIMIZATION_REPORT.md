# Noise optimization, last week's review and this week's outlook (Dec 13 2026)

**Bottom line.** None of the changes improved both how fast the Combine passes and how often the account survives. Changes that raise the pass rate do it by trading smaller, which makes passing much slower. Changes that make passing faster also raise the failure rate. The original Noise champion therefore stays as it is. It trades the 50K Combine from Monday under the pre-registered plan: 3 MNQ, dropping to 1 MNQ after 2 losing days or within $1,000 of the target, a profit lock at +$1,350, and a daily loss cap of −$950. The execution bugs that stopped the bot last week are fixed and were rehearsed on last week's real prices.

## 1. Five-way comparison (Topstep 50K Combine, 2023–Nov 2026 out-of-sample, every possible start day)

Changes were chosen on 2016–2022 only, then judged on 2023–2026 and on yearly walk-forward tests. The test plan was written down and committed before any results existed (qt/noiseopt/PROTOCOL.md).

| Config | Pass within 2 / 5 / 10 / 20 days | Fail within 5 / 10 / 20 days | Eventual pass / fail | Median days to pass | Max drawdown (1 MNQ) | Funded account alive after 120 days |
|---|---|---|---|---|---|---|
| 1 Original Noise | 0.1% / 1.2% / 5.5% / 17.9% | 4.6% / 13.0% / 28.3% | **51.7%** / 38.2% | 27 | $-3,717 | 98.2% |
| 2 Optimized Noise (all picks stacked) | 0.0% / 0.0% / 0.0% / 0.0% | 0.0% / 0.0% / 0.0% | **76.0%** / 7.5% | 112 | $-3,777 | 92.9% |
| 3 Noise + dynamic sizing | 0.0% / 0.0% / 0.0% / 0.3% | 0.0% / 0.0% / 0.0% | **78.8%** / 2.2% | 81 | $-3,717 | 98.2% |
| 4 Noise + regime filter | 0.0% / 0.5% / 2.7% / 11.4% | 1.7% / 4.8% / 12.9% | **54.6%** / 31.1% | 38 | $-3,816 | 93.5% |
| 5 Noise + entry/exit changes | 0.1% / 1.4% / 5.4% / 17.0% | 4.7% / 12.7% / 26.8% | **50.0%** / 38.3% | 27 | $-3,376 | 91.8% |

A strategy with zero edge passes 25% of the time under the same rules, so Original Noise is about 27 points better than a coin flip. The 95% interval for its eventual pass rate is 42–61%.

**How to read it.**
- **Rows 2 and 3 (smaller size).** These pass more often only because they trade 1 MNQ. At that size a $3,000 target takes 80 to 110 trading days, which is 4 to 5 months of Combine fees. That gives up the speed you asked for.
- **Row 4 (regime filter).** Skipping small-gap days cuts early failures but also cuts early passes. On the 2023–2026 test the filtered strategy made less money than the original (difference not significant), so it is not validated.
- **Row 5 (entry/exit).** Taking half profit at +1R did nothing: pass 50.0% vs 51.7%.
- **Walk-forward (re-choosing the best change every year).** Entry/exit −0.08 $/day (t −0.05); checking every 15/20 min instead of 30, −2.32 (t −1.2); regime filters −2.00 (t −1.77). After correcting for the number of tests, no change came close to significance (Holm p = 1.0).
- **Two traps found and rejected.** "Trade only with the trend" scored 64.6% pass on 2023–26 but was much worse on 2016–22 (Sharpe 0.73). "Skip the day after a volatility spike" showed the same pattern. Both look great on recent data only.

**The pass-rate dial is contract size, not the strategy.** On the same 2023–2026 data:

| Size | Eventual pass | Pass within 20 days | Fail within 20 days | Median days |
|---|---|---|---|---|
| 3 MNQ plan (live config) | 51.7% | 17.9% | 28.3% | 27 |
| 2 MNQ | 64.1% | 11.0% | 10.7% | about 45 |
| 1 MNQ | 78.8% | 0.3% | 0% | 81 |

If you would rather trade speed for safety, 2 MNQ is the middle ground. It is one line in the settings, and I will only change it if you ask.

## 2. What Noise's best and worst trades look like (2023–2026)

- **By exit.** Trades held to the close or to the target made +$85.5k. Trades closed early on the opposite signal lost −$45.3k, and stopped trades lost −$14.8k. The edge comes from letting winners run, and every attempt to cut losers earlier gave that back.
- **By hour.** The 10–11 AM ET entries carry the edge (+$10.1k). 2 PM ET entries are flat (−$441). Removing them did not survive walk-forward, so they stay.
- **By weekday and direction.** Mondays are near zero (+$559 over 140 trades). Longs and shorts earn the same. Neither is a usable filter: Mondays were positive on 2016–22.
- **Missed entries.** Entries the VWAP filter blocked would have lost (−$1,980), so the filter is doing its job. Checking between the 30-minute marks adds trades with weaker expectancy (+$0.033R), and it failed walk-forward.

## 3. Last week (Dec 7–11): what happened and what is fixed

- **Strategy.** The Noise signal took 4 trades and made +$620 per MNQ on the shadow book. The rehearsal of the fixed bot on real prices got the same 4 trades, +$652 at 1 MNQ.
- **Topstep Practice.** It made 1 trade (−$45.72 incl. the self-test). The Dec 9 exit hit the broker bracket but the bot never recorded it. The bot then believed it was still long and refused 6 signals on Dec 10. Those refusals counted toward the daily limit, so it suspended itself, and it missed Dec 10 (+$553) and Dec 11 (+$170). **Fixed:** the bot re-syncs with TopstepX when the account is flat, refused signals no longer count, and brackets are found again after a restart. All of these are covered by tests and the rehearsal (5/5 scenarios: clean week, Dec 10 replay, restarts every 45 min, refused-signal storm, kill switch).
- **IBKR paper.** A commission-format crash left a long position unprotected. A month mix-up during the contract roll then left a Dec/Mar spread open (about −$1,804 paper). **Fixed:** number handling, per-month positions, and auto-protect. Any leftover spread is closed by the bot at 12:59 PM PT.
- **Lesson.** Every bug was in execution, not strategy. Tests now use the brokers' real data types.

## 4. Outlook for Dec 14–18 (Combine, 3 MNQ plan)

- **History.** Noise trades on about 58% of days, about 4–5 trades a week, and wins 42–44% of trades.
- **Typical week at 1 MNQ:** +$126 average, with a bad week −$480 (1 in 10) and a good week +$660 (1 in 10). At 3 MNQ that is roughly +$380 average, from −$1,400 to +$2,000. The taper and the daily caps trim both ends.
- **Chance of passing this week: about 1%.** Chance of failing this week: about 4.6%. Most likely, the account is somewhere between −$1,400 and +$2,000 on Friday.
- **Days off.** A Tier-1 news window and the contract roll (Dec → Mar, already done by the bot) can block entries around specific times. Topstep's rules were last verified Dec 6. The bot refuses new entries after Dec 20 unless they are re-checked, so I will re-verify them before then.

## 5. GO / NO-GO

- **Strategy changes: NO-GO.** Nothing passed independent validation, so the original config stays. It is preserved byte-for-byte (sha256 24b597a9…).
- **Execution: GO.** The fixes are tested and rehearsed. The bot self-tests on Practice before every start, and every order passes the compliance guards.
- **Paid Combine.** The pre-registered gate asked for 3–5 clean Practice sessions first, and there are 0 on the fixed code. Kelvin decided on Dec 13 to trade the Combine anyway. The main risk is a new live-only issue. If that happens, the bot is far more likely to block itself and miss trades than to lose past its limits, because stops sit at Topstep and every guard fails closed.

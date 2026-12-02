# Validation report and executive verdict (2026-12-02)

## Verdict: PRELIMINARY. NO-GO for live trading.
The best configuration passes a simulated Topstep 150K challenge **about 60% of the time**, against 19–26% for
random trading with the same days, frequency, exits and size. That beats random credibly. It does **not** clear the
gate "statistically credible above 50%": the reconciled 90% interval is **40–75%** (full-length block bootstrap,
1,000 histories; see "Confidence interval reconciliation" below), and its lower end is still under 50%. The prices are
also QQQ standing in for MNQ, because no free MNQ history exists. Live execution stays disabled. The configuration
keeps running as an Alpaca paper forward test.

## Recommended configuration (`FINAL_BOT_CONFIG.json`)
* Strategy: Improved Noise Area (frozen champion) on **MNQ**: noise-band breakout checked every half hour, VWAP-side
  entries, 2-band-width stop, 3-band-width target, flat by the close.
* Firm and account: **Topstep 150K** (Standard path $199/month, $149 activation). Automation: "Yes, with conditions",
  but the prohibited list names "software, AI". **Get written confirmation from Topstep first.**
* Size: **1 MNQ**. A daily swing of about $646 is 14% of the $4,500 max loss. The bot doesn't trade the 50K account
  because 1 MNQ is already 32% of its $2,000 max loss, which is the main reason it failed before.
* Challenge mode: no deadline (Topstep has none). The median pass takes about **107 trading days (5 months)**.
* Funded mode: same size. Withdraw only above a **$4,500 cushion**, because Topstep resets the loss floor to the
  starting balance after every payout.
* Personal mode: 1 MNQ per $25–35k of capital, $1,000 daily stop, expected Sharpe about 1.4.

## Results (2017–2026, challenge started every day, today's volatility, 1 MNQ)
| | Before: original, 50K | Champion, 50K | **After: champion, 150K, cushion** |
|---|---|---|---|
| Trade win rate | 39.8% | 40.8% | 40.8% |
| Profit factor / Sharpe | 1.37 / 1.23 | 1.42 / 1.37 | 1.42 / 1.37 |
| Average day / week (1 MNQ) | $48 / $241 | $54 / $270 | $54 / $270 |
| Max drawdown, 10 years of continuous 1 MNQ | -$14.0k | -$16.5k | -$16.5k |
| Challenge pass (history) | 34% | 38% | **60%** |
| Pass, bootstrap mean (90% interval) | 35% (18–50%) | 36% (18–54%) | **57% (40–75%)**, reconciled |
| Breach / timeout | 65% / 1% | 62% / 0% | 38% / 2% |
| Median days to pass | 28 | 28 | 107 |
| Funded alive at 30/60/90/120/180 days | 40/24/19/14/8% | 38/18/14/14/4% | **93/86/80/76/64%** |
| Payouts per pass (180 days, after 90% split) | $2,335 | $1,972 | $4,336 |
| Fees per attempt | $140 | $145 | $1,117 |
| Net expected value per attempt, after all fees and failed attempts | +$657 | +$607 | **+$1,484** |

## Confidence interval reconciliation (added 2026-12-02, same frozen champion, no re-optimisation)
The first version of this report gave two different 90% intervals for the same configuration: 34–84% (validation
run, seed 7) and 28–80% (before/after table, seed 11). Both runs drew only 200 resampled histories and only 50
challenge starts per history, then took the 5th and 95th percentiles of the 200 pass rates. The 50-start draw adds
about 7 points of binomial noise to every history, and 200 draws make the tails depend on the seed. The two numbers
are the same estimate with different random noise, not a contradiction.

`qt/master/reconcile_ci.py` (output `ci_reconcile.json`) recomputes it with every overlapping start in each history
and 1,000 histories, using both seeds:

| Method | Seed 7 | Seed 11 |
|---|---|---|
| Old: 200 histories x 50 random starts, 1,500 days | 59% (34–84%) | 57% (28–80%) |
| 1,000 histories x all 1,250 starts, 1,500-day histories | 57.5% (31–81%) | 57.5% (33–81%) |
| **1,000 histories x all starts, full 2,700-day histories (canonical)** | **57.4% (40–75%)** | **57.2% (40–73%)** |
| Wilson interval on the 60% history rate, effective N = 2,700 days / 97.6-day mean challenge = 27.7 | 45–74% | |

The full-length version is the standard bootstrap of the observed pass rate, so it is the canonical figure:
**about 57%, 90% interval about 40–75%**. The 1,500-day version is wider because it asks how much a 6-year window can
vary, not how well 10 years pin down the rate. Every method agrees on the decision: the point estimate is above
50% and well above random (19–26%), but the lower bound is below 50%. The gate is unchanged and still not met.

## Evidence
* Matched random entries (same entry times, exits and size, random direction, 10 seeds): 26% pass on average (32%
  at most). Random direction on the same days: 19%, with zero expected value (+$6). The strategy's 60% is about 34
  points better. With about 28 independent challenge windows (2,700 days / 97.6-day mean challenge) that is roughly 2.8 standard errors.
* 2023–26 only: 54% pass, funded 120-day survival 69%, +$828 expected per attempt.
* Costs: 1x 60%, **2x 52%, 3x 43%**.
* Walk-forward (yearly, nested, 17 pre-registered switches: FOMC/CPI/payroll days, volatility regimes, gaps,
  higher-timeframe trend, Nasdaq-vs-S&P strength, breakout strength, time of day, long/short only, break-even,
  trailing, time exit, other stops and targets): Sharpe 1.44 out of sample vs 1.36 for the champion, with the same
  net profit. Nothing qualifies as a credible improvement, so the champion stays.
* Instruments: MES (S&P) Sharpe 0.67 / 0.13 and MGC (gold) -0.82 / 0.40 (2017–22 / 2023–26). Adding either to MNQ
  lowers the Sharpe. MNQ only.
* By year (Sharpe): 2017 0.6, 2018 3.0, 2019 0.3, 2020 1.8, 2021 1.6, 2022 1.6, 2023 2.2, 2024 2.4, 2025 0.6,
  2026 1.8. Positive every year; weak years are 2017, 2019 and 2025.

## Remaining constraints (why this is not GO)
1. A credible > 50% would need roughly 4x the edge's current certainty, or genuinely unseen data. A Sharpe ~1.4
   strategy against a trailing drawdown can't be pushed past this without taking survival risk.
2. No MNQ futures data at $0. Rolls, futures-only hours and real MNQ spreads are modelled, not observed.
3. Topstep's automation conditions are ambiguous. Tradeify's rules couldn't be verified on its own site (its
   homepage shows a $1,000 drawdown). Apex couldn't be read and reportedly bans automation.
4. 2023–26 had been seen before this run. Only the walk-forward and the forward paper test are clean.

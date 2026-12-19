# ICT liquidity sweep strategy on MNQ: final research report
19 Dec 2026. Research only. The Combine bot (Noise, 1 MNQ) was not touched.
## The answer
**No version of the strategy has an edge after costs. Verdict: REJECT all 7 models. Do not deploy, and nothing qualifies for forward shadow trading.**
* 1,890 combinations tested on 2016-2020 (7 models x 1/3/5-minute entries x 30 exits x 3 sessions). **0** met the in-sample rule; after correcting for the number of tests, 0 were significant. Only 3 had t >= 2, about what luck alone produces.
* The 5 best in-sample combinations were frozen anyway and run on the untouched 2023-2026 holdout: **0 of 5 pass** (best: $4.56 per trade, profit factor 1.06, not significant, no better than random entries).
* Walk-forward (re-pick the best combination every year, trade the next year, 2019-2026): 441 trades, **-$25.31 per trade**, -$11,160 in total.
* Topstep 50K Combine, 2023-2026 starts at 1 MNQ: the best ICT version passes **0%** (it trades about 0.5 times a week, so the account just stalls); Noise passes **66%**. Adding ICT to Noise does not raise the pass rate.
* Asian and London sessions (24-hour Nasdaq file, run on your Mac, 2,520 more versions): **0 qualified**, and a short real-MNQ check (Oct 7-Dec 4) agrees.
* This agrees with the Dec 6 ICT study (0 of 57,500 passed) and the Dec 1 CRT+FVG study (failed), using a different, richer definition this time (below).
## How this test differs from the earlier ICT work
* **Dec 6 (ICT/SMC lab):** generic swing sweeps + market-structure shift, Silver Bullet, OTE, order blocks, one stop/target each, 50 instruments. **No** higher-timeframe FVG context, named liquidity pools, IFVG, CISD, reclaim rule, liquidity targets, 3-minute entries or Combine sim.
* **Dec 1 (CRT+FVG):** candle-range theory on 40 stocks/ETFs, 2024-2026 only.
* **This test:** your spec. 15m/1h/4h FVG context; sweeps of previous-day high/low, pre-market and NY AM highs/lows, equal highs/lows and swing points; reclaim of the swept level required; IFVG, CISD and MSS with displacement as confirmations; 7 models; 1/3/5-minute entries; structural and ATR stops; 1R/1.5R/2R/3R and opposing-liquidity targets; breakeven, trailing and 60-minute exits; MNQ and Combine rules.
* **Do the results agree?** Yes. Every route lands at roughly zero before costs and negative after costs.
## Data and limits (no paid data, nothing invented)
* **NY sessions, 2016-2026:** QQQ 1-minute bars (Alpaca, free), converted to MNQ dollars at today's contract size. Checks against real MNQ found this proxy is slightly too kind (about $10-19 per trade), so real results would be a little worse than shown.
* **Asian and London sessions:** a free 24-hour Nasdaq-100 CFD file (HistData) on your Mac, 2017-01-03 to 2026-11-13, same code, run there (clock corrected, see that section).
* Costs: $1.22 commission per round trip, 1 tick slippage in, 2 ticks on stops, targets only fill if price trades 1 tick through, stop assumed first when a bar touches both. One position at a time.
* No look-ahead: every level, gap and swing is used only after the bar that creates it closes; entries are at the next minute's open. Checked by cutting the data short and confirming every earlier signal is identical.
* Split: 2016-2020 to choose, 2021-2022 to confirm, 2023-Dec 18 2026 holdout (untouched until the frozen list was saved, file selection.json, committed first).
## Every model at one standard exit (5-minute entries)
Structural stop beyond the sweep, 2R target, no management, entries 09:30-15:44 ET. $ = per trade at 1 MNQ, after costs.
| Model | 2016-20 trades | Win | PF | $/trade | 2021-22 $/trade | 2023-26 trades | Win | PF | $/trade | Trades/day |
|---|---|---|---|---|---|---|---|---|---|---|
| M1 sweep+FVG | 1082 | 40% | 1.07 | $6.1 | -$6.2 | 924 | 40% | 0.95 | -$5.9 | 0.93 |
| M2 sweep+IFVG | 1143 | 39% | 0.98 | $0.1 | -$2.0 | 995 | 39% | 0.94 | -$2.7 | 1.00 |
| M3 sweep+CISD | 1218 | 39% | 1.01 | $1.7 | -$15.8 | 1139 | 38% | 0.88 | -$11.7 | 1.14 |
| M4 sweep+MSS | 420 | 45% | 1.08 | $7.4 | -$14.5 | 379 | 44% | 1.04 | $7.4 | 0.38 |
| M5 sweep+HTF FVG+IFVG | 657 | 39% | 0.92 | -$6.0 | $8.4 | 530 | 40% | 0.96 | -$3.2 | 0.53 |
| M6 sweep+HTF FVG+CISD | 719 | 38% | 0.91 | -$6.6 | -$1.1 | 610 | 37% | 0.84 | -$18.2 | 0.61 |
| M7 full confluence | 252 | 44% | 1.18 | $16.6 | $19.3 | 190 | 46% | 1.09 | $12.6 | 0.19 |
Across all 270 exit/session versions of each model (median $/trade, share of versions with a profit):
| Model | 2016-20 median | Profitable | 2021-22 median | 2023-26 median | Profitable |
|---|---|---|---|---|---|
| M1 sweep+FVG | -$3.8 | 30% | -$1.1 | -$5.8 | 4% |
| M2 sweep+IFVG | -$3.0 | 27% | -$0.7 | -$3.2 | 22% |
| M3 sweep+CISD | -$2.4 | 31% | -$4.2 | -$7.0 | 4% |
| M4 sweep+MSS | $0.2 | 52% | -$4.8 | -$3.3 | 24% |
| M5 sweep+HTF FVG+IFVG | -$4.1 | 23% | $5.1 | -$2.1 | 37% |
| M6 sweep+HTF FVG+CISD | -$7.7 | 9% | $1.9 | -$7.1 | 23% |
| M7 full confluence | -$1.4 | 46% | $13.4 | $2.3 | 64% |
Median $/trade by entry timeframe (all versions): 1-min -$3.8 / -$3.8, 3-min -$3.9 / -$4.2, 5-min -$1.9 / -$4.8 (2016-20 / 2023-26). Faster entries trade more and lose more to costs.
## Do extra confirmations help?
Same timeframe, session and exit, with and without the extra condition (share of 270 pairs where it improved $/trade, median change, and how many trades remain):
| Added | 2016-20 better | Median change | 2021-22 better | 2023-26 better | Median change | Trades kept |
|---|---|---|---|---|---|---|
| M5 sweep+HTF FVG+IFVG vs M2 sweep+IFVG | 28% | -$3.6 | 67% | 51% | $0.1 | 54% |
| M6 sweep+HTF FVG+CISD vs M3 sweep+CISD | 4% | -$6.3 | 75% | 46% | -$0.8 | 53% |
| M7 full confluence vs M4 sweep+MSS | 37% | -$2.6 | 98% | 81% | $5.6 | 50% |
Reading: adding the HTF FVG halves the trades and does not improve results consistently. The full-confluence model beat plain MSS in 2021-26 but not in 2016-20, and even its best versions are not significant after costs and trade only about once every 2 weeks per session. More filters mostly remove opportunities.
## Sessions and the 10:00 AM window
5-minute, standard exit. $/trade 2016-20 / 2023-26 (trades in 2023-26):
| Model | NY AM | Lunch | NY PM | 10:00 window | NY AM without 10:00 |
|---|---|---|---|---|---|
| M1 sweep+FVG | $7 / -$19 (326) | $14 / $14 (283) | -$1 / -$9 (315) | $73 / -$91 (75) | -$11 / $2 (251) |
| M2 sweep+IFVG | $9 / $13 (377) | -$4 / -$4 (286) | -$7 / -$19 (332) | $65 / -$29 (67) | -$4 / $22 (310) |
| M3 sweep+CISD | $4 / -$19 (437) | $2 / -$5 (328) | -$1 / -$9 (374) | $47 / -$58 (79) | -$6 / -$11 (358) |
| M4 sweep+MSS | $1 / $36 (192) | $34 / -$8 (69) | $3 / -$31 (118) | $42 / -$8 (32) | -$4 / $45 (160) |
| M5 sweep+HTF FVG+IFVG | -$0 / $6 (209) | $6 / -$25 (139) | -$21 / $2 (182) | $19 / -$18 (37) | -$5 / $12 (172) |
| M6 sweep+HTF FVG+CISD | -$5 / -$31 (244) | $9 / -$25 (160) | -$19 / $2 (206) | -$17 / -$61 (50) | -$2 / -$24 (194) |
| M7 full confluence | $13 / $41 (102) | $65 / -$49 (35) | -$0 / -$2 (53) | $2 / -$25 (20) | $15 / $57 (82) |
**10:00 window:** looked strong in 2016-2020 (+$47 to +$73 per trade for the FVG/IFVG/CISD models), then lost in 2021-22 and 2023-26 (-$14 to -$91 per trade). It is a pattern that faded, not an edge.
All versions, median $/trade 2016-20 / 2021-22 / 2023-26: NY AM $2.2 / $5.6 / -$7.5; NY PM -$9.9 / -$4.5 / -$1.1. NY AM is the least bad; NY PM loses throughout.
By which liquidity was swept (median $/trade over all versions, 2016-20 / 2021-22 / 2023-26): previous-day high/low -$33 / $9 / -$26; pre-market high/low $10 / -$16 / -$1; NY AM high/low -$6 / -$3 / -$16; equal highs/lows -$4 / $8 / $0; swing highs/lows -$2 / -$3 / -$7. Previous-day high/low sweeps are the worst; none is consistently positive.
## Asian and London sessions
Run on your Mac with the same code on the free 24-hour Nasdaq-100 CFD file (HistData), 2017-01-03 to 2026-11-13: 2520 versions (7 models x 1/3/5-min x 30 exits x 4 sessions: Asia 20:00-23:59, London 02:00-04:59, NY AM 08:30-11:59, NY PM 13:30-15:44 ET). **In-sample rule met: 0. Qualified: none.** Median $/trade over all versions (2017-20 / 2021-22 / 2023-26): Asia -$1.4 / $2.6 / -$3.4; London -$9.4 / -$4.0 / -$1.2; NY AM $3.5 / $0.9 / -$3.2; NY PM -$8.8 / -$2.0 / -$1.1. Profitable versions: 30% / 46% / 29%. The 5 best in-sample versions (none qualified) on 2023-26: 4 lose money; the best makes $3.18 per trade (t 0.46). Full confluence, 5-min, standard exit, by session ($/trade 2017-20 / 2021-22 / 2023-26, trades in 2023-26): Asia -$22 / $23 / $2 (116); London -$14 / -$34 / $34 (124); NY AM $16 / $2 / $7 (177); NY PM $51 / -$57 / $44 (50). London and NY PM look good only in 2023-26 after losing in earlier periods. 10:00 window on this file: $34 per trade in 2017-20, -$2 in 2023-26 (same fade as on QQQ). Real MNQ (TopstepX, 2026-10-07 to 2026-12-04, 43 days, too short to judge alone): 24% of versions profitable; standard exit median by session Asia -$6, London -$23, NY AM -$22, NY PM -$48. Data notes: the file's clock is not fixed EST as earlier code assumed (2017-18 New York time, 2019+ London time minus 5 h). It was corrected for this run (1-minute moves then match real MNQ at 0.98 correlation). The Dec 6 ICT study used the old assumption for its Asia/London results on this file, so its session timing on this file was about an hour off in summer (it also found nothing on the other 49 instruments, so its verdict is unlikely to flip, but it was not re-run). Many daytime bars are missing from Feb 20 to Jul 28 2023, and it is a CFD price with no volume.
## Risk management variations
Median $/trade over every model, timeframe and session (2016-20 / 2023-26):
| Choice | 2016-20 | 2023-26 |
|---|---|---|
| Structural stop | -$2.5 | -$3.9 |
| ATR stop | -$4.5 | -$4.2 |
| 1R target | -$3.9 | -$4.4 |
| 1.5R target | -$3.0 | -$4.9 |
| 2R target | -$2.3 | -$3.9 |
| 3R target | -$0.0 | -$3.2 |
| Opposing liquidity target | -$7.6 | -$3.7 |
| Trailing (no target) | -$1.5 | -$4.5 |
| No management | -$3.3 | -$4.3 |
| Breakeven at 1R | -$3.9 | -$5.4 |
| 60-minute exit | -$3.4 | -$3.3 |
| Trailing stop | -$1.5 | -$4.5 |
No stop, target or management choice turns the entries profitable. Wider targets lose least (fewer costs per dollar risked), which is what a zero-edge entry looks like.
## The 5 frozen candidates on the 2023-2026 holdout
None met the in-sample rule; these are simply the 5 best in-sample, frozen before the holdout was opened.
| # | Candidate | 2016-20 $/trade | 2021-22 | 2023-26 trades | $/trade | PF | Win | p (Holm) | Random p (same dir / coin flip) | After $5 haircut | Pass |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F1 | M7 full confluence, 5m, NY AM, ATR/3R/time60 | $36.2 | -$1.8 | 104 | $4.6 | 1.06 | 34% | 1.00 | 0.55 / 0.18 | -$0.4 | no |
| F2 | M4 sweep+MSS, 1m, NY AM, ATR/3R/BE@1R | $25.8 | -$8.8 | 501 | -$1.4 | 0.98 | 19% | 1.00 | 0.04 / 0.20 | -$6.4 | no |
| F3 | M4 sweep+MSS, 5m, NY AM, ATR/3R/time60 | $28.8 | -$8.6 | 198 | $2.4 | 1.03 | 33% | 1.00 | 0.67 / 0.16 | -$2.6 | no |
| F4 | M7 full confluence, 5m, NY AM, ATR/2R/none | $32.4 | $4.6 | 104 | $1.6 | 1.02 | 34% | 1.00 | 0.74 / 0.29 | -$3.4 | no |
| F5 | M2 sweep+IFVG, 5m, NY AM, ATR/3R/time60 | $22.6 | $3.3 | 391 | -$10.5 | 0.86 | 38% | 1.00 | 0.12 / 0.58 | -$15.5 | no |
Random p = share of 500 matched random-entry runs (same days, session, stop size, exits; same direction, or a coin flip) that did at least as well. Values far above 0.05 mean the signal is no better than a random entry. The same-direction benchmark is generous to random (it knows the trade direction for the whole session), so the coin-flip value is shown too.
## The one weak pattern: full confluence on 5-minute bars
At the standard exit (structural stop, 2R) the full-confluence model was positive in all three periods: $20.1 / $18.4 / $12.4 per trade (2016-20 / 2021-22 / 2023-26), about one trade a week, profit factor 1.11 in 2023-26. But it is not significant (t = 1.09, 0.61, 0.51), and the ICT entry timing adds nothing measurable: entering in the same direction at a random minute after the signal earns $9.0 per trade in 2023-26 (timing p = 0.39). Found after looking at the holdout, so it cannot count as evidence.
Combine: on its own it passes 17% (too few trades). Added to Noise it leaves pass/fail unchanged (66% / 34%) and shortens the median time to pass from 87 to 63 days, but adding the same number of random-timed trades does nearly the same (67-88 days, pass 56%-68%). The speed comes from extra trades, not from the ICT rules.
## Walk-forward
| Year | Picked (using only earlier years) | Trades | $/trade | Total |
|---|---|---|---|---|
| 2019 | M5 sweep+HTF FVG+IFVG, 5m, NY AM, ATR/2R/none | 44 | -$50.6 | -$2,227 |
| 2020 | M7 full confluence, 5m, NY all, ATR/3R/time60 | 52 | $2.2 | $117 |
| 2021 | M7 full confluence, 5m, NY AM, ATR/3R/time60 | 26 | -$11.0 | -$285 |
| 2022 | M4 sweep+MSS, 1m, NY AM, ATR/3R/BE@1R | 128 | -$40.9 | -$5,239 |
| 2023 | M7 full confluence, 5m, NY all, ATR/3R/time60 | 44 | $17.1 | $753 |
| 2024 | M7 full confluence, 5m, NY all, ATR/3R/time60 | 47 | $6.3 | $296 |
| 2025 | M7 full confluence, 5m, NY all, struct/1R/none | 52 | -$85.3 | -$4,433 |
| 2026 | M7 full confluence, 5m, NY all, ATR/3R/time60 | 48 | -$3.0 | -$141 |
Stitched 2019-2026: -$25.31 per trade, PF 0.74, max drawdown $12,484. Holdout years only: -$18.46 per trade.
## Topstep 50K Combine simulation (1 MNQ)
Verified rules ($3,000 target, $2,000 trailing MLL, $1,000 daily loss limit, 55% consistency, 2 days); every start date; 250-session horizon. Fresh account, 2023-2026 starts (2016-22 in brackets):
| System | Pass | Fail | Stall | Pass in 10/20/40/60 days | Median days | Trades/wk | Max DD median / p90 | Fees per attempt | Fees per pass |
|---|---|---|---|---|---|---|---|---|---|
| MNQ Noise 1 MNQ (baseline) | 66% (87%) | 34% (11%) | 0% | 0%/0%/3%/19% | 87.0 | 4.4 | $1,611 / $2,291 | $266 | $401 |
| F1 M7 full confluence, 5m, NY AM, ATR/3R/time60 | 0% (14%) | 0% (0%) | 100% | 0%/0%/0%/0% | - | 0.5 | $971 / $1,566 | $756 | never passes |
| Noise + F1 M7 full confluence, 5m, NY AM, ATR/3R/time60 | 66% (90%) | 34% (7%) | 0% | 0%/0%/2%/19% | 86.0 | 5.0 | $1,693 / $2,576 | $252 | $381 |
| Zero-edge random (matched to F1) | 0% (0%) | 1% (9%) | 99% | 0%/0%/0%/0% | - | 0.5 | $1,038 / $1,469 | $756 | never passes |
| F2 M4 sweep+MSS, 1m, NY AM, ATR/3R/BE@1R | 0% (36%) | 37% (40%) | 63% | 0%/0%/0%/0% | - | 2.5 | $1,709 / $2,044 | $632 | never passes |
| F3 M4 sweep+MSS, 5m, NY AM, ATR/3R/time60 | 0% (13%) | 4% (13%) | 96% | 0%/0%/0%/0% | - | 1.0 | $1,705 / $1,806 | $752 | never passes |
| F4 M7 full confluence, 5m, NY AM, ATR/2R/none | 0% (7%) | 6% (6%) | 94% | 0%/0%/0%/0% | - | 0.5 | $1,096 / $1,880 | $754 | never passes |
| F5 M2 sweep+IFVG, 5m, NY AM, ATR/3R/time60 | 0% (31%) | 42% (33%) | 58% | 0%/0%/0%/0% | - | 1.9 | $1,725 / $2,011 | $617 | never passes |
| Walk-forward ICT pick | 0% (0%) | 49% (32%) | 51% | 0%/0%/0%/0% | - | 1.0 | $1,898 / $2,180 | $600 | never passes |
From today's account ($50,018.02, MLL $48,018.02, 4 days, best day $829.76) the numbers are the same within a point: Noise 66% pass / 34% fail; ICT F1 0%. With a $10/trade real-MNQ haircut, Noise drops to 59% and Noise + F1 is 60%.
Note: Noise numbers here use the same simulator on freshly rebuilt data through Dec 18; they differ slightly from Friday's report (66% vs 67% pass) because a handful of start dates now resolve instead of running out of data.
**Risk-adjusted and consistency (2023-26):** MNQ Noise 1 MNQ: 75% of months positive; F1 M7 full confluence: 38% of months positive; F2 M4 sweep+MSS: 46% of months positive; F3 M4 sweep+MSS: 40% of months positive; F4 M7 full confluence: 36% of months positive; F5 M2 sweep+IFVG: 44% of months positive.
## Monte Carlo (block bootstrap of 2023-26 daily results, 10-day blocks, 5,000 one-year paths, 1 MNQ)
| System | Chance of a losing year | Median year | 5% worst year | Max drawdown median / 95% |
|---|---|---|---|---|
| MNQ Noise 1 MNQ | 2% | $7,056 | $1,386 | $1,874 / $3,342 |
| F1 M7 full confluence, 5m, NY AM, ATR/3R/time60 | 50% | $7 | -$1,597 | $951 / $1,911 |
| F2 M4 sweep+MSS, 1m, NY AM, ATR/3R/BE@1R | 55% | -$224 | -$3,020 | $2,045 / $3,828 |
| F3 M4 sweep+MSS, 5m, NY AM, ATR/3R/time60 | 49% | $65 | -$2,261 | $1,366 / $2,836 |
| F4 M7 full confluence, 5m, NY AM, ATR/2R/none | 53% | -$91 | -$1,843 | $1,084 / $2,161 |
| F5 M2 sweep+IFVG, 5m, NY AM, ATR/3R/time60 | 72% | -$1,002 | -$3,951 | $2,253 / $4,639 |
| Walk-forward ICT pick | 72% | -$889 | -$3,409 | $1,868 / $3,835 |
## Market regimes (best candidate F1, all years)
Per-trade results swing with conditions, and the sign flips between years: 2016: $24, 2017: -$26, 2018: $125, 2019: -$12, 2020: $30, 2021: -$11, 2022: $9, 2023: $20, 2024: $13, 2025: -$11, 2026: $1.
By volatility: high vol $30 (135), low vol $5 (54), mid vol $14 (126). By trend: above 50d $0 (225), below 50d $66 (90). By gap: large gap $53 (114), mid gap $4 (95), small gap -$4 (106).
Most of its profit came from 2018 and from days below the 50-day average (a few big trend days). That is not a repeatable rule; filtering on it afterwards would be fitting to history.
## Parameter sensitivity (frozen candidates, holdout $/trade)
| Setting | F1 | F2 | F3 | F4 | F5 |
|---|---|---|---|---|---|
| default | $5 | -$1 | $2 | $2 | -$10 |
| depth 0.25 | -$5 | -$6 | -$19 | -$21 | -$8 |
| depth 1.0 | -$9 | -$0 | -$6 | -$15 | -$6 |
| disp 1.2 | $4 | -$4 | -$1 | $2 | -$10 |
| disp 2.0 | $15 | -$6 | $6 | $12 | -$10 |
| eq tol 0.05 | $11 | $1 | $11 | $12 | -$9 |
| eq tol 0.2 | $2 | $1 | $3 | $4 | -$4 |
| stop buf 1 | $5 | -$1 | $2 | $2 | -$10 |
| stop buf 4 | $5 | -$1 | $2 | $2 | -$10 |
| window 20 | $12 | $3 | $14 | $11 | -$7 |
| window 90 | $13 | -$1 | $4 | $8 | -$15 |
Results move by $10-30 per trade when one setting changes, and no setting makes every candidate positive in both the choosing period and the holdout. (The stop buffer only affects structural stops; these candidates use ATR stops, so it changes nothing.)
## Statistical uncertainty
* 1890 in-sample tests: by chance alone about 47 would show t > 2 if none had an edge; we saw 3. After Benjamini-Hochberg correction: 0.
* Of 1890 versions, 88 were profitable in all three periods; ranking in 2016-20 barely predicts 2023-26 (rank correlation -0.25).
* A typical version makes 100-500 trades in the holdout; with a per-trade spread of about $150-250, the 95% range on its average is roughly +/- $15-40 per trade, wider than any average we found.
## Forward testing
Nothing qualified, so no strategy is placed in forward shadow trading. The shadow logger is built (qt/ictsweep/shadow.py): it records every signal, every rejected signal with the reason, and each simulated entry, exit, cost and result. A replay of Dec 1-18 for the 5 frozen versions logged 91 signals and 21 trades (a test of the logger, not evidence). It can run after any close in one command.
## Recommendations
* **Retain:** none.
* **Reject:** all 7 models (sweep+FVG, +IFVG, +CISD, +MSS, +HTF FVG+IFVG, +HTF FVG+CISD, full confluence), on 1, 3 and 5-minute entries, in every session tested, with every stop/target/management choice.
* **Investigate further (low priority):** only the full-confluence model on 5-minute bars, standard exit. It was mildly positive in every period but not significant and no better than random timing. The shadow logger can track it forward at no cost; it would need a year or more of forward trades to judge.
* **Production:** no change. Noise stays the only active strategy on the Combine.
## Files
* Code: qt/ictsweep/ (PROTOCOL.md pre-registered, engine.py, sim.py, run.py, analysis.py, mac.py, shadow.py, report.py).
* Results: /mnt/project-files/quant-trader/ictsweep-2026-12-19/ (this PDF, grid with all 1,890 versions, selection.json, results.json, shadow ledger).
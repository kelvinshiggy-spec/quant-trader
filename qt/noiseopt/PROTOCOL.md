# Noise optimization for the Topstep 50K Combine: pre-registered protocol

Written 2026-12-13 ~22:20 UTC (Sun 2:20 PM PT), **before any result of this study**, in response to Kelvin's messages
of 2026-12-13 22:10-22:12 UTC ("focus on optimizing Noise", five-way comparison, dynamic 1-3 MNQ sizing, regime filters,
improved entries/exits, untouched out-of-sample data, GO/NO-GO before activating the paid Combine).

## 0. What is and is not untouched

* The frozen champion (qt/master/champion.py sha256 24b597a9..., qt/core/noise_area.py) is **preserved unchanged**. Every
  candidate is a separate configuration; production changes only if a candidate passes section 4.
* **No historical period is truly untouched.** 2016-22 (DEV) chose the champion; 2023-Nov 2026 (CONF) was examined for
  the champion and for Dec 6's 42 challengers. Candidates here are chosen on DEV only and judged once on CONF; CONF is
  "previously examined data, not used to choose these candidates". The cleaner out-of-sample number is the
  **anchored yearly walk-forward** (2019-2026: each year traded with the candidate chosen from earlier years only).
* Genuinely unseen: forward sessions from 2026-12-07 (5 so far): reported, never used for a choice.
* Data: QQQ 1-minute (Alpaca SIP) as MNQ proxy, 2016-01-04..2026-12-11, futures costs (qt/masterbot/research.py),
  $ = today's MNQ contract value. The proxy matched real MNQ (47/49 trades, r 0.977; TopstepX 31/31 trades).

## 1. Baseline (B0)

Frozen Noise entries/exits + the pre-registered Topstep primary policy (qt/topstep/config/preregistration.json): 3 MNQ,
firm DLL $1,000, no entries after +$1,350/day, 1 MNQ after 2 losing days, 1 MNQ within $1,000 of the target, no entries
within $150 of the MLL. Topstep 50K rules as qt/dual/sim.py (= qt/topstep/sim.py): $3,000 target, $2,000 trailing MLL
(real-time on worst open P&L), 55% consistency, 2 trading days minimum.

## 2. Candidates (each = ONE change to B0; all are counted in the multiple-testing correction)

* **F1 entry/exit management (18):** stop 1.5 / 2.5 band widths; target 2 / 4 band widths / none; break-even at 1 band;
  trailing stop 1.0 / 1.5 bands; 50% partial at 1R + break-even; time exit 14:00 / 15:00 ET; max 1 / 2 entries a day;
  last entry 12:00 / 14:00 ET; skip the 10:00 check; price-action confirmation; market-structure confirmation;
  relative volume > 1.
* **F2 additional setups in the session (2):** decision checks every 15 / 20 minutes instead of 30.
* **F3 regime / direction filters (11), labels known before the open (tercile cut-offs from DEV only):** skip
  low-volatility days; skip high-volatility days; skip small-gap days; skip large-gap days; trend-aligned only (long
  only above the 50-day average, short only below); skip FOMC/CPI/NFP days; skip the day after a range expansion
  (> 1.25x average); skip Mondays; skip Fridays; long only; short only.
* **F4 dynamic sizing 1-3 MNQ (Topstep only, entries/exits unchanged):** room-based floor(f x room-to-MLL / trade risk $)
  with f 0.15 / 0.25 / 0.35 / 0.5; risk-based floor(R / trade risk $) with R $600 / $900 / $1,200; the smaller of
  room (f 0.25 / 0.35) and risk (R $900 / $1,200); all clamped to 1-3 MNQ, B0's taper rules on top. Plus fixed 1 / 2 MNQ.

## 3. Measures

Topstep (every session a start; DEV starts 2017-22, CONF starts 2023-Nov 2026): pass and fail within 2, 5, 10, 20
sessions, eventual pass / fail (250-session horizon), median sessions to pass. Strategy (1 MNQ): trades, net $, mean R,
daily Sharpe, max drawdown, paired daily P&L difference vs B0 (20-day block bootstrap, one-sided p).
**Score = pass_final + pass_20 - fail_20** (speed AND survival, Kelvin's objective).

Descriptive (no selection): P&L by entry hour, direction, volatility tercile, gap, trend, weekday, exit reason; best
10% vs worst 10% trades; missed opportunities = signals the champion's rules skipped (VWAP filter, already in a
position, after the last check) and what they would have earned.

## 4. Selection (DEV only) and validation (CONF + walk-forward)

* Per family, the candidate with the highest DEV score that beats B0's DEV score is that family's pick ("none" if no
  candidate beats B0). **Optimized Noise** = all family picks stacked (entry/exit + setups + filter + sizing).
* A pick (and the stack) is **VALIDATED** only if on CONF: score >= B0 + 3 points, eventual pass not lower, fail_20 not
  higher by more than 1 point; for F1-F3 also the paired daily P&L difference > 0 with p < 0.10 AND the family's yearly
  walk-forward (each year's candidate = best mean daily P&L difference vs B0 over earlier years, B0 if none is
  positive) has a positive pooled out-of-sample difference; Holm correction over the 31 strategy candidates for the
  DEV daily-difference p-values is reported.
* Only validated changes may be prepared for deployment. Otherwise B0 stays.

## 5. Combine GO / NO-GO (fixed before results)

GO for the bot to trade the paid Combine requires ALL of: (a) the configuration to deploy has CONF eventual pass > 50%
and beats the zero-edge coin-flip control by >= 15 points; (b) funded survival at 120 sessions > 60%; (c) the
pre-registered forward rule: 3-5 clean Topstep Practice sessions with the current code (fidelity >= 90% of entries
match the replay, slippage <= 2 ticks/side, zero compliance breaches, no bot suspension); (d) execution rehearsal passed;
(e) Kelvin's own authorization file. Missing any = NO-GO (Practice and IBKR paper continue).

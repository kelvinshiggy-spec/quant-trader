# QQQ noise area -> prop-firm system: pre-registration (written 2026-12-02 ~04:30 UTC, before any variant was run)

## Data (honest limits)
* No free MNQ/NQ intraday history exists (Databento / CME DataMine are paid; Dukascopy CFDs throttle to ~2 months/hour
  and are CFDs; Alpaca has no futures). $0 budget, so: QQQ 1-minute SIP bars 2016-2026 are the price proxy for NQ.
  NQ tracks QQQ intraday almost 1:1 (both follow the Nasdaq-100; NQ ~ 41 x QQQ). Not verified on real futures prints.
* MNQ model: $2 per NQ point = $82 per 1.00 QQQ. Market orders pay half a tick per side (0.125 NQ pt = 0.00305 QQQ$),
  stop exits one extra tick, limit targets need a one-tick trade-through. Commission $1.24 per MNQ round trip
  (replaced by each firm's stated fee where known). NQ = 10 MNQ.

## Split
* DEV 2017-01-03 .. 2022-12-30: all choices are made here.
* HOLDOUT 2023-01-03 .. 2026-12-01: run once, at the end, for the base and the chosen configurations only.
  (The base strategy's 2023-26 yearly results were already seen on 2026-12-02; the improved variants' were not.)

## Strategy variants (factorial, 108): base rules unchanged; additions
* stop: none | 1.0 x sigma(entry minute) | 2.0 x sigma (sigma = the noise-area band width as a fraction, x entry price),
  checked every minute on the bar's high/low, conservative (stop before target inside a bar).
* target: none | 3.0 x sigma.
* max entries per day: all | 1 | 2.
* volatility filter: none | skip days whose 14-day noise level is below the 33rd percentile of its trailing 252 days.
* confirmation for entries: none | VWAP side (long only above VWAP, short only below) | ORB (long only above the
  09:30-10:00 high, short only below its low).
* Liquidity-sweep confirmation is not tested: there is no published, unambiguous rule to pre-register.

## Selection (DEV only)
1. Standalone, at 1 MNQ per trade: rank by DEV daily Sharpe (net, all trading days, flat days = 0). Keep the top 3
   that trade on >= 300 DEV days, plus the base.
2. Sizing (per firm rule set) chosen on DEV challenge starts: fixed fraction f in {0.2, 0.3, 0.4, 0.5} of max drawdown
   per trailing-20-day daily sigma; adaptive: risk = a x (balance - drawdown floor), a in {0.15, 0.25, 0.35}, and
   capped at (target - balance) / 2. Contracts = round(risk / sigma per MNQ), at least 1, at most the firm's cap.
   Objective: DEV pass rate.
3. Daily risk limit: stop trading for the day after realised day loss >= 50% of the firm's daily limit (or 25% of max
   drawdown when the firm has none) - part of every prop configuration.

## Evaluation
Net P&L, profit factor, max drawdown, challenge pass rate (start on every day, real order of days, 60-day give-up),
funded survival and payouts over 120 trading days after a pass, random-direction baseline (same exits mirrored).
An improvement counts only if on HOLDOUT it beats the base's pass rate AND keeps PF >= base PF - 0.05 AND net > 0.
The 60-70% pass target is reported against, never tuned toward on HOLDOUT.

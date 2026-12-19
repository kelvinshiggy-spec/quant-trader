# ICT liquidity sweep + reversal on MNQ: pre-registered protocol

Written 2026-12-19 (Kelvin's spec, thread "Test ICT liquidity sweep strategy on MNQ"), committed before any result.
Research only. The Topstep Combine bot (Noise, 1 MNQ) is not touched; nothing here is imported by it.

## How this differs from earlier ICT work (so it is not a repeat)
* Dec 6 ictlab (`qt/ictlab`, 0 pass): generic swing sweeps + MSS, Silver Bullet, OTE, order blocks, FVG retrace,
  one stop/target each. No higher-timeframe FVG context, no named liquidity pools, no IFVG, no CISD, no reclaim rule,
  no liquidity targets, no 3-minute entries, no Combine sim.
* Dec 1 CRT+FVG (`qt/daytrade/crt_orb.py`, failed): candle-range theory on 40 stocks/ETFs 2024-26.
* New here: HTF FVG (15m/1h/4h) context, named liquidity (PDH/PDL, session highs/lows, equal highs/lows, swing
  highs/lows), reclaim of the swept level, IFVG / CISD / MSS-with-displacement confirmations, 7 named models,
  1/3/5-minute entries, a 30-way exit grid, per-session results, Combine sim against the 1 MNQ Noise baseline.

## Data
* Cloud: Alpaca SIP QQQ 1-minute 2016-01..2026-12-18, 04:00-20:00 ET (04:00-16:00 used), split-adjusted.
  P&L = return x today's MNQ notional (QQQ x 41 x $2), the convention of every earlier study, so 2016 and 2026 trades
  are comparable. Real-MNQ checks found this proxy overstates P&L by about $10-19 per trade, so every result is also
  shown with a $5 and $10 per-trade haircut.
* QQQ has no Asian session and only 04:00-05:00 ET of the London session. Asian and London sessions are tested on a
  24-hour Nasdaq-100 file (HistData NSXUSD CFD, free) on Kelvin's Mac with the same code, reported separately. If
  that cannot run, the report says so; nothing is inferred for those sessions.

## Definitions (all causal: a value is used only after the bar that creates it has closed)
* Time: UTC -> America/New_York (handles DST). Trading day = ET date (QQQ); 18:00-17:00 ET futures day (24h data).
* Bars: 1-minute base; entry timeframes 1/3/5 minutes and HTF 15/60/240 minutes, buckets aligned to the ET clock.
* HTF FVG (bullish): HTF bars a,b,c with low(c) > high(a), gap >= 0.05 x ATR14 of that timeframe. Known from the
  first minute after bar c closes. Dead after a 1-minute close below its bottom or after 2 / 5 / 10 trading days
  (15m / 1h / 4h). Bearish mirrored.
* Liquidity (sell-side for longs; buy-side mirrored): previous trading day low; completed session lows of the same day
  (QQQ: pre-market 04:00-09:29 known at 09:30, NY AM 09:30-11:59 known at 12:00; 24h data adds Asia 20:00-23:59 and
  London 02:00-04:59); equal lows = two 5-minute pivot lows (2 bars each side) within 0.1 x ATR14(15m), within the
  last 2 trading days, level = the lower one; swing lows = 15-minute pivot lows (3 bars each side) of the last 2
  trading days. A level is consumed the first time price trades 1 tick through it.
* Sweep (long): an entry-timeframe bar trades >= 1 tick below an unconsumed sell-side level while the previous bar
  closed above it. Several levels in one bar: the lowest. A new sweep while a setup is pending replaces it.
  Setup cancelled if the low since the sweep goes more than 0.5 x ATR14(15m) below the level (breakdown) or after 45
  minutes without an entry.
* Reclaim: entry bar closes above the swept level (required by every model).
* FVG confirmation: bullish entry-timeframe FVG whose first candle is at or after the sweep-low bar.
* IFVG: close above the top of the most recent bearish entry-timeframe FVG formed within 30 bars before the sweep.
* CISD: close above the open of the first candle of the run of consecutive down-close candles that made the sweep low.
* MSS: close above the most recent confirmed entry-timeframe swing high (2 bars each side) before the sweep low, with
  displacement (body >= 1.5 x mean body of the prior 20 bars, close in the top 30% of the bar).
* A new low after a confirmation resets the confirmations (they must form after the final low).
* HTF context: a live HTF FVG of the trade's direction, known before the sweep bar, that the sweep low traded into.

## Models (spec section 3)
M1 sweep+FVG, M2 sweep+IFVG, M3 sweep+CISD, M4 sweep+MSS, M5 sweep+HTF FVG+IFVG, M6 sweep+HTF FVG+CISD,
M7 full confluence = HTF FVG + MSS + (IFVG or CISD). Entry at the next 1-minute open after the signal bar closes.

## Exits (30 per model and timeframe)
Stops: structural (2 ticks beyond the sweep extreme, at least 8 ticks) or ATR (1.5 x ATR14 of 5-minute bars).
Targets 1R, 1.5R, 2R, 3R, or opposing liquidity (nearest unconsumed opposite level >= 1R away, else no trade, capped
at 5R). Management: none, breakeven at +1R (not with 1R targets), 60-minute time exit, or R-trail (stop = high - 1R
after +1R, no target). Always: max hold 240 minutes, flat by 15:58 ET (QQQ) / 16:05 ET (24h data).

## Costs (conservative)
$1.22 Topstep round-turn commission per MNQ; entry 1 tick slippage; stop exits 2 ticks; time/session exits 1 tick;
limit targets fill only when price trades 1 tick through, no slippage; if one minute touches both stop and target,
the stop is assumed. One position at a time per configuration.

## Sessions (entry time, ET)
NY AM 09:30-11:59, lunch 12:00-13:29 (reported only), NY PM 13:30-15:44; 24h data adds Asia 20:00-23:59,
London 02:00-04:59 and NY AM from 08:30. The 10:00 window (sweep 09:45-10:15) is a sub-analysis, not assumed.
Selection sessions: NY AM, NY PM, all NY. Grid: 7 models x 3 timeframes x 30 exits x 3 sessions = 1,890 configs.

## Splits and selection (holdout untouched until the candidate list is written to selection.json)
* IS 2016-03..2020-12 selection; OOS 2021-01..2022-12 confirmation; HOLDOUT 2023-01..2026-12-18 final.
* IS rule: >= 150 trades, mean net $/trade > 0, PF >= 1.10, day-clustered t >= 2.0, Benjamini-Hochberg q 0.10 over
  all 1,890 IS p-values. OOS: mean > 0, PF >= 1.05. Freeze up to 5 by IS t. If none qualifies, the 5 best by IS t
  go forward as "not qualified" for information only.
* HOLDOUT pass: mean > 0 with Holm-adjusted one-sided p < 0.05 over the frozen list, PF >= 1.15, beats matched random
  entries (p < 0.05), still positive with a $5/trade haircut.
* Walk-forward: each year 2019-2026 re-pick the best IS-rule config on all prior years, trade the next year.

## Other tests
* Matched random entries: same days, sessions, trade count, direction (and separately random direction), stop
  distance in R, targets and management; 500 draws.
* Monte Carlo: stationary block bootstrap of daily P&L (mean block 10 days), 5,000 one-year paths.
* Regimes: year, prior 20-day volatility tercile (IS thresholds), QQQ above/below its 50-day average, gap size.
* Sensitivity (reported, never used to pick): window 20/45/90 min, depth 0.25/0.5/1.0 ATR, equal tolerance
  0.05/0.1/0.2 ATR, displacement 1.2/1.5/2.0, stop buffer 1/2/4 ticks.
* Combine: qt/complement/phase3 simulator (verified rules: $3k target, $2k EOD trailing MLL, $1k DLL, 55%
  consistency, 2 days), 1 MNQ, every start date of IS+OOS (2016-22) and HOLDOUT (2023-26), from a fresh $50K account
  and from today's state ($50,018.02, MLL $48,018.02, 4 trading days, best day $829.76). Compared with 1 MNQ Noise,
  Noise + candidate, and zero-edge random entries.

## Verdicts
REJECT (fails IS or holdout), INVESTIGATE (passes IS+OOS but not holdout, or holdout without a Combine gain),
SHADOW (passes holdout: forward paper/shadow log), ELIGIBLE FOR APPROVAL only with holdout pass AND Combine pass >=
Noise + 3 points with fail <= Noise + 2 points in both periods. Kelvin decides any production change.

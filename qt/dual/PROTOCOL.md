# Noise + ORB dual-strategy study: pre-registered protocol

Written 2026-12-13 ~22:10 UTC (Sun 2:10 PM PT), **before any result of this study was computed**, in response to
Kelvin's "PRIORITY UPDATE: NOISE + ORB DUAL-STRATEGY SYSTEM" (2026-12-13 21:51 UTC). Paper/research only. Nothing
here enables live trading, buys data, or changes the frozen Noise champion (qt/master/champion.py sha256 24b597a9...).

## 0. Honest framing fixed up front

* The Noise champion is frozen. It is never re-tuned here. Only ORB parameters and the way the two are combined
  (priority, sizing, regime switch) are open.
* **2023-01 .. 2026-11 has already been looked at** for ORB (Dec 6 masterbot grid reported its CONF columns). It is
  therefore *confirmation on previously examined data*, not an unseen holdout. To get a cleaner out-of-sample number
  this study adds an **anchored walk-forward re-selection** (section 4, G3): every year 2019-2026 is traded with the
  ORB cell the selection rule would have picked using only earlier years.
* The only genuinely unseen data is the forward record from 2026-12-07. Five sessions / two ORB trades are reported,
  never used for any choice.
* Last week's ORB +$1,092 came from the labelled TEST sleeve and the virtual shadow book (2 trades). Two wins out of
  two at a ~46% historical win rate happen about 1 time in 5 by chance; they are not evidence either way.

## 1. Data

* QQQ and SPY 1-minute bars, Alpaca SIP, split-adjusted, 2016-01-04 .. 2026-12-11, as proxies for MNQ (41 NQ points
  per QQQ $) and MES (10 ES points per SPY $), futures costs: half a tick per side + 1 extra tick on stop fills,
  $1.22 commission per micro round turn (qt/masterbot/research.py FUT). This proxy reproduced 47/49 real-MNQ Noise
  trades (r 0.977) and 31/31 TopstepX-MNQ trades on Dec 6.
* Real MNQ 1-minute bars: only TopstepX history from 2026-10-07 (on Kelvin's Mac, ~40 sessions) and Yahoo (~1 month).
  No free long MNQ history exists; IBKR history needs a paid CME subscription; Databento is excluded ($0 rule). A real-MNQ
  ORB check on the Mac file is **informational only** (too short; < 120 sessions) and run only if the file can be read.

## 2. Periods

| Name | Dates | Use |
|---|---|---|
| DEV | 2016-01-04 .. 2022-12-30 | every choice (ORB cell, combination rule, regime switch, sizing) |
| CONF | 2023-01-03 .. 2026-11-30 | judged once, previously examined (see 0) |
| WF | 2019 .. 2026, yearly | anchored walk-forward re-selection of ORB (G3) |
| FORWARD | 2026-12-07 onward | reported only |

## 3. Tests

**T1 ORB grid** (QQQ = MNQ proxy, SPY = MES proxy): opening range 5/10/15/20/30/45/60 min x entry {stop-order break,
close confirmation, close + retest, false-break fade} x filter {none, gap direction, first candle, narrow range, rel.
volume, prior-day H/L, overnight H/L, VWAP side, 20-day trend, gap+VWAP} x stop {range opposite, range middle,
0.25 ATR, 0.5 ATR} x target {1, 1.5, 2, 3 R, session close} x exit management {none, break-even at 1R, 1R trailing
stop, time exit 14:00 ET, 50% partial at 1R + break-even}. Fade uses range-opposite / 0.25 ATR stops only. Entries until
12:00 ET, one trade per day. Every cell counts in the multiple-testing correction.

**DEV pass** (stage 1): >= 300 DEV trades, one-sided Benjamini-Hochberg q < 0.05 over **all** cells of T1, mean net R
> 0, median of neighbours (one step in range length or target) > 0. Stage 2 (top 60 by DEV t): mean net R > 0 at 2x
costs and better than a **matched random** benchmark (same days, same entry minute and entry price, same stop distance
and R target and exit rules, coin-flip direction; 500 runs; p < 0.05).

**Selection rule (DEV only, same as Dec 6):** the (entry x exit-management) family with the most stage-2 passers, then
the highest neighbour median, then the highest DEV t. One cell. If none passes, the Dec 6 frozen ORB is carried as the
shadow config.

**T2 Diagnosis of the Dec 6 failure** (descriptive): per-year R, long vs short, gross vs net, DEV-rank vs CONF-result
correlation across the grid (selection shrinkage), overlap with Noise (direction agreement, daily correlation), and what
the forward 2/2 means statistically.

**T3 Regimes.** Labels known before the decision: 20-day realised-volatility tercile, trend (prior close vs SMA50),
|gap|/ATR tercile, prior-day range expansion/contraction, opening-range width/ATR tercile, FOMC/CPI/NFP day. For each
bucket: Noise vs ORB $/session per MNQ on DEV and CONF. A **regime switch** (trade ORB instead of Noise, or ORB in
addition, in a bucket) is adopted only if the paired DEV difference is significant after Holm correction over all
buckets (p < 0.05) and has the same sign on CONF.

**T4 Complement.** ORB on sessions where Noise has no position when ORB triggers, split into (a) Noise never trades
that session, (b) Noise trades later.

**T5 Combination rules** (one position in the Nasdaq group at a time, no opposite positions, no stacking):
* S1 Noise only (frozen) * S2 ORB only
* S3 Noise priority: ORB only while Noise is flat; a Noise entry closes an open ORB trade at that bar's open (costs paid)
* S4 First-come: whichever is in position keeps it; the other's signals are skipped until flat
* S5 ORB priority: Noise only while ORB is flat; an ORB entry closes an open Noise trade
* S6 Regime switch (only if T3 adopts one)
Chosen on DEV by daily Sharpe (ties: lower max drawdown). The shared account risk budget is Topstep's: firm Daily
Loss Limit $1,000, max loss limit $2,000 trailing, no new entries after +$1,350 on the day, 1 position per group.

**T6 Topstep 50K** (rules as qt/topstep/sim.py: $3,000 target, $2,000 MLL trailing EOD, real-time breach on worst open
P&L, 55% consistency, 2 min trading days, firm DLL $1,000). Every session in the period is a start. Reported: pass and
fail within **2, 5, 10** sessions and within 250 sessions, median sessions to pass, funded (XFA, Standard path, $2,500
cushion) alive at 120 sessions. Sizing grid (chosen on DEV): Noise contracts 1-5 x ORB contracts 0-3, with the
pre-registered taper add-ons (1 MNQ after 2 losing days, 1 MNQ within $1,000 of the target). Controls: (i) Noise
primary pre-registered policy, (ii) **matched variance**: Noise alone at the size whose daily P&L standard deviation
matches the combined policy, (iii) zero-edge coin-flip direction of the same combined trades.

## 4. GO gate for adding ORB to the active paper deployment (all required)

* **G1** a T1 cell passes DEV stage 1 + stage 2.
* **G2** that cell on CONF: mean net R > 0 with t >= 2.0, PF >= 1.15, >= 3 of the 4 years 2023-2026 positive, matched
  random p < 0.05.
* **G3** walk-forward re-selection 2019-2026: pooled out-of-sample mean net R > 0 with t >= 2.0.
* **G4** the DEV-chosen combination on CONF vs Noise alone: higher daily Sharpe, max drawdown <= 1.2x Noise's, paired
  daily difference > 0 with block-bootstrap one-sided p < 0.10.
* **G5** Topstep 50K on CONF starts, DEV-chosen combined sizing vs the Noise primary policy: pass within 10 sessions
  up >= 3 points, fail within 10 sessions up by less than half the pass gain, final pass not lower by > 3 points,
  funded alive-120 not lower by > 5 points, AND the gain beats the matched-variance Noise control (otherwise the speed
  is variance, not edge).
* **G6** execution validation of the live ORB code (replay match on recent sessions + paper dry run) before Monday.

Any of G1-G5 failing = **NO-GO**: ORB stays in shadow and every opportunity is recorded (signal, would-be fill, exit,
P&L, whether Noise was in position and what the combination rule would have done). No parameter may be changed on
forward results; a new idea needs a new pre-registration.

# Combine risk adjustments: pre-registered protocol (written 2026-12-14, before any result)

Owner request (Kelvin, Dec 14 3:20 PM PT): Combine to 1 MNQ; Noise unchanged; size from the remaining daily loss
allowance AND the maximum-loss cushion; skip any trade whose projected stop loss incl. fees and slippage exceeds the
allowance; backtest before deploying; tested criteria for scaling back to 2 or 3 MNQ. Priority: pass the Combine,
minimise the failure probability; speed only within acceptable risk.

## Data
Frozen Noise champion trade stream on QQQ, scaled to MNQ (qt/noiseopt/study.py `run` + `stream`, unchanged).
Per trade and per contract: pnl ($, after commission), mae ($, worst open P&L), risk ($ stop distance + commission).
DEV = starts 2016-03-01..2022-12-31 (choose), CONF = starts 2023-01-01..2026-11-30 (confirm only). Horizon 250 sessions.

## Topstep model (as qt/dual/sim.py)
$3,000 target, $2,000 MLL trailing EOD (locks at start), breached in real time on worst open P&L, firm DLL $1,000
(flatten + stop for the day), 55% consistency (target rises to best day / 0.55), 2 minimum trading days. Existing bot
rules kept: no entries after +$1,350 on the day, 1 MNQ within $1,000 of the target, half size after 2 losing days,
no entries within $150 of the MLL.

## Allowance rule (owner-mandated; tested, not selected)
worst per contract w = risk + 8 ticks slippage ($4) + fees.
allowance = min(firm DLL 1,000 + day P&L - 50, own daily cap 950 + day P&L, f x (balance + day P&L - MLL) - 150).
contracts n = min(n_max, floor(allowance / w)); n = 0 -> the trade is skipped.

## Scale-back criteria (selected)
n_max by start-of-day balance B (relative to 50,000): 1 if B < P2; 2 if P2 <= B < P3; 3 if B >= P3.
Grid: P2 in {never, -500, 0, +500, +1000}; P3 in {never, +500, +1000, +1500, +2000} with P3 > P2; f in {1.0, 0.6}.

## Scenarios
S1 = today's real state: balance -1,009.32, EOD peak 0 (MLL -2,000), 1 trading day, 1 losing day in a row.
S2 = fresh 50K Combine (after a reset). Selection uses S1 only; S2 reported.

## Baselines
B3 = old plan (3 MNQ, risk capped by the firm DLL); B1 = 1 MNQ fixed, no allowance; A1 = 1 MNQ + allowance (f=1.0).

## Selection (DEV, S1)
Eligible: fail_final <= fail_final(A1) + 3 pts AND fail within 10 sessions <= that of A1 + 2 pts.
Pick the highest pass_final; within 0.5 pts prefer fewer median sessions to pass, then the higher (more cautious)
thresholds. Confirm on CONF S1: fail_final <= A1 + 5 pts and pass_final >= A1 - 2 pts; otherwise deploy A1 (stay at
1 MNQ, no automatic scaling). The allowance rule itself is deployed in every case (owner instruction) unless it raises
DEV fail_final above B1 by more than 2 pts, in which case this is reported before deploying.

---

## Amendment 1 (2026-12-14 23:40 UTC, written AFTER the first results above, BEFORE any result below)

Disclosure: the first run showed the owner's literal allowance rule (A1) nearly removes failures (DEV/CONF from today
0.2% / 0.0%) but leaves most attempts stuck (no trade fits the thin cushion; open after 250 sessions 62%), so pass_final
falls to 36-38% vs 57-63% for plain 1 MNQ. No scale tier confirmed on CONF. The owner's newer brief (Dec 14 3:24 PM PT)
asks for a full audit, independent tests of loss-streak / cooldown / whipsaw rules, an internal daily limit below
Topstep's, scaling and daily limits optimised on the real rules, Monte Carlo from $48,990.68, before-vs-after per change,
and "do not overfit to today's losses or introduce unnecessary restrictions that eliminate profitable opportunities".

Baseline P0 = what production does at 1 MNQ: 1 contract, no allowance skip, own daily cap $950 (no new entries once
the day is <= -$950), firm DLL $1,000, +$1,350 profit stop, $150 MLL buffer.
Each candidate changes ONE thing vs P0:
* A_dll: skip if the full worst loss > own daily room (950 + day P&L).
* A_mll: skip if the full worst loss > MLL cushion - 150.
* A_both: both (= A1, the literal rule).
* CAP700 / CAP500: internal daily limit $700 / $500 instead of $950.
* STOP1 / STOP2: no new entries after 1 / 2 losing trades in the day.
* COOL60: skip an entry within 60 minutes after a losing trade's exit (same day).
* WHIP: skip an entry that reverses a losing trade's direction on the same day.
* Tiers T(P2,P3): max size 1 / 2 / 3 by start-of-day balance (grid as above), sized DOWN to fit min(daily room,
  MLL cushion - 150) but never below 1 (no skip).
Decision rule (DEV, today-state): ADOPT if pass_final +2 pts or more with fail_final up at most 1 pt, OR fail_final -2 pts
or more with pass_final down at most 1 pt; tiers: best pass_final among those meeting this. CONFIRM on CONF (same
direction, same thresholds halved). Otherwise keep P0. Reported for every rule: pass/fail within 20/60 and final, open
after 250, median sessions to pass, mean and p10 final balance change (profitability), worst balance (drawdown).
Monte Carlo: 5,000 paths of 250 sessions from today's state, sessions resampled in blocks of 20 from 2016-2026.

---

## Amendment 2 (2026-12-15 03:00 UTC, research only, written BEFORE its results)

Owner question (Dec 14 6:53 PM PT): can the bot use 2 MNQ when a trade has room? Production stays 1 MNQ unless he
approves. Rule family "2 MNQ once the cushion is rebuilt": start-of-day cushion = balance - MLL (max $2,000 until the
MLL locks at $50,000, larger after). n_max = 2 when cushion >= C2 (3 when >= C3), else 1; the 2-MNQ size is used only
if its full worst loss fits min(daily room, cushion - 150), otherwise 1 (never skip, as P0).
Grid: C2 in {1500, 1800, 2000, 2500, 3000}; C3 in {never, 3000}. Also each C2 with the owner's skip rule on
(baseline A_both instead of P0).
Decision (DEV 2016-22, today-state): same adoption test as Amendment 1 vs P0 (vs A_both for the skip variants); best
pass_final among the adoptable; confirm on CONF 2023-26 at half thresholds. Monte Carlo for the pick. Fresh-start
results reported, not used to choose.

---

## Amendment 3 (2026-12-15 03:10 UTC): model correction, no selection

The simulator now includes the production breaker (no entries after 3 losing trades in a row in a session;
compliance.loss_streak_breaker) and reports pass/fail within 5, 10, 20, 30 and 60 sessions. Re-run for the deployed
configuration (1 MNQ + skip rule), plain 1 MNQ, and the old 3 MNQ plan, from today's state and fresh, DEV / CONF /
Monte Carlo. Nothing is selected from this run.

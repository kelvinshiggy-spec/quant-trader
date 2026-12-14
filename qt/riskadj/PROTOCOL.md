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

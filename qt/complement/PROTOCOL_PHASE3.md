# Phase 3 protocol: faster, safer Combine completion from the CURRENT account state

Pre-registered 2026-12-18 (Kelvin's Dec 18 directive, sections 3-6), committed before any phase-3 result is computed.
Research only: no production change. Noise entries and exits are unchanged in every candidate.

## Baseline
B0 = MNQ Noise at 1 MNQ, no pre-trade guard, as the Combine runs now. Every candidate is replayed from the same
start state (balance, MLL, trading days, best day; updated with Friday's close) on every historical start date.

## Candidates (fixed list, no additions after results)
* G1 MLL guard: skip a trade if a full stop + $5/contract fees and slippage could reach the MLL.
* G2 checkpoint guard: same against $48,400.
* S1 cushion step: 2 MNQ while room above the MLL >= $2,500, else 1.
* S2 cushion step: 2 MNQ while room >= $3,000, else 1.
* S3 risk fraction 25%: n = floor(0.25 x room / stop risk), clamped to 1..3.
* S4 risk fraction 33%: same with 0.33.
* S5 equal-risk: 2 MNQ when the stop risk is below $300 per MNQ, else 1 (keeps dollar risk near one median trade).
* D1 one loss per day: after a losing trade, no more entries that day (1 MNQ).
* Combos: S3+G1, S5+D1.
* Entry frequency: 15-minute or more frequent decision checks were tested in the Dec 13 Noise study (qt/noiseopt, F2)
  and failed walk-forward (-$2.32/day); not re-tested here. Asia/London/overnight sessions are tested separately on the
  Mac (PROTOCOL_PHASE2 amendment).

## Metrics (each candidate and B0, DEV 2017-22 and CONF 2023-26 start dates, 250-session horizon)
Pass and fail probability; pass within 10/20/40/60 trading days; median days to pass; trades per week; max drawdown
(median and 90th percentile, peak-to-trough incl. open-trade drawdown, until resolution); stall probability (neither
passed nor failed after 250 sessions); expected Combine fees until resolution at $49 + $14.50 API per month
(21 trading days per month), capped at 250 sessions.

## Acceptance (must hold in BOTH periods)
1. Pass >= B0 + 3 points and fail <= B0 + 2 points; OR median days to pass >= 20% shorter with pass >= B0 - 2 and
   fail <= B0 + 2.
2. Stall <= B0 + 5 points.
3. Paired block bootstrap (start dates, block 60, 2,000 draws) 90% interval of the pass-rate difference excludes 0
   for the pass criterion (for the speed criterion: the interval of the median-days ratio is below 1).
4. Topstep compliance (contracts within the 50K limit of 50 micros; consistency and MLL modelled).
A candidate meeting all four is ELIGIBLE FOR APPROVAL (Kelvin decides). Otherwise REJECT or SHADOW.

## Data caveat
Trade stream = QQQ-proxy Noise trades (2016-2026) scaled to MNQ notional. Real-MNQ fidelity is checked separately on the
Mac with the free MNQ files available there; results are reported next to these numbers, not mixed into them.

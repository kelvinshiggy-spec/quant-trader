# Forward-test log (append weekly, never overwrite)

Clean holdout for all research = data from 2026-12-21 on. Each week: reconcile live Combine fills (bot decisions.csv)
and, when the weekly read-only TopstepX pull exists, real-MNQ-bar simulation against the QQQ-proxy simulation with
`python -m qt.phase4.forward_log LIVE.csv [SIM.csv]`. Flags: MISSED, EXTRA, SIDE, LATE (>2 min), EXIT (>5 min),
PNL (> max($50, 25%)). Pre-agreed Dec 14: flag a week whose live total is more than 25% worse than simulated.

## Baseline before the holdout (real MNQ bars vs QQQ proxy, Nov 9 - Dec 18 2026)
25 real-bar trades vs 25 simulated, 24 matched: real $2,563.57 vs proxy $3,519.40; mean gap on matched trades -$1.64;
8 flagged rows (Dec 10 proxy-only short +$677, Dec 16 real-only long -$239, Dec 11 roll day). Week totals > 25% worse:
yes, driven by the two unmatched signals, not by fills. Live Combine Dec 14-18: 5 trades, entries matched the signal.

## Week of 2026-12-21
(to fill)

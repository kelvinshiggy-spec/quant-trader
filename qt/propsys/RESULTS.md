# QQQ noise area: original vs improved, prop-firm replay (preliminary, 2026-12-02)

Protocol: `PROTOCOL.md` (pre-registered). Prices: QQQ 1-minute SIP as a proxy for MNQ (no free futures history; see
protocol). Costs: MNQ half tick per side, stop slip 1 tick, $1.24 commission per round trip. All choices made on DEV
2017-22; HOLDOUT 2023-26 run once.

## Standalone (1 MNQ, after costs)
| | DEV net | DEV PF | DEV Sharpe | HOLDOUT net | HOLDOUT PF | HOLDOUT Sharpe | HOLDOUT max DD |
|---|---|---|---|---|---|---|---|
| Original (published rules) | $12,729 | 1.35 | 1.16 | $17,887 | 1.43 | 1.31 | -$3,470 |
| Improved: 2-sigma stop, 3-sigma target, VWAP-side entries | $15,372 | 1.46 | 1.45 | $18,792 | 1.47 | 1.44 | -$3,205 |

Other additions on DEV (vs original Sharpe 1.16): VWAP confirmation alone 1.29; ORB confirmation 1.04 (worse, dropped);
low-volatility filter 1.11 (fewer trades, dropped); max 1-2 entries per day lower; daily stop after a 1-sigma loss
did not raise pass rates (dropped). Stops/targets help most.

## Prop replay (challenge started on every day; real day order; intraday drawdown counted)
| Firm (50K) | Version | Sizing (DEV-chosen) | Pass, 60-day give-up | Pass, no time limit | Random direction | Funded alive at 120 days | Got >= 1 payout | Payouts per pass | EV per attempt (after fees) |
|---|---|---|---|---|---|---|---|---|---|
| Topstep | Original | 30% of DD per daily sigma | 33% | 36% | 20% | 23% | 70% | $3,209 | +$913 |
| Topstep | Improved | 20% | **39%** | **53%** | 16% | 11% | 82% | $855 | +$167 |
| Tradeify Select | Original | 30% | 21% | 34% | 16% | 19% | 70% | $3,601 | +$588 |
| Tradeify Select | Improved | 30% | 29% | 43% | 15% | 21% | 64% | $2,643 | +$599 |
(HOLDOUT 2023-26. DEV 2017-22 pass rates were 21-29%.)

Adaptive sizing (risk = share of remaining drawdown, capped by distance to target) never beat fixed sizing on DEV.
At today's QQQ price one MNQ already carries ~$650 of daily P&L swing (about a third of a $2,000 drawdown), so
every sizing rule collapses to 1 MNQ in 2025-26: sizing can't be fine-tuned on a 50K account.

## Verdict
* The improved version passes more challenges than the original out of sample (39% vs 33% Topstep, 29% vs 21%
  Tradeify), with a slightly better PF. It does not reach 60-70%; no configuration tested gets there honestly.
* Funded accounts rarely last 120 days (11-23%): after the first payout Topstep resets the loss floor to the
  starting balance. Most passes still collect at least one payout.
* Apex excluded: a third-party summary of its rules says automation is prohibited (unverified).

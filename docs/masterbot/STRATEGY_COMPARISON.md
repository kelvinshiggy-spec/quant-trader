# Strategy comparison: Noise champion vs ORB (Tracks A and B)

Same engine, data (QQQ 1-minute as MNQ proxy), costs (futures, 1 tick + $1.22 per round turn) and period
(2016-01-04 to 2026-12-04). 1 MNQ per trade, $ at today's contract value. 2023-26 was examined before this study.

| Metric | A: Noise champion | B: ORB 60-min gap+VWAP break |
|---|---|---|
| Status | frozen champion, paper trading | frozen challenger, forward shadow only |
| Trades (full) | 2,562 | 1,196 |
| Win rate | 41.7% | 46.1% |
| Mean net R per trade | +0.060 (t 4.81) | +0.139 (t 3.63) |
| Profit factor | 1.32 | 1.36 |
| Net $ | $71,459 | $45,801 |
| Max drawdown | -$5,058 | -$3,572 |
| Daily Sharpe | 1.45 | 1.24 |
| 2016-22 mean R (t) | +0.057 (3.66) | +0.171 (3.51) |
| 2023-26 mean R (t) | +0.066 (3.18) | +0.082 (1.31) |
| 2023-26 net $ | $26,037 | $7,369 |
| Losing years | 2016 | 2025 |
| 1-year bootstrap 5th pct | +$474 | -$750 |
| P(losing year) | 4.2% | 8.4% |
| Monte Carlo max DD, 95th pct | -$9,069 | -$7,233 |
| Avg hold | 105 min | 205 min |
| Survives 3x costs / 2-bar delay | yes / yes | 2x costs yes (+0.140R on 2016-22) |
| Works on other instruments | no (SPY weak, rest no) | no futures proxy besides QQQ; stocks collapse after 2022 |
| Same direction as the other on shared days | | 94% |

**Which is more robust?** The champion: its 2023-26 result is as strong as 2016-22 (t 3.18), while ORB's halved and
is not significant (t 1.31). ORB has a higher R per trade because it trades less and only on gap days, but it mostly
repeats the champion's direction earlier in the morning.

## Topstep (best sizing per size, 2017-2026 rolling starts; details in TOPSTEP_ACCOUNT_COMPARISON.md)

| | A: Noise | B: ORB |
|---|---|---|
| 50K pass / 120-day funded survival / EV per attempt | 81.7% / 72.8% / +$2,249 (1 MNQ) | 42.5% / 100% / +$171 (35% of MLL) |
| 100K | 68.7% / 54.9% / +$3,195 (2 MNQ) | 34.6% / 100% / +$49 |
| 150K | 68.7% / 52.7% / +$4,911 (3 MNQ) | 51.7% / 29.2% / +$2,656 (4 MNQ) |

ORB alone is a poor Topstep candidate.

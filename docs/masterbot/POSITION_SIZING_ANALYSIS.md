# Position sizing analysis (spec section 21)

Contract specs (CME; IBKR what-if margins from the paper account DUR417331, Dec 6 2026, per contract, initial):

| Contract | $ per point | Tick | IBKR initial margin |
|---|---|---|---|
| MNQ | $2 | 0.25 = $0.50 | $5,923 |
| NQ | $20 | 0.25 = $5 | $59,232 |
| MES | $5 | 0.25 = $1.25 | $3,285 |
| ES | $50 | 0.25 = $12.50 | $32,847 |
| MYM | $0.50 | 1 = $0.50 | $1,725 |
| M2K | $5 | 0.1 = $0.50 | $1,245 |
| MGC | $10 | 0.1 = $1 | $4,395 |
| MCL | $100 | 0.01 = $1 | $1,875 |

(IBKR margins are full overnight-style initial margins; IBKR intraday margins can be lower but were not verified.)

## The champion's risk per trade

Risk per MNQ (stop distance x $2 + $1.22 costs) at today's prices: median $447, 10th pct $233, 90th pct $898,
max $2,337. It varies with the 14-day noise band, so a fixed dollar risk per trade means a changing contract count,
and with 1 MNQ as the minimum any dollar cap below ~$450 must skip trades.

## Risk per trade $25-$300 (spec request)

Not achievable with MNQ for this strategy without changing its stop (which would be a new strategy and failed as a
challenger anyway): at $300 per trade 77% of trades are skipped, at $100 99.9%. Results per Topstep size are in
`TOPSTEP_RISK_OPTIMIZATION.md`. A smaller instrument does not help: the champion only works on the Nasdaq-100, and
there is no contract smaller than MNQ on it.

## Recommended sizing

| Account | Rule | Typical risk per trade |
|---|---|---|
| Topstep 50K | 1 MNQ fixed | ~$450 (22% of the $2,000 MLL) |
| Topstep 100K | 2 MNQ fixed | ~$900 (30% of $3,000) |
| Topstep 150K | 2 MNQ fixed | ~$900 (20% of $4,500) |
| Personal IBKR | 2% of equity, integer MNQ, margin must fit | needs >= ~$25,000 to trade most signals (see `PERSONAL_ACCOUNT_ANALYSIS.md`) |
| IBKR paper (running) | unchanged frozen runner caps (1-2 MNQ, $1,000 daily stop) | |

Never: martingale, adding to losers, averaging down, sizing up after losses (the risk manager halves size after 4
straight losses and pauses after 6).

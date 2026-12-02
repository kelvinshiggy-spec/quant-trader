# Failure analysis: frozen champion (Improved Noise Area), PRELIMINARY (QQQ proxy for MNQ)

Champion frozen in `qt/master/champion.py` (2-sigma stop, 3-sigma target, VWAP-side entries, MNQ costs); per-leg log
`champion_trades.parquet` reproduces the backtest exactly (2,554 legs, 0.0 difference). Challenges start on every day
2017-2026 (2,697 overlapping starts, roughly 45 independent 60-day windows; counts below are not independent).
Sizing as chosen earlier: Topstep 20%, Tradeify 30% of max drawdown per daily sigma, 1 MNQ minimum.

Method: counterfactual single-factor removal. A cause "explains" a non-passed challenge if removing only that factor
(same start, same days) turns it into a pass. Descriptive tags describe the day the account was breached.

## Challenge outcomes (Topstep 50K / Tradeify 50K)
Pass 30% / 22%, breach of max loss 42% / 60%, no pass within 60 trading days 28% / 18%.

## Pareto: non-passed challenges a single fix would turn into passes
| Cause | Topstep 50K (of 1,890) | Tradeify 50K (of 2,102) |
|---|---|---|
| 60-day give-up (my assumption; Topstep has no time limit, fees accrue) | 467 (25%) | 378 (18%) |
| Insufficient size (1.5x size) | 144 (8%) | 64 (3%) |
| Consistency rule | 135 (7%) | 395 (19%) |
| Slippage + commissions (zero-cost run) | 90 (5%) | 63 (3%) |
| Trailing instead of static drawdown | 40 (2%) | 58 (3%) |
| Excessive size (half size) | 29 (2%) | 57 (3%) |
| Unrealized intraday losses | 27 (1%) | 55 (3%) |
| 1-MNQ minimum / contract rounding | 18 (1%) | 40 (2%) |
| Daily loss limit | 12 (1%) | 0 |
| Not fixable by any single rule change (plain losing streaks vs a $2,000 drawdown) | ~50% | ~55% |

## Max-loss breaches: what the breach looked like (Topstep 1,135 / Tradeify 1,606; tags overlap)
| Tag | Topstep | Tradeify |
|---|---|---|
| Losing legs in the prior 5 days were mostly quick failures (lost within 60 min) | 91% | 92% |
| >= 3 losing days in a row into the breach | 71% | 58% |
| Breach on a low-volatility day (bottom third) | 57% | 49% |
| Initial breach (never more than $500 up) | 52% | 46% |
| Breach only intraday (would have closed above the floor) | 42% | 44% |
| Sideways day | 27% | 36% |
| Profit giveback (was >= 50% of target up) | 18% | 27% |
| High-volatility day | 20% | 17% |
| Big gap day | 23% | 20% |
Economic-event days: pending (official FOMC/CPI/NFP dates being collected).

## Funded accounts (after a pass; Topstep / Tradeify)
Alive at 30/60/90/120/180 days: 57/28/16/10/1% and 39/20/14/12/0%. 75% / 56% of funded failures come after a payout.
Single fixes that keep a failed funded account alive 180 days: never withdrawing 323 / 201 (of 755 / 558), keeping a
$1,000 cushion before withdrawing 158 / 48, half size after funding 73 / 27, no post-payout floor reset 33 / 1.

## What this says
1. The biggest single lever is time, not signal: with no deadline a third more challenges pass (Topstep allows this; it
   costs $49+/month). 2. About half of all failures are ordinary losing streaks in quiet, choppy markets that no rule
   change fixes; only a better edge or smaller risk relative to the drawdown does. 3. Funded accounts die from
   withdrawing the cushion, then a normal drawdown. Withdrawing less and trading smaller after funding are the fixes
   to test. 4. Costs, intraday drawdown, the daily loss limit and the 1-contract minimum are minor (each < 5%).

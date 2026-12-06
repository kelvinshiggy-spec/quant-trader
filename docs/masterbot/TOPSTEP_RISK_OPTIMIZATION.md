# Topstep risk optimisation (spec sections 10 and 21)

Simulation only. Sizing grid per account size (24 rules): fixed 1-5 MNQ; fixed dollar risk per trade $25, 50, 75,
100, 125, 150, 200, 250, 300, 400, 500, 750, 1000; and risk as a share (10-50%) of the **remaining** loss allowance
(balance minus the current MLL floor), as the spec asks, not of the advertised balance. Champion trades, rolling starts
2017-2026, today's contract value. Rules and fees as in `TOPSTEP_VALIDATION.md`.

## Why $25-$300 per trade does not work with this strategy

The champion's stop is 2 noise bands. Risk per MNQ including costs: median **$447**, 10th pct $233, 90th pct $898
(last 12 months median $507). One MNQ is the smallest size, so a $300 cap has to **skip 77% of trades** and a $100 cap
99.9%. Skipping trades by their stop distance removes the trades that make the money:

| 50K, $ risk cap per trade | $200 | $250 | $300 | $400 | $500 | $750 | $1,000 |
|---|---|---|---|---|---|---|---|
| Trades skipped | 95% | 87% | 77% | 58% | 41% | 17% | 7% |
| Pass rate | 0% | 6% | 11% | 35% | 65% | 57% | 47% |
| EV per attempt | -$762 | -$777 | -$774 | -$634 | +$813 | +$1,593 | +$1,172 |

## Risk as a share of the remaining loss allowance

| Share of remaining MLL | 10% | 15% | 20% | 25% | 35% | 50% |
|---|---|---|---|---|---|---|
| 50K pass / EV | 0% / -$762 | 2% / -$765 | 14% / -$760 | 27% / -$700 | 40% / +$1 | 33% / -$304 |
| 100K pass / EV | 0% / -$1,362 | 8% / -$1,362 | 28% / -$1,051 | 54% / +$191 | 50% / -$688 | 29% / -$899 |
| 150K pass / EV | 2% / -$2,565 | 29% / -$1,738 | 44% / -$1,250 | 56% / -$143 | 48% / +$74 | 36% / -$1,670 |

Allowance-based sizing is very safe once funded (100% survival) because it shrinks to zero contracts as the cushion
shrinks, but it then stops trading, misses the target and burns monthly fees.

## Fixed contracts (best)

| Size | 1 MNQ | 2 MNQ | 3 MNQ | 4 MNQ |
|---|---|---|---|---|
| 50K pass / 120-day survival / EV | **81.7% / 72.8% / +$2,249** | 52.6% / 23.1% / +$1,463 | 39.1% / 14.0% / +$974 | |
| 100K | 76.3% / 86.8% / +$1,310 | **68.7% / 54.9% / +$3,195** | 51.6% / 24.4% / +$2,225 | |
| 150K | 34.4% / 100% / -$1,554 (too slow) | **81.9% / 74.1% / +$4,349** | 68.7% / 52.7% / +$4,911 | 56.8% / 33.6% / +$3,776 |

With a daily loss limit of half the MLL the 50K/1 MNQ result barely changes (pass 81.3%, EV +$2,180, survival 72.2%).

## Approved Topstep risk configuration (written to `qt/masterbot/config/risk.json`)

| Profile | Contracts | Daily loss stop | Weekly stop | Other |
|---|---|---|---|---|
| topstep_50k | 1 MNQ | $1,000 | $2,000 | floor buffer $250: a trade whose stop could breach the MLL is refused; flat 4:10 PM ET, no entries in the last 15 min; at most 50% of the firm max into scheduled news |
| topstep_100k | 2 MNQ | $1,500 | $3,000 | same |
| topstep_150k | 2 MNQ (not 3: survival 74% vs 53%) | $2,000 | $4,500 | same |

These are paper/simulation settings. Raising any of them needs Kelvin's approval.

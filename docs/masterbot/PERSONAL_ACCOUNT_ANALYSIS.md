# Personal IBKR account analysis (spec section 12)

Simulation of the frozen champion traded with real MNQ sizing in a personal IBKR account. Integer contracts only;
contracts = floor(risk% x equity / trade risk), and the IBKR initial margin ($5,923 per MNQ, what-if on the paper
account) must fit in equity. Compounding daily. QQQ 1-minute proxy, futures costs, today's contract value. "Last 12
months" = 2025-12-04 to 2026-12-04 replayed; "bootstrap" = 300 one-year paths of 20-day blocks from 2016-2026.
Risk of ruin = probability of losing 50% within a year. No leverage beyond what the margin allows.

| Capital | Risk / trade | Trades taken last 12 m (of 232) | Last 12 m net | Last 12 m max DD | Avg day / week / month | Bootstrap 1-year median (5th pct) | Ruin |
|---|---|---|---|---|---|---|---|
| $1,000 | 1-2% | 0 | $0 | | | | n/a: cannot trade |
| $2,500 | 1-2% | 0 | $0 | | | | n/a |
| $5,000 | 1-2% | 0 | $0 | | | | n/a (margin $5,923 > equity) |
| $10,000 | 2% | 1 | -$150 | -$150 | -$0.60 / -$3 / -$13 | $20 (-$535) | 0% |
| $25,000 | 1% | 9 | +$352 | -$565 | $1.40 / $7 / $29 | $475 (-$966) | 0% |
| $25,000 | 2% | 124 | +$3,668 | -$2,001 | $14.56 / $73 / $306 | $4,374 (-$1,550) | 0% |
| $50,000 | 1% | 117 | +$4,615 | -$1,987 | $18.31 / $92 / $385 | $3,885 (-$1,534) | 0% |
| $50,000 | 2% | 227 | +$12,142 | -$3,500 | $48.18 / $241 / $1,012 | $11,521 (-$626) | 0% |

Combined system (Noise + ORB) at $50,000 / 2%: last 12 months +$7,816 (worse than the champion alone, +$12,142).

## Minimum capital

- To trade 1 MNQ at all: margin $5,923 plus a drawdown cushion. The champion's worst historical drawdown at 1 MNQ is
  -$5,058 (Monte Carlo 95th pct -$9,069), so **about $15,000** is the practical minimum for 1 MNQ fixed.
- To follow a 2%-per-trade rule on most signals: **about $25,000**; $50,000 takes almost every signal.

## Are the income goals realistic? (no artificial leverage)

The champion averages **$26 per trading day per MNQ** over 2016-2026 ($28.68 over the last 12 months).

| Goal | MNQ needed on average | Worst historical drawdown at that size | Share of days a 1-MNQ account meets it | Capital for that size (margin + 95th pct Monte Carlo DD) |
|---|---|---|---|---|
| $100 / day | 4 | -$20,232 | 18.8% | about $60,000-$65,000 |
| $200 / day | 7-8 | -$35,407 to -$40,465 | 13.6% | about $105,000-$120,000 |
| $1,000 / week (= $200/day) | 7-8 | same | | same |

So: $100/day is a long-run average, not a daily outcome, and needs roughly $60k+ of capital; $200/day and $1,000/week
need over $100k. With $50,000 at 2% risk the backtest averaged about $48/day ($241/week) over the last 12 months.
These are backtest numbers on data examined before; the forward test is the only unseen evidence.

# Five accounts with the same bot (2026-12-06)

Topstep allows five Express Funded accounts at once and copying trades across one's own accounts (help centre, read
2026-12-06). The same bot sends the same trades to every account, so **losses are fully correlated**: accounts at the
same balance fail on the same day. The only diversification comes from starting accounts at different times, so their
loss floors sit at different levels. Code: `qt/masterbot/fastpass2.py` (`five`), robustness `fastpass3.py`.

Set-up: Topstep 50K; evaluation mode as stated; funded mode 1 MNQ with a $2,000 payout cushion; payouts requested as
soon as eligible; one API subscription ($14.50/month) for all accounts; every start day 2017-2024, 250 sessions
(one year) each. Bootstrap = 30 rebuilt histories from 20-session blocks.

## Routes compared

| Route | Median sessions to 5 funded | 5 funded within 120 sessions | Lose every funded account in the year | Median sessions to first payout | Fees / year | Payouts / year | Net / year (mean, median) | Net positive |
|---|---|---|---|---|---|---|---|---|
| A. Five Combines at once, 1 MNQ (baseline) | 92 | 67% | 28% | 156 | $2,223 | $9,688 | $7,465 / $5,897 | 67% |
| **B. Rolling: start one Combine per session until 5 are running, replace each failure; eval 2 MNQ + $450 stop** | **56** | **94%** | **5.5%** | 108 | $2,048 | $16,299 | **$14,251 / $11,708** | **94%** |
| C. Five Combines at once, eval 3 MNQ + $450 stop | 29 | 100% | 28.5% | 101 | $1,583 | $16,501 | $14,917 / $13,125 | 85% |
| D. Staggered: one new Combine every 5 sessions, eval 2 MNQ + stop | 82.5 | 81% | 7.9% | 110 | $2,044 | $14,304 | $12,260 / $9,314 | 91% |
| One at a time (scale after each pass), eval 1 MNQ | never reaches 5 in a year | 0% | 11% | 160 | $1,030 | $2,485 | $1,455 / $730 | 68% |
| Direct-to-funded (Tradeify Lightning) | instant | - | - | - | $2,460 (5 x 50K) up front | - | per account EV +$2,195 (50K) / +$2,975 (100K) | Tradeify only; see below |

## Robustness (90% band from the bootstrap; and stresses)

| Route | Net / year, bootstrap 5% / 50% / 95% | Net positive | Lose all accounts | 2x costs net / year | Dollars-of-the-day net / year |
|---|---|---|---|---|---|
| A | $280 / $5,085 / $10,742 | 23-69% | 24-54% | $5,794 | -$2,647 |
| **B** | **$4,149 / $9,615 / $16,366** | **51-87%** | **5-20%** | **$12,050** | -$210 |
| C | $6,147 / $10,301 / $18,367 | 51-82% | 32-68% | $12,654 | +$1,047 |
| D | $3,137 / $6,664 / $13,721 | 42-82% | 4-24% | $9,580 | -$546 |

"Dollars of the day" replays old years at their own (much lower) price level, so 2016-2020 trades are worth a fraction
of today's MNQ: it is the most pessimistic view and turns every route roughly flat. The truth for 2027 depends on
whether today's percentage moves continue; only the forward test can tell.

## Conclusions

- **Fastest sustainable route: B (rolling start, replace failures).** Five funded accounts in a median 56 sessions
  (about 11 weeks), 94% chance within 120 sessions, and only a 5-20% chance of losing every funded account in a year,
  because the accounts start at different times.
- **Buying five evaluations at once (A or C) is faster but fragile**: all five pass and all five fail together;
  route C loses every funded account in 32-68% of rebuilt histories.
- **Scaling one at a time is too slow**: it never reaches five accounts within a year.
- **Direct-to-funded (Tradeify Lightning)** skips the evaluation and its per-account EV is good, but it would move
  the bot to Tradeify (no Mac API; the same bot may not also run at Topstep); five 100K Lightning accounts cost $3,300
  up front and fail together.
- Acquisition cost for five funded accounts on route B: about **$1,700-2,200** in Combine subscriptions and
  activation fees over the first months (mean fees in the first year $2,048, including the API).
- Time to recover the costs: the first payout arrives a median 108 sessions after starting (about 5 months);
  fees are covered after the first one or two payouts.

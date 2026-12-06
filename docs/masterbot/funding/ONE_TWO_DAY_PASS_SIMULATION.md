# Passing in 1-2 trading days (2026-12-06)

**Short answer: passing in 1-2 days is not realistic with this strategy, and at Topstep a 1-day pass is not even
allowed.** The best 2-day probability at Topstep is 0.2%; the best 1-day probability anywhere is 8% (Tradeify
Growth at 15 MNQ), and that setting fails 76% of attempts.

## Why

- Rules: Topstep requires **2 trading days** and a **55% consistency** rule (no day may be more than 55% of the profit
  when you hit the target, otherwise the target rises). Tradeify Select needs 3 days and 40% consistency. Only
  Tradeify Growth allows 1 day with no evaluation consistency rule.
- Strategy: the champion makes **$45 per trading day per MNQ on average, with a $371 daily standard deviation**.
  A +$1,500 day per MNQ happened on 0.5% of days (99th percentile $1,343, best day ever $3,618 on 9 Apr 2025).
- Passing a $3,000 target in 2 days at Topstep needs two days of roughly $1,350-1,650 each. With N contracts the
  same two days also need to stay above a $2,000 loss limit that one ordinary losing day of -$500/MNQ at 4+ MNQ breaks.

## Probability of passing within N trading sessions (champion, starts 2017-2026)

| Plan | MNQ | Overall pass | 1 day | 2 days | 3 days | 5 days | 10 days | 20 days | Median | Cost per funded |
|---|---|---|---|---|---|---|---|---|---|---|
| Topstep 50K | 1 | 81.8% | 0 | 0 | 0 | 0.08% | 0.7% | 3.5% | 91 | $458 |
| Topstep 50K | 3 | 39.0% | 0 | 0.04% | 0.3% | 1.4% | 7.3% | 19.3% | 21 | $339 |
| Topstep 50K | 6 | 25.8% | 0 | 0.16% | 0.8% | 2.8% | 9.6% | 19.1% | 13 | $364 |
| Topstep 50K | 12 | 15.1% | 0 | 0.24% | 0.9% | 2.5% | 7.0% | 11.9% | 11 | $493 |
| Topstep 50K | 40 | 4.6% | 0 | 0.08% | 0.3% | 0.6% | 2.0% | 3.8% | 12 | $1,226 |
| Topstep 150K | 2 | 82.0% | 0 | 0 | 0 | 0 | 0 | 1.0% | 132 | $1,756 |
| Tradeify Growth 50K | 1 | 82.1% | 0.04% | 0.1% | 0.2% | 0.6% | 1.6% | 4.5% | 84 | $177 |
| Tradeify Growth 50K | 5 | 35.3% | 3.3% | 6.6% | 9.6% | 15.3% | 25.2% | 33.3% | 6 | $411 |
| Tradeify Growth 50K | 8 | 31.1% | 6.3% | 11.9% | 16.3% | 22.7% | 29.5% | 31.1% | 3 | $467 |
| Tradeify Growth 50K | 15 | 23.8% | 7.9% | 13.8% | 17.7% | 21.4% | 23.6% | 23.8% | 2 | $609 |
| Tradeify Select Flex 50K | 1 | 78.0% | 0 | 0 | 0 | 0 | 0 | 1.7% | 101 | $223 |

(Full grid: `data/mb/research/speed12.csv`, 9 plans x 13 contract sizes; expected attempts = 1 / pass rate.)

## Fastest credible alternative

Topstep 50K at 2-3 MNQ with the $450-per-MNQ evaluation daily stop, restarting after a failure: **median 31-47
trading sessions to a funded account (about 6-10 weeks), 19-31% funded within 20 sessions, $295-334 average cost per
funded account.** The Tradeify Growth high-contract route reaches a pass in 1-2 days about 12-14% of the time, but
at Tradeify the bot cannot run from a Mac and cannot also be used at Topstep, and its funded payouts are the
smallest of all plans (0.9 payouts per funded account).

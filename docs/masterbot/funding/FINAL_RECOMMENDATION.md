# Final recommendation: rapid funding and recurring payouts (2026-12-06)

Paper only. Nothing bought, live trading off, the frozen Noise champion and the running IBKR paper bot untouched.
All numbers are backtests on QQQ 1-minute data priced as MNQ at today's contract value, on 2016-2026 data that has
already been examined; the forward paper test from Monday 7 December is the only unseen data.

## Verdict: NO-GO for buying evaluations now; GO for paper and forward testing from Monday

The plan below is the best route the data supports, but three things block a purchase today:
1. Kelvin's gate is not met on its lower bounds: Topstep 50K funded survival at 120 sessions is 73% (bootstrap band
   47-86%), under the 60% floor at the low end; with the evaluation daily stop 68% (46-86%).
2. Results swing with how old prices are scaled: in "dollars of the day" every five-account route is about flat.
   Only forward trading at today's prices settles this.
3. The bot cannot run on Live Funded capital at any of the three firms, and the TopstepX connection has never placed
   an order.

## The 12 questions

1. **Best prop firm?** **Topstep.** Official Mac-native API, 5 Express Funded accounts, copying across own accounts
   allowed, the best backtest EV at 50K. Tradeify is close on numbers but bans the same bot at other firms and has no
   Mac API; Vest Markets allows no API trading at all and is not CME.
2. **Account type and size?** **Topstep 50K Trading Combine** (Standard path, $49/month + $149 activation), Standard
   payouts. Cheapest per funded account and fastest to pass at every contract size.
3. **Can we pass within 1-2 days?** **No, not realistically.** Topstep needs at least 2 days and a 55% consistency
   rule; the strategy averages $45 per day per MNQ.
4. **Probability?** Topstep: at most **0.24%** within 2 days (any size), 2.8% within 5 days, 20% within 20 days, and
   0% in 1 day (not allowed). Tradeify Growth (1-day allowed): at most 8% in 1 day and 14% in 2 days, with 76% of
   attempts failing.
5. **Strategy and contract size?** The frozen Noise champion, unchanged (no challenger, R:R, stop or walk-forward
   variant credibly beat it; ORB stays in shadow). **Evaluation: 2 MNQ, no new trades after +$450 per MNQ in a day
   (3 MNQ for the fastest route). Funded: 1 MNQ, keep $2,000 in the account after every payout.**
6. **Cost of five funded accounts?** About **$1,700-2,200** in Combine fees and activations in year one on the
   recommended rolling route (mean first-year fees $2,048 incl. the API); about $300-450 per funded account.
7. **How quickly all five?** Median **56 trading sessions (about 11 weeks)**; 94% within 120 sessions (bootstrap
   median 60, band 51-75).
8. **First payout?** A median **108 sessions (about 5 months)** after starting; about 43 sessions after an account
   is funded.
9. **Realistic combined monthly payouts?** About **$1,200 a month net on average in year one** (bootstrap
   $350-1,360); $1,000+ in about half of the simulated years, $2,500+ in 11%, $5,000+ in none. $10,000-$20,000 a month
   is not reachable with five accounts and this strategy.
10. **Can the bot trade actual live funded accounts?** **No.** Topstep does not allow the API on Live Funded;
    Tradeify does not address bots on Elite Live (written confirmation needed); Vest allows no API.
11. **Continuous operation with minimal manual work?** Mostly, in evaluation and Express Funded: the five-account
    manager handles modes, sizing, rules, suspension and payout flags (10 tests pass). Manual: buying/replacing
    accounts, requesting payouts on Topstep's site, IB Gateway weekly login, and any Live Funded account.
12. **Ready to proceed?** **Technically: partly** (IBKR paper running; TopstepX untested; manager not yet wired to a
    broker). **Statistically: not yet** (lower bounds below the gate; no unseen data yet).

## Why 2025 attempts failed (and what fixes it)

- Attempts started January-March 2025 hit a **+$3,618 day on 9 April 2025** (1 MNQ). Topstep's 55% consistency rule
  then raised the target to $6,578; without that rule all of them would have passed.
- Attempts started April-November 2025 ran into the **worst 9-month stretch since 2016** (May 2025-January 2026:
  -$3,147 per MNQ, 159 trades, -0.04R average; bottom 1.5% of all 9-month windows), deeper than the $2,000 loss limit.
- Not caused by sessions, entries or exits (exit mix unchanged); weakest on mid-volatility days (-0.08R); typical
  risk per trade rose to $501 (25% of the 50K loss limit) from $405 in 2024.
- The evaluation daily stop ($450 per MNQ, chosen on 2017-22) lifts 2025 starts from 3% to 36% and the overall pass
  rate to 88.7% (2023-26: 83% vs 74%). Nothing tested fixes the drawdown stretch itself.

## Next steps (no purchase without Kelvin's approval)

1. Sunday after 3 PM PT: IB Gateway login if asked, then the IBKR order test (MASTER_BOT_DEPLOYMENT.md).
2. Monday on: forward paper trading (IBKR real MNQ + the master-bot virtual books, including the virtual Topstep 50K book).
3. Ask Topstep in writing: API copying to five own XFAs; what happens to bot accounts on a Live call-up.
4. Review after 25 forward trades (about 5 weeks). If the champion stays above the pre-registered 5th-percentile
   path, Kelvin decides on the first $49 50K Combine + $14.50 API, which also unlocks the free Practice account to
   test the TopstepX connection before any real evaluation is traded.

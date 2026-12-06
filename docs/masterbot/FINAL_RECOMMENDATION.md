# Final recommendation: master trading bot (2026-12-06)

Paper only. Nothing bought, live trading off, the frozen champion and the running IBKR paper bot untouched. All
numbers are backtests on QQQ 1-minute data used as an ETF proxy for MNQ (futures costs, 1 MNQ, today's contract
value) unless stated. **2016-2026 has all been examined before**; the only genuinely unseen data starts with the
forward test on Monday 2026-12-07.

## Executive summary: the 16 questions

1. **Is the Noise Champion still the strongest strategy?** Yes. 2,562 trades 2016-2026, +0.060R per trade (t 4.81, 90%
   CI +0.040 to +0.080), PF 1.32, $71,459 per MNQ, max DD -$5,058; as strong on 2023-26 (+0.066R, t 3.18) as on
   2016-22; beats 200 random-direction runs; survives 3x costs and 2-minute delays; 10 of 11 years positive. None of
   42 challengers (confirmations, stops, R:R 1:0.5-1:5, trailing, partials, time exits, regime skips) beat it.
2. **Has ORB independently passed validation?** Partly. Of 78,400 ORB configurations on 16 instruments, one
   MNQ-tradable family passes the 2016-22 gate: QQQ 60-minute breakout in the gap direction (+0.171R, t 3.51, BH q
   0.012). On 2023-26 it is positive but not significant (+0.082R, t 1.31; 2025 lost money), and it takes the same
   direction as the champion 94% of the time. Status: frozen challenger, **forward shadow only**.
3. **Does combining both improve profitability?** No. Combined: $74,816 vs $71,459 over 11 years, but lower Sharpe
   (1.39 vs 1.45), deeper drawdown (-$6,554 vs -$5,058), worse on 2023-26 ($22,670 vs $26,037), and much worse Topstep
   funded survival (50K: 37% vs 73%).
4. **Which instruments perform best?** Only the Nasdaq-100 (QQQ / MNQ / NQ). SPY/MES weak and fading; IWM, DIA, gold,
   silver, oil, bonds, FX (EUR, GBP, JPY), crypto (BTC, ETH, SOL) and the 10 large stocks show no credible edge in any
   session.
5. **Which market conditions should be avoided?** None reliably: the champion is positive in every trend and
   volatility regime in both periods. Its weakest days are small-gap days (gap < 0.25%; ~0R on 2016-22) and abnormal
   days, but skipping them failed validation. Avoid trading outside the New York cash session, and avoid crypto, FX and
   non-Nasdaq markets with these strategies.
6. **Which Topstep account size is best?** **50K with 1 MNQ**: pass 81.7%, 120-day funded survival 72.8%, EV +$2,249 per
   attempt after all fees, cheapest ($49/month). 100K/150K pay more per success but survive less (55% / 53% at the
   size that maximises EV; 150K with 2 MNQ is the alternative: 81.9% / 74.1% / +$4,349, but $199/month).
7. **Which futures contracts?** **MNQ.** NQ is 10x larger: a typical champion stop on NQ is ~$4,500, more than the 50K
   MLL. MES is the only other candidate and it is weak.
8. **Optimal risk per trade?** Fixed **1 MNQ** (~$450 typical risk, 22% of the 50K MLL). Fixed $25-$300 caps do not
   work (they skip 77-100% of trades); risk as a share of the remaining loss allowance passes far less often.
   Personal account: 2% of equity, which needs about $25,000+.
9. **Estimated challenge pass probability?** 81.7% (50K, 1 MNQ). Bootstrap 90% CI 55-83%. Random direction 22%. With
   dollars of the day (no price scaling) 61.7%. Attempts started in 2025 almost all failed (3%), so a bad year can
   sink it.
10. **Estimated funded survival?** 50K/1 MNQ: 79% at 30 days, 76% at 60, 74% at 90, **73% at 120** (90% CI 47-86%),
    68% at 180.
11. **Estimated payout probability?** 87% of funded accounts reach a first payout, 64% two or more; per attempt 71%
    get a first payout. Mean paid per funded account $3,421; 60% of attempts net money after fees.
12. **Realistic daily, weekly, monthly profits?** About **$26 per trading day per MNQ** on average (2016-26; $29 in
    the last 12 months), i.e. ~$130 per week and ~$550 per month per MNQ, with drawdowns of $5,000-$9,000 per MNQ
    possible. A $50,000 account at 2% risk averaged ~$48/day, $241/week, $1,012/month over the last 12 months (backtest).
    **$100/day needs ~4 MNQ and ~$60,000; $200/day or $1,000/week needs 7-8 MNQ and over $100,000.**
13. **Can the bot connect to Topstep compliantly?** Yes, in principle: bots are allowed through the TopstepX (ProjectX)
    API, $14.50/month, from Kelvin's own computer only (no VPS/cloud), not on Live Funded accounts. A draft adapter
    with those guards exists but has never touched a real account (needs a paid Combine + API).
14. **Technically ready for paper trading?** Yes for IBKR paper (running since Dec 5, rehearsal matched the backtest
    trade for trade) and for the master bot's virtual books (ready to start Dec 7). Not yet verified: an IBKR paper
    order place/cancel on an open market (Sunday after 3 PM PT), and any TopstepX connection.
15. **Statistically ready for a Topstep challenge?** **Not yet (NO-GO under Kelvin's Dec 1 gate).** The point
    estimates pass every gate criterion, but the 90% CI of funded survival reaches 47% (< 60%), dollars-of-the-day EV
    is only +$24, a whole start year (2025) failed, and all of it is on data already examined. Decide after the
    pre-registered forward milestones (25, 50, 100 trades) on unseen data.
16. **What remains unresolved?** See below.

## What to do now

1. Keep the IBKR paper bot running unchanged; start the master-bot virtual books (`PAPER_TRADING_REPORT.md`).
2. Sunday after 3 PM PT: run the IBKR order place/cancel check (`IBKR_DATA_VALIDATION.md`).
3. Review at 25 / 50 / 100 forward trades. If the champion stays above the backtest's 5th percentile and the
   Topstep virtual 50K book behaves like the simulation, consider (Kelvin's decision, costs money) a $49 50K Combine +
   $14.50 API, trading first on the free Practice account.
4. Leave ORB in shadow until >= 100 forward ORB trades show it adds to the champion.

## Unresolved / blockers

- No free CME intraday futures data: every futures result uses QQQ/ETF proxies (and HistData CFDs for sessions).
  IBKR real-time CME data needs a funded live account and a paid subscription (not bought).
- IBKR paper order test waits for an open market; IBKR historical requests timed out on the weekend.
- TopstepX adapter unverified against a real account.
- FX pairs USD/CHF, AUD/USD, USD/CAD were not tested (no free intraday data downloaded); the three tested pairs failed.
- Archiving the other Alpaca paper strategies on the cloud VM needs a redeploy; this session has no Google Cloud
  credentials, so they still run there (they never trade real money). Command and flags: `MASTER_STATUS.md`.
- The master-bot dashboard tab and `/api/masterbot` are in the code but not deployed to the cloud dashboard (same reason);
  they work in the local dashboard on the Mac.
- Win rate is 42% (champion), far from the 70% preference; that is the nature of this trend strategy (avg win 1.85x
  avg loss), and raising it with tighter targets lowers profit (`RISK_REWARD_OPTIMIZATION.md`).

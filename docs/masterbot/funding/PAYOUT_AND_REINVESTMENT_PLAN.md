# Payout and reinvestment plan (2026-12-06)

Lifecycle: Evaluation -> Pass -> Funded -> Payout -> Maintain -> Scale -> Repeat. Topstep 50K, champion, backtest
2017-2026 at today's contract value; every number is historical simulation, not a forecast.

## Rules of the engine (implemented in `qt/masterbot/accounts.py`)

| Question | Answer from the simulations |
|---|---|
| When to request a payout | As soon as eligible: 5 winning days of $150+ since the last payout (Topstep Standard path). Waiting longer did not raise total payouts. Payout requests stay manual on the firm's site; the bot flags them. |
| How much to withdraw | min(50% of the balance, the $2,000 cap, balance minus $2,000). |
| Balance to leave untouched | **$2,000 on 50K (one full loss limit).** Survival at 120 sessions: 77% with $2,000 kept vs 20% when withdrawing the maximum. |
| How much of each payout to reinvest | **30%** into replacement Combines while (a) the research EV per attempt is positive and (b) the forward test is on track; the rest is income. A replacement 50K Combine costs about $300-450 per funded account (RAPID_EVALUATION_OPTIMIZATION.md). |
| Maintain or buy new? | **Maintain.** A funded 50K account at 1 MNQ pays about $3,700 in its first year; a new one costs ~$300-450 and 6-10 weeks. Keep every live account; buy only to replace a failed one. |
| When to replace a failed account | Only if all three hold: EV per attempt still positive, forward results above the pre-registered milestones, and the 30% reinvest budget covers the cost (`replace_decision`). Never after a breach caused by a bug or rule problem until it is fixed. |

## Monthly net payouts: what is realistic (5 accounts, first year)

| Set-up | Mean net / month | P(month avg >= $1,000) | >= $2,500 | >= $5,000 | >= $10,000 / $15,000 / $20,000 | Lose every account in the year |
|---|---|---|---|---|---|---|
| **Route B: 5 x 50K, eval 2 MNQ + stop, funded 1 MNQ, rolling** | **$1,188** | **50%** (bootstrap 17-57%) | 11% | 0% | 0% | 5.5% |
| 5 x 50K, eval 3 MNQ + stop, funded 1 MNQ, all at once | $1,248 | 54% | 13% | 0% | 0% | 28% |
| 5 x 100K, eval 2 / funded 2 MNQ | $1,135 | 41% | 20% | 7% | 0% | 54% |
| 5 x 150K, eval 3 / funded 2 MNQ | $1,261 | 47% | 22% | 7% | 0% | 29% |
| 5 x 150K, eval 2 / funded 3 MNQ | $466 | 29% | 11% | 5% | 0% | 53% |

- **$1,000 a month** is about a coin flip in year one with five 50K accounts at 1 MNQ.
- **$2,500 a month** needs more risk per account; every set-up that tries it raises the chance of losing all accounts
  to 29-54%.
- **$5,000-$20,000 a month is not reachable** with five accounts and this strategy in any tested set-up (0-7% for
  $5,000; 0% for $10,000+). The strategy averages $45 per trading day per MNQ; $10,000 a month net needs roughly
  11-12 MNQ trading every day across the five accounts with no account lost, which the $2,000-$4,500 loss limits
  do not allow, and Topstep payout caps ($2,000 / $3,000 / $5,000 per payout) also bind.
- These figures are before tax and assume Topstep's 90% split and the current fees.

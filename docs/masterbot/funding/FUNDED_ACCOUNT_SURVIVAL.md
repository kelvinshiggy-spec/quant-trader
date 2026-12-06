# Funded account survival and payouts (2026-12-06)

Topstep Express Funded, after a passed Combine; champion trades; payouts requested as soon as eligible
(5 winning days of $150+, up to 50% of the balance, cap $2,000 on 50K), keeping a cushion above the loss floor.
Settings chosen on 2017-22 starts and reported on 2023-26 starts (`fastpass.py`, funded_grid.csv).

## Topstep 50K funded settings (all starts; 2023-26 in brackets)

| Funded MNQ | Cushion kept | Alive at 120 sessions | Reaches a first payout | Median sessions to first payout | Payouts per funded | Paid per funded (1st year) |
|---|---|---|---|---|---|---|
| 1 | $0 (withdraw the max) | 20% (13%) | 78% | 25 | 2.25 | $1,911 |
| 1 | $1,000 | 45% (32%) | 77% | 26 | 3.35 | $2,842 |
| **1** | **$2,000 (= loss limit)** | **77% (92%)** | **73% (64%)** | **43 (71)** | **4.28** | **$3,661 ($2,558)** |
| 1 | $3,000 | 78% (95%) | 70% | 62 | 3.82 | $3,302 |
| 2 | $2,000 | 21% | 35% | 22 | 2.21 | $2,798 |
| 3 | $2,000 | 15% | 28% | 16 | 1.81 | $2,876 |

**Funded mode = 1 MNQ on 50K, keep $2,000 (one full loss limit) in the account after every payout.** After the first
payout Topstep moves the loss floor to $0, so a balance kept at $2,000 or more means the account can absorb one bad
stretch. Withdrawing everything allowed survives only 20% of the time.

Other sizes (1st year, 1 MNQ per $50K of loss limit): 100K at 2 MNQ alive 55% at 120 sessions, 150K at 2 MNQ alive
74%, 150K at 3 MNQ 78% (smaller first-year payouts relative to fees).

## What limits survival

- The 2025-type stretch: May 2025 - Jan 2026 lost $3,147 per MNQ (worst 9 months in 10 years except 2016), deeper
  than the 50K loss limit. A funded account at 1 MNQ that had not yet built a cushion did not survive it.
- Correlation: five accounts on one strategy fail together if they started together (FIVE_ACCOUNT_SIMULATION.md).
- Live call-up: Topstep may move an account to Live Funded at its discretion; the API is not allowed there, so the bot
  must stop on that account (LIVE_AUTOMATION_COMPATIBILITY.md).

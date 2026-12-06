# Topstep validation: rules, fees, simulator (spec section 9)

Source: help.topstep.com, read 2026-12-06 (URLs in `qt/core/config/firms/topstep.json`). Nothing bought.

## Trading Combine (Standard path) vs Express Funded vs Live Funded

| | Combine 50K | Combine 100K | Combine 150K |
|---|---|---|---|
| Profit target | $3,000 | $6,000 | $9,000 |
| Maximum Loss Limit (EOD trailing, stops trailing at the start balance) | $2,000 | $3,000 | $4,500 |
| Breach | real time, intraday | same | same |
| Daily loss limit | none on the standard plan (optional DLL plans exist) | same | same |
| Consistency | best day <= 55% of total profit | same | same |
| Minimum trading days | 2 | 2 | 2 |
| Max position | 5 NQ / 50 MNQ | 10 / 100 | 15 / 150 |
| Monthly fee until passed | $49 | $99 | $199 |
| Activation after passing | $149 | $149 | $149 |

| Express Funded (XFA) | 50K | 100K | 150K |
|---|---|---|---|
| MLL | $2,000 (locks at $0 profit; after a payout the floor is $0) | $3,000 | $4,500 |
| Starting size limit (scaling plan) | 20 MNQ | 20 MNQ | 30 MNQ |
| Payout | after 5 winning days of >= $150; 50% of profit, capped | cap $2,000 | cap $3,000 | cap $5,000 |
| Minimum payout | $125 | | |
| Split | 90/10 | | |
| API | allowed | | |

**Live Funded:** discretionary call-up by Topstep; Live starts with 20% of the XFA balance; **the API is not allowed on
Live**, so the bot would have to stop there.

Other rules that bind the bot: flat by 3:10 PM CT; no HFT; no exploiting simulator fills; no full-size positions into
scheduled major news; orders only from the trader's own device (no VPS/VPN/cloud); API $29/month ($14.50 with code
`topstep`); free 150K Practice account while any Combine is active.

## Simulator validation

- `qt/masterbot/topstep_sim.py` (per-trade sizing: fixed contracts, fixed $ risk, or a share of the remaining loss
  allowance) reproduces the older `qt/core/propsim.py` exactly on the same trade list (same pass rate, days and EV
  for 1 MNQ fixed sizing).
- Breach is checked trade by trade on the intraday adverse excursion (MAE), not only on closed P&L.
- The MLL trails the end-of-day balance and stops at the start balance; after the first XFA payout the floor is $0.
- Consistency is applied when the target is reached (best day <= 55% of total).
- Fees: monthly fee per started month in the Combine, activation on passing, API for every month traded.
- Tests: `tests/test_masterbot.py` (target/breach/consistency/fees on synthetic paths).

## Not modelled / unverified

- Topstep's exact intraday breach price (we use the bar extreme against the position, which is conservative).
- Discretionary Live call-up (modelled as staying in XFA).
- Payout processing delays.
- Optional DLL plans are tested only as a sensitivity (DLL = half the MLL).

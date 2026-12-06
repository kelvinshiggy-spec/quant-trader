# Master bot deployment: five accounts, three modes (2026-12-06)

Paper only. `live_trading` is false everywhere, no account is purchased or connected, and every account in
`qt/masterbot/config/accounts.json` is disabled until Kelvin approves it.

## Architecture

```
frozen champion signal (qt/core/runner.py, QQQ 1-minute, unchanged)
        |
        v
master signal -> qt/masterbot/accounts.Manager  (one signal, five accounts)
        |            - mode per account: evaluation | funded | live_funded
        |            - per-account contracts from the profile; evaluation daily profit stop
        |            - duplicate-order prevention (order_ref = signal id : account id)
        |            - no opposite positions across accounts (hedging ban)
        |            - suspend when the remaining loss allowance < 1.25 x the trade's risk
        |            - real-time loss-limit check, EOD trailing floor, 55% consistency, 2 minimum days
        |            - payout eligibility + cushion, events: passed / payout_ready / suspended / failed
        |            - kill switch, stale-data guard, firm flat-time guard
        v
broker adapters: TopstepX/ProjectX (qt/projectx/adapter.py, draft, practice-only, refuses cloud)
                 IBKR paper (qt/ibkr/adapter.py, running on Kelvin's Mac)
```

## Operating modes

| Mode | Topstep 50K setting | Why |
|---|---|---|
| Evaluation | 2 MNQ (3 MNQ for the fastest route), no new entries after +$450 per MNQ in a day | fastest sustainable pass (RAPID_EVALUATION_OPTIMIZATION.md) |
| Funded | 1 MNQ, keep $2,000 after every payout, request payouts when eligible | best first-year payouts with 77% survival (FUNDED_ACCOUNT_SURVIVAL.md) |
| Live Funded | bot stopped (0 contracts) | Topstep does not allow the API on Live Funded |

## Built and tested

- `qt/masterbot/accounts.py` + `config/accounts.json`: manager, modes, rules, replication, payout tracking,
  replacement economics. `tests/test_accounts.py`: 10 tests pass (safe defaults, no duplicates, no hedging,
  live/kill/flat-time/stale-data blocks, suspension near the loss limit, real-time breach, pass with consistency,
  live-funded stop, payout with cushion, replacement rule).
- Research engines: `fastpass.py`, `fastpass2.py`, `fastpass3.py`, `speed12.py`, `noise_research.py`, `diag2025.py`,
  `firms_funded.py`; all results in `data/mb/research/`.

## Not built / not verified

- The manager is not yet wired to the running IBKR runner or to a TopstepX account. Wiring it to TopstepX needs a
  Practice account, which Topstep only gives while a Combine subscription is active ($49 + $14.50 API: Kelvin's
  decision).
- The TopstepX adapter has never placed an order. Payout requests stay manual on Topstep's site.
- Automatic reconnection and position reconciliation exist in the IBKR runner; the TopstepX equivalents are drafts.

## IBKR paper for Monday (checked on the Mac, read-only, 6 Dec 05:37 UTC)

- Bot running since Sat 13:48 PT (`qt.local`, caffeinate), IB Gateway 10.53 listening on 4002, connected to paper
  account DUR417331, heartbeat ok, `LOCAL_BOTS=ibkr`, `IBKR_ORDERS=true`, no positions, no errors since 13:52 PT.
- Gateway logged IBKR's Saturday-night connectivity loss at 21:14 PT (normal weekend maintenance).
- Never tested: an order on an open market (the weekend test was skipped: no quote).

Kelvin, Sunday after 3 PM PT:
1. Look at IB Gateway: if it asks you to log in, log in (paper).
2. In Terminal: `cd ~/quant-trader && .venv/bin/python -m qt.masterbot.ibkr_verify data-local/masterbot_ibkr_verify_2.json`
   (places one far-away test order and cancels it; it cannot fill).
3. Leave the bot window open; it trades by itself from Monday 9:30 AM ET.

## Data validation (section 8)

| Check | Result |
|---|---|
| Real MNQ prices (free Yahoo MNQ=F, Kelvin's Mac) vs QQQ proxy, last 49 champion trades | 47 of 49 win/loss agree, correlation 0.977; exact 1-minute subset (17 trades) correlation 0.992, MNQ $2,127 vs proxy $1,859; 5-minute subset MNQ about 12% lower (bar-open approximation) |
| Costs | half spread + 1-tick stop slippage + $1.22 round turn per MNQ; 2x costs and a 2-bar delay still positive (NOISE_CHAMPION_RETEST.md); five-account route B at 2x costs: $12,050 / year |
| Monte Carlo / block bootstrap | 20-session block bootstrap on every prop result above |
| Adverse conditions | 2025 stretch, dollars-of-the-day pricing (pessimistic: routes go flat) |
| Look-ahead / overfitting | choices made on 2017-22 or prior years only; champion frozen; 2016-2026 is not an untouched holdout; the forward test from Monday 7 Dec is the only unseen data |

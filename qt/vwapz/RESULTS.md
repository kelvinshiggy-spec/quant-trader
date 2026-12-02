# VWAP + Z-score mean reversion (MNQ / MES / MGC proxies): FAIL, not integrated (2026-12-02)

Protocol: `PROTOCOL.md` (pre-registered). 192 variants per instrument on DEV 2017-22, HOLDOUT 2023-26 run once.
Costs: half a futures tick per side, +1 tick on stops, $1.24 per micro round trip. 1 micro per trade.

| Instrument | DEV variants with Sharpe > 0 | Best DEV (>= 300 trades) | HOLDOUT of that variant | Plain version (z 2, exit at VWAP, 2-sigma stop) HOLDOUT |
|---|---|---|---|---|
| MNQ (QQQ) | 57 / 192 | Sharpe 0.52, PF 1.29, +$1,363 | **Sharpe -0.17, PF 0.94, -$587** | PF 0.89, -$8,225 |
| MES (SPY) | 11 / 192 | Sharpe -0.18 (none positive with >= 300 trades) | Sharpe -1.07, PF 0.77, -$3,830 | PF 0.71, -$12,124 |
| MGC (GLD) | 0 / 192 | Sharpe -0.10, PF 0.98 | Sharpe -0.24, PF 0.94, -$1,185 | PF 0.91, -$4,012 |

Filters that helped on DEV (MNQ only): range regime (price inside the noise area), low-volatility days, midday.
None of it held up out of sample.

## Integration test (HOLDOUT 2023-26), Noise Area improved alone vs + MNQ mean reversion
| | Net (1 MNQ) | PF | Sharpe | Max DD | Topstep pass | Topstep funded 120d | Tradeify pass | Tradeify funded 120d |
|---|---|---|---|---|---|---|---|---|
| Noise Area improved | $18,792 | 1.47 | 1.44 | -$3,205 | 39% | 11% | 29% | 21% |
| Noise + VWAP-z MR | $18,204 | 1.39 | 1.33 | -$3,696 | 36% | 4% | 28% | 2% |
Adding it lowers every risk-adjusted number, so it is not integrated (per the pre-registered rule).

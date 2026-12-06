# IBKR verification (spec section 5)

Run on Kelvin's MacBook Pro next to IB Gateway 10.53 with `qt/masterbot/ibkr_verify.py` (clientId 51; the running
paper bot is clientId 17 and was not touched). Paper account DUR417331 (Simulated Trading, port 4002). No market or
marketable order was ever sent. The full JSON stays on the Mac (`~/quant-trader/data-local/masterbot_ibkr_verify.json`).

| Check | Result (2026-12-06, weekend, CME closed) |
|---|---|
| Gateway connection | OK, 0.4 s |
| Paper account check | OK: DU account, port 4002 (the tool refuses anything else) |
| Contract specs (MNQ, NQ, MES, ES, MYM, YM, M2K, RTY, MGC, GC, MCL, CL, M6E, 6E) | read OK: front months, multipliers, ticks, trading hours |
| Margins (what-if orders, nothing placed) | OK for 13 contracts, e.g. MNQ $5,923, MES $3,285, MYM $1,725, M2K $1,245, MGC $4,395, MCL $1,875, NQ $59,232, ES $32,847 initial |
| Market data permission | delayed data only (market data type 3, as on Dec 5); no real-time CME subscription |
| Historical bars (MNQ, EURUSD, small request) | **timed out** (45 s) on the weekend |
| Order placement + cancellation (BUY 1 MNQ LIMIT 50% below market, then cancel) | **not tested yet**: CME closed. Re-run after Sunday 5 PM CT (3 PM PT) |
| Reconciliation of positions before/after the order test | waits for the order test |
| Automatic reconnection | OK, 0.5 s |
| Running bot | not touched (separate clientId) |

## Data used in this study (labels)

| Data | Source | Label | Used for |
|---|---|---|---|
| QQQ, SPY, IWM, DIA, GLD, SLV 1-minute 2016-2026 | Alpaca SIP (free) | **ETF proxy** for MNQ, MES, M2K, MYM, MGC, SIL | all backtests |
| 10 stocks, 7 more ETFs 1-minute | Alpaca SIP | actual stock/ETF data | instrument tests |
| BTC/ETH/SOL 1-minute 2021+ | Alpaca crypto | actual spot | sessions |
| BTC/ETH/SOL 5-minute | Binance public archive (on the Mac) | actual spot, true taker volume | sessions |
| Nasdaq-100 and S&P 500, WTI, gold, EURUSD/GBPUSD/USDJPY 1-minute -> 5-minute | HistData (free, on the Mac) | **CFD / spot FX**, not futures | sessions |
| MNQ=F etc. daily | Yahoo (on the Mac) | actual futures, daily only | proxy checks |
| CME futures intraday | not available for free | | |

**No actual CME intraday futures data was used**, because none is free: IBKR historical futures bars need a market
data subscription on a funded account (CME real-time L1 non-pro $1.55/month needs a live account with >= $500), and the
historical request timed out on the delayed paper feed. The QQQ-to-MNQ mapping was checked against the IBKR paper
rehearsal of Nov 17-Dec 4 2026 (13 sessions matched the backtest trade-for-trade, Dec 5).

## Exact blockers

1. **Order place/cancel on IBKR paper**: needs an open market. Next step: run
   `cd ~/quant-trader && .venv/bin/python -m qt.masterbot.ibkr_verify data-local/masterbot_ibkr_verify_2.json`
   on Sunday after 3 PM PT (it cancels its own order; it cannot fill).
2. **Real-time and historical CME data**: costs money (Kelvin's decision; not bought).
3. **Paper fill realism**: IBKR paper fills are simulated top-of-book; unchanged from Dec 4.

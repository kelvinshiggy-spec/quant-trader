# Session x strategy comparison (spec section 22)

Mean net R per trade, 2016-22 / 2023-26 (examined before). Source: `GLOBAL_SESSION_BACKTEST.md`.

## Nasdaq-100 (the only market with an edge)

| Session | Noise rules, QQQ 1-min | Noise rules, NSX CFD 5-min | Best ORB cell, NSX CFD (selected on 2016-22) |
|---|---|---|---|
| sydney | n/a (US ETF closed) | +0.010 / -0.009 | +0.108 / +0.259 (t 1.5 DEV: not significant) |
| tokyo | n/a | -0.031 / +0.011 | +0.123 / +0.036 (passes DEV) |
| hong_kong | n/a | -0.035 / +0.034 | +0.141 / +0.114 (passes DEV) |
| london_open / london | n/a | +0.022 / -0.029; -0.022 / -0.019 | +0.174 / +0.035; +0.044 / +0.077 |
| asia_london_overlap | n/a | +0.005 / +0.021 | +0.117 / +0.015 |
| london_ny_overlap | n/a | -0.024 / -0.058 | +0.098 / +0.039 |
| ny_premarket | -0.150 / -0.200 | -0.001 / -0.027 | +0.123 / -0.027 |
| ny_open_hour | +0.038 / +0.052 | +0.009 / +0.024 | +0.011 / +0.031 |
| ny_morning | +0.033 / +0.062 | +0.009 / +0.011 | **+0.205 / +0.076 (passes DEV)** |
| ny_midday | -0.011 / +0.047 | +0.038 / +0.003 | +0.183 / +0.016 |
| ny_afternoon | +0.014 / -0.022 | -0.005 / +0.014 | +0.132 / +0.017 |
| ny_close_hour | +0.061 / -0.075 | +0.017 / -0.022 | +0.200 / +0.006 (passes DEV) |
| **ny_rth_full** | **+0.057 / +0.064 (frozen champion)** | +0.030 / +0.015 | **+0.243 / +0.142 (passes DEV)** |
| cme_overnight | n/a | -0.064 / +0.026 | +0.101 / -0.047 |
| cme_full_topstep | n/a | -0.027 / +0.032 | +0.126 / +0.074 |

"Best ORB cell" is the maximum of 126 cells per session, so its 2016-22 number is inflated by selection; read the
2023-26 column.

## Other markets

| Market | Noise (any session) | ORB (any session) |
|---|---|---|
| S&P 500 (SPY / SPX CFD) | SPY ny_rth_full +0.036 / +0.014; every other session <= 0 | no significant cell; best +0.23 / +0.14 (t 1.8) |
| Gold (XAUUSD) | <= 0 in every session except NY open hour (+0.046 / -0.058) | no significant cell |
| Oil (WTI CFD) | negative everywhere | no significant cell |
| EURUSD, GBPUSD | negative everywhere | negative everywhere |
| USDJPY | ~0 / negative | best London/NY overlap +0.153 / +0.077 (t 2.8, not significant after BH) |
| BTC | negative everywhere (Alpaca and Binance) | best Tokyo +0.153 / +0.033, not significant |
| ETH, SOL | strongly negative everywhere | strongly negative |

## Top 3 validated session/strategy/instrument combinations (spec request)

| Rank | Combination | Status |
|---|---|---|
| 1 | **Noise champion, Nasdaq-100 (QQQ signal -> MNQ), NY cash session 10:00-15:59 ET** | validated, frozen, paper trading |
| 2 | ORB 60-min gap+VWAP breakout, Nasdaq-100, NY morning (entries to 12:00) | passes 2016-22, 2023-26 consistent but not significant, 94% overlap with #1: forward shadow only |
| 3 | ORB 60-min gap breakout, Nasdaq-100, Hong Kong session | passes 2016-22 on the CFD, +0.114R (t 2.73) on 2023-26; single cell, CFD data only, needs MNQ overnight data: research only |

Only #1 is active. Nothing else meets "independently passes validation" on genuinely unseen data yet.

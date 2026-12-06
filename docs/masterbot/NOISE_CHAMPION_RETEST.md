# Noise Area champion: independent retest (spec section 3, Track A)

Research only. The frozen champion (2026-12-02 config, `qt/master/champion.py`) was not changed. It was re-implemented in
one engine (`qt/masterbot/engine.py`) that reproduces the original exactly: 2,562 trades, identical daily P&L.

**Data label:** Alpaca QQQ 1-minute SIP bars, 2016-01-04 to 2026-12-04, used as an **ETF proxy** for MNQ (41 NQ points
per QQQ dollar, $82 per QQQ dollar per MNQ). Futures costs (1 tick slippage each side + $1.22 commission per round
turn). $ figures are at today's contract value unless stated. No actual CME futures history was available for free.

**What is unseen:** nothing in 2016-2026. 2016-22 was the development period of every earlier study, 2023-26 was the
holdout of three earlier studies. Only data from 2026-12-07 on is genuinely unseen (forward paper test).

## Headline

| Period | Trades | Win rate | Mean net R | t | Profit factor | Net $ (1 MNQ) | Max DD |
|---|---|---|---|---|---|---|---|
| Full 2016-Dec 2026 | 2,562 | 41.7% | +0.060 | 4.81 | 1.32 | $71,459 | -$5,058 |
| 2016-22 | 1,661 | 40.2% | +0.057 | 3.66 | 1.31 | $45,693 | -$5,058 |
| 2023-26 (previously examined) | 898 | 44.3% | +0.066 | 3.18 | 1.35 | $26,037 | -$3,795 |
| Same, dollars of the day (no price scaling) | 2,562 | 40.9% | +0.060 | 4.81 | 1.32 | $34,656 | -$3,250 |

- 90% CI of mean R per trade (daily block bootstrap): **+0.040 to +0.080**.
- Random direction (200 runs, same entry times and exits): mean R +0.011, 95th pct +0.021; champion +0.060, p < 0.005.
- Avg win $274, avg loss -$148, realised reward:risk 1.85, break-even win rate 35%. Max 12 losses in a row.
- Monte Carlo (2,000 trade-order shuffles): median max DD -$5,780, 95th pct -$9,069, 99th pct -$10,867.
- 1-year block bootstrap: median +$6,313, 5th pct +$474, 95th pct +$13,732; P(losing year) 4.2%.
- Daily Sharpe 1.45.

## Stress tests

| Test | Trades | Mean R | PF | Net $ | Max DD |
|---|---|---|---|---|---|
| Costs x2 | 2,561 | +0.052 | 1.29 | $64,358 | -$5,392 |
| Costs x3 | 2,559 | +0.045 | 1.25 | $57,770 | -$6,234 |
| Fill 1 bar late | 2,567 | +0.054 | 1.31 | $67,675 | -$5,086 |
| Fill 2 bars late | 2,555 | +0.048 | 1.29 | $62,704 | -$5,313 |
| QQQ shares with ETF costs (per share) | 2,559 | +0.044 | 1.28 | $384/share | -$42/share |

Survives triple costs and two minutes of delay.

## Years and recent windows

| Year | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Mean R | -0.024 | +0.045 | +0.148 | +0.027 | +0.064 | +0.092 | +0.040 | +0.062 | +0.117 | +0.011 | +0.065 |
| Net $ | -930 | 2,063 | 19,176 | 1,945 | 6,400 | 6,941 | 10,098 | 7,604 | 7,326 | 3,183 | 7,653 |

10 of 11 years positive; walk-forward = per-year record because the rules have no refitted parameters.

| Window (to Dec 4 2026) | Trades | Win | Mean R | PF | Net $ | Max DD |
|---|---|---|---|---|---|---|
| Last 5 days | 3 | 33% | -0.180 | 0.22 | -$271 | -$339 |
| Last 10 days | 6 | 50% | +0.210 | 6.01 | +$1,769 | -$346 |
| Last 30 days | 34 | 47% | +0.085 | 1.67 | +$2,569 | -$1,079 |
| Last 90 days | 77 | 49% | +0.155 | 1.95 | +$5,813 | -$1,079 |
| Last 6 months | 113 | 46% | +0.106 | 1.55 | +$6,171 | -$1,734 |
| Last 12 months | 232 | 43% | +0.055 | 1.34 | +$7,227 | -$2,172 |

Windows under ~100 trades are noise (a 5-day window has 3 trades).

## Long vs short, hours, weekdays

- Long 1,296 trades +0.061R (t 3.96); short 1,266 trades +0.058R (t 2.98). Both sides work.
- Entry hour (ET): 10:00 +0.094R (984 trades), 11:00 +0.069, 12:00 +0.026, 13:00 +0.018, 14:00 -0.006, 15:00 +0.066.
- Weekday: Mon +0.038, Tue +0.072, Wed +0.053, Thu +0.043, Fri +0.092. No weekday is negative; no weekday filter is justified.
- Exit mix: signal exits 1,410 (-0.22R avg), stops 123, targets 245 (+1.49R), close 784 (+0.28R). The edge comes from
  trades that run to the target or the close; small signal-exit losses are the cost of the band rule.

## Regimes (definitions in `qt/masterbot/regime.py`; each label known before the open)

| Regime | Trades | Mean R | 2016-22 | 2023-26 |
|---|---|---|---|---|
| Bull / bear / sideways (close vs SMA20 vs SMA50) | 1,254 / 400 / 908 | +0.046 / +0.064 / +0.077 | +0.039 / +0.038 / +0.087 | +0.059 / +0.109 / +0.052 |
| High / mid / low volatility | 797 / 682 / 970 | +0.075 / +0.048 / +0.068 | +0.080 / +0.061 / +0.052 | +0.068 / +0.019 / +0.086 |
| Trending / ranging structure | 942 / 1,615 | +0.044 / +0.069 | +0.036 / +0.069 | +0.059 / +0.069 |
| Large / medium / small gap | 346 / 1,209 / 1,007 | +0.108 / +0.085 / +0.013 | +0.117 / +0.089 / -0.004 | +0.091 / +0.078 / +0.043 |
| Strong / weak opening momentum | 1,518 / 1,044 | +0.073 / +0.041 | | |
| Abnormal day (gap >= 2% or prior range > 2.5x normal) | 166 | +0.006 | | |
| FOMC / CPI / NFP days | 88 / 96 / 122 | -0.043 / +0.039 / +0.232 | | |

The champion is positive in every trend and volatility regime in both periods. Small-gap days are its weakest
(near zero 2016-22). Skipping small-gap days or abnormal days was tested as a challenger and failed (see below).

## Other instruments (same rules, never tuned on them)

| Instrument | Data | 2016-22 mean R | 2023-26 mean R | Verdict |
|---|---|---|---|---|
| QQQ as MNQ | ETF proxy | +0.057 | +0.066 | works |
| SPY as MES | ETF proxy | +0.037 | +0.014 | weak, fades |
| IWM as M2K | ETF proxy | +0.003 | -0.017 | no |
| DIA as MYM | ETF proxy | +0.001 | -0.001 | no |
| GLD as MGC | ETF proxy | -0.025 | +0.011 | no |
| SLV as SIL | ETF proxy | -0.035 | -0.014 | no |
| TLT, XLK, SMH, USO, FXE, FXY, UUP | ETFs, ETF costs | all <= 0 | mostly <= 0 | no |
| TSLA / NVDA / AMD | stocks, 2 bp costs | +0.063 / +0.027 / +0.036 | +0.020 / +0.009 / +0.001 | weak, fades; not Topstep-tradable |
| AAPL, AMZN, MSFT, META, GOOGL, AVGO, NFLX | stocks | -0.027 to +0.022 | -0.031 to +0.014 | no |
| BTC / ETH / SOL (sessions study) | Alpaca + Binance spot | negative in every session | negative | no |
| EURUSD, GBPUSD, USDJPY, XAUUSD, WTI, SPX CFD | HistData 5-min | <= 0 in every session | <= 0 | no |
| Nasdaq-100 CFD (NSXUSD) NY session | HistData 5-min | +0.030 (t 1.66) | +0.015 | weaker than QQQ 1-min (5-min bars, CFD spread) |

The edge is specific to the Nasdaq-100 during the New York cash session.

## Challengers (42 tested, pre-registered; Holm-corrected paired daily test vs champion on 2016-22)

None passed. Groups:
- Entry confirmations (price action, market structure, relative volume > 1): all worse on 2016-22 (t -1.5 to -2.3).
- Stops (1.0/1.5/2.5/3.0 bands, ATR 0.25/0.5, fixed 0.25%/0.5%, no stop): differences t -0.7 to +0.7, Holm p = 1.
- Reward:risk 1:0.5 to 1:5 (stop unchanged): 1:0.5 clearly worse; 1:1.75 to 1:5 a flat plateau around the champion's 1:1.5.
- Break-even at 0.5R / 1R, trailing 1R/1.5R/2R, 50% partial at 1R: none better.
- Time exits 14:00/15:00, morning-only, afternoon-only: worse.
- Regime skips (FOMC, CPI/NFP, abnormal, breakout day, small gap, trend-aligned only): none significant; several cut
  2023-26 profit.
- Walk-forward R:R (best R:R of all prior years, re-chosen each year 2018-26): $67,540 vs champion $70,327 same years.

**Verdict: the frozen champion stays unchanged.** Files: `data/mb/track_a.json`, `data/mb/noise_challengers.csv`,
`data/mb/challengers.json`, `data/mb/champion_trades_qqq_mnq.csv`, chart `charts/equity_drawdown_tracks.png`.

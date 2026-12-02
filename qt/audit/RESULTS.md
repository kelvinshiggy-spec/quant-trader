# Independent audit: why CRT+FVG and ORB+retest lose (2026-12-02)

Code: branch `claude/project-thread-b6c45u`, folder `qt/audit/`. Protocol written before the 2017-2023 results: `PROTOCOL.md`.
Parameters: frozen exactly as in `qt/daytrade/crt_orb.py`. Nothing was re-optimised. Budget: $0.

## Verdict
| Possible cause | Finding |
|---|---|
| **Implementation** | **Not the cause.** An independent rebuild (different code, written from the rules) matches the bot on **75,995 of 75,995 trades** (SPY/QQQ/GLD, 2017-2026). 60 random trades (30 per strategy) re-derived by hand from raw timestamped bars: **60/60 follow the rules** (`reconstruction_60_trades.md`). One latent crash on shortened days (no effect on results). |
| **Data** | **Not the cause.** Alpaca's history is the consolidated US tape (SIP). Bars match the raw prints. Minor quirk: about 5% of CRT limit fills were triggered by sub-penny prints that a real limit order would not get. Real trade prints confirm 97% of CRT limit fills and 92% of touched targets. |
| **Execution costs** | **Overstated about 5-10x for index ETFs, but fixing them doesn't create an edge.** The bot assumed 5.3 bps per round trip (about 0.25-0.43R per trade, because stops are only 0.11-0.24% wide). Real SIP quotes and trade prints show about 1-4 cents per round trip (about 0.3-1 bps). A strict realistic model (cross the measured spread, 1-cent stop slip, limits and targets need a 1-cent trade-through) costs 0.07-0.17R per trade. |
| **Strategy** | **The main cause.** CRT+FVG loses before any cost in every period and on every instrument. ORB+retest has a small gross edge on index ETFs, but it is unstable: net about zero in 2017-2023, positive in 2024-2026, and never statistically significant. |
| **Alpaca / infrastructure** | **Not limiting** for ETFs: commission-free, and measured fills are close to the quotes. Alpaca has no futures, so prop-firm futures need Tradovate/Rithmic/ProjectX. CME micro futures would not be cheaper: an ES/MES tick (0.25 pt) is about 0.6-1 bp, wider than SPY's 1-cent tick (about 0.2-0.4 bp), plus about $1.24 per round trip in commission. Gold futures (MGC) would be cheaper than GLD. |

**Neither strategy passes the pre-registered 2017-2023 validation (0 of 12 variants), with either cost model.**

## Gross edge vs. what survives execution (SPY+QQQ+GLD, 2017-2023, R per trade)
Each step adds one realistic execution assumption to the same setups (`qt/audit/decompose.py`).
| variant | bar prices (bot) | + cent grid | + cross spread | + stop slip 1c | + 1c trade-through (final) |
|---|---|---|---|---|---|
| ORB 15m retest-stop EOD | +0.196 | +0.179 | +0.072 | +0.040 | **+0.040** |
| ORB 15m mid-stop EOD | +0.115 | +0.108 | +0.042 | +0.026 | **+0.026** |
| ORB 15m mid-stop 2R | +0.044 | +0.040 | -0.011 | -0.026 | **-0.035** |
| ORB 5m retest-stop 2R | +0.022 | +0.014 | -0.057 | -0.084 | **-0.090** |
| CRT 60m/5m 2R | -0.003 | +0.024 | +0.001 | -0.016 | **-0.063** |
| CRT 15m/1m range | -0.066 | +0.017 | +0.016 | -0.074 | **-0.219** |

## Validation 2017-2023 (never used for these strategies), realistic costs
| | trades/day | win rate | net R/trade | PF | years positive | max drawdown (0.5% risk/trade) | pass |
|---|---|---|---|---|---|---|---|
| ORB+retest, 8 variants, SPY/QQQ/GLD | 1.8-1.9 | 19-36% | -0.11 to +0.017 | 0.84-1.02 | 0-43% | -62% to -86% | 0/8 |
| CRT+FVG, 4 variants, SPY/QQQ/GLD | 1.0-7.4 | 29-40% | -0.08 to -0.29 | 0.66-0.84 | 0-29% | -70% to -100% | 0/4 |
| ORB+retest, 40-symbol universe | 20-21 | 19-38% | -0.11 to -0.26 | 0.68-0.82 | 0-14% | about -100% | 0/8 |
| CRT+FVG, 40-symbol universe | 12-83 | 28-38% | -0.15 to -0.42 | 0.57-0.74 | 0% | -100% | 0/4 |

By instrument (ORB EOD variants, 2017-2023, net R): **SPY +0.085 to +0.152** (1 of 4 at p < 0.05 before multiple-test correction, the others p 0.08-0.12; positive in 4-5 of 7 years), QQQ +0.02 to +0.06, GLD -0.09 to -0.22.
By year, ORB was mostly negative 2017-2021 and strongly positive in 2022 (+0.26R) and 2023. The edge lives in trending years.

## 2024-2026 with realistic costs (the old test period, for comparison with the Alpaca results)
ORB+retest turns from PF 0.87 (old cost model) to **PF 0.97-1.14, net -0.02 to +0.09R**, with 7 of 8 variants positive. None is significant after correction (best Holm p 0.14). CRT stays negative (PF 0.73-0.85).

## Prop-firm replays (Topstep rules from secondary sources; each challenge starts on a real day, real sequence; risk 10% of max drawdown per trade)
| | $50K pass | $100K pass | $150K pass | coin-flip baseline ($50K) |
|---|---|---|---|---|
| ORB 15m mid 2R, 2017-2023 | 12% | 4% | 5% | 18% |
| ORB 15m mid 2R, 2024-2026 | 24% | 14% | 16% | 12% |
| ORB 15m retest EOD, 2017-2023 | 17% | 15% | 15% | 30% |
| CRT 60m/5m 2R, 2017-2023 | 4% | 1% | 1% | 11% |
| CRT 60m/5m 2R, 2024-2026 | 7% | 6% | 7% | 9% |
Over the long history, both strategies pass less often than random-direction trading with the same exits.

## Real CME futures data
No free source of historical CME intraday or tick bid/ask data exists (Databento, CME DataMine and similar are paid). Yahoo and others are blocked from this environment and only keep 7-60 days of minute data anyway.
Free substitute tried: Dukascopy 1-minute bid/ask for S&P 500 / Nasdaq 100 CFDs and spot gold (no account). Their server
throttles this environment to roughly 2 months of data per hour, so a full 2017-2023 download isn't practical. The cross-check
below uses the **132 trading days that downloaded** (Jan-Mar 2017, Jan-Apr 2023). That's enough to check the data, not to validate a strategy.

**Independent data cross-check (same 132 days, Alpaca ETF data vs Dukascopy bid/ask):**
- ORB+retest setups agree almost exactly: 1,424 setups appear in both, 100% the same direction, trade results correlate 0.94.
  Alpaca's data is not distorting the signals.
- Net results on real bid/ask: ORB -0.045R/trade on the CFDs vs +0.022R on the ETFs. CRT -0.48R vs -0.22R. The CFDs are worse
  because their spreads are wider. Neither source shows an edge.
- Caveat: CFDs are not CME futures.

## What this means
1. Stop spending effort on CRT+FVG: there is nothing to rescue.
2. ORB+retest is the only candidate. Its edge is small (at most about 0.1R/trade after realistic costs), regime-dependent (trending years), concentrated in SPY, and not statistically proven.
3. For any future backtests, the bot's cost model for index ETFs should use the measured costs in `qt/audit/etf_costs.json`, not 5.3 bps. This is a correctness fix, not an optimisation.

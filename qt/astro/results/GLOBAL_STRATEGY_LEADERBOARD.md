# GLOBAL STRATEGY LEADERBOARD (astro + technical, expanded universe)

Generated 2026-12-05 from saved results in this folder. Research only: live trading stays disabled; nothing here
changes the frozen Noise Area champion or the deployed paper bot. Protocol: `qt/astro/PROTOCOL.md` (committed before
any result). Free data only (Alpaca SIP/crypto, FRED/EIA mirrors); nothing was purchased.

## Verdict: NO VALIDATED COMBINATION

Nothing in the expanded universe survived the pre-registered corrections and the untouched 2023-2026 holdout.
Astrology and astronomical signals carried no detectable information: the real calendar produced no more
discoveries than randomly shifted (placebo) calendars on any timeframe, and the strongest development-period
effects did not replicate out of sample more often than chance. There is nothing to rank, deploy, or send to a
prop firm. Live trading stays disabled.

## 1. Validated combinations (ranked by holdout return, Sharpe, drawdown and p)

None. (A row needs: BH q <= 0.05 over all tests of its family, beat the placebo / matched-random control,
positive after 1x and 2x costs, Bonferroni-significant in the holdout, and the same sign in >= 3 of 4 holdout years.)

## 2. What was searched

| Family | Universe | Tests | BH discoveries (development) | Placebo calendars (mean / 95th pct / max) | Stage-1 survivors | Validated |
|---|---|---|---|---|---|---|
| Astro, daily bars | us_equity_etf 4826, forex_ref 21, energy_spot_ref 3, crypto 6 | 600,740 | 0 | 0.05 / 0 / 2 | 0 | 0 |
| Astro, hourly bars | crypto 12, us_equity_etf_rth 60 | 12,071 | 0 | 0.04 / 0 / 2 | 0 | 0 |
| 16 technical strategies, per instrument | 2,797 instruments | 1,284 pairs with >= 30 dev trades (of 5,900) | 7 | n/a (fixed strategies) | 7 | 0 |
| Astro x technical filters | strategy x asset category x signal x in/out | 37,846 | 5 | 200 placebo calendars (day shifts) | 5 | 0 |

Daily astro: share of tests with nominal p < 0.05 = 4.07% (5% expected with no effect). 
Hourly astro: 3.65%.
Replication check (daily, exploratory, not a validation step): of the 90 strongest development
effects, 43% kept their sign in the holdout (50% = coin flip), 7% reached p < 0.05 (5% = chance) and 4% beat their placebo 95th percentile (5% = chance).
Replication check (hourly, exploratory, not a validation step): of the 95 strongest development
effects, 51% kept their sign in the holdout (50% = coin flip), 2% reached p < 0.05 (5% = chance) and 2% beat their placebo 95th percentile (5% = chance).

## 3. Best holdout results among stage-1 survivors (NOT validated)

Astro x technical filters that passed development screening:

| Strategy | Category | Signal | Side | Holdout kept trades | Mean R kept / all | Net 1x / 2x ($) | Placebo-calendar p | Years + | Validated |
|---|---|---|---|---|---|---|---|---|---|
| M_swing_rsi2 | us_stock | ev:station_direct_mercury:pre1 | out | 31156 | 0.037 / 0.039 | 788,686 / 515,934 | 0.935 | 4/4 | False |
| E_trend_following | international | ev:ingress_venus:pre1 | out | 653 | 0.000 / -0.013 | 1,854 / -4,232 | 0.315 | 2/4 | False |
| E_trend_following | international | st:moon_in_taurus | out | 649 | -0.020 / -0.013 | 7 / -6,022 | 0.662 | 2/4 | False |
| B_orb | sector | st:venus_trine_saturn | in | 20 | -0.167 / -0.158 | -182 / -297 | 0.508 | 2/4 | False |
| A_momentum | bond | ev:last_quarter:post1 | in | 48 | -0.567 / -0.524 | -335 / -487 | 0.618 | 0/4 | False |

| Technical strategy | Instrument | Holdout trades | Mean R | Net 1x / 2x ($) | p | Years + | Validated |
|---|---|---|---|---|---|---|---|
| M_swing_rsi2 | IVZ | 31 | 0.109 | 2,240 / 1,923 | 0.101 | 2/4 | False |
| M_swing_rsi2 | ROK | 38 | 0.072 | 1,948 / 1,652 | 0.261 | 4/4 | False |
| M_swing_rsi2 | MSFT | 26 | 0.099 | 1,066 / 948 | 0.168 | 2/4 | False |
| M_swing_rsi2 | TXN | 28 | 0.035 | 639 / 473 | 0.384 | 3/4 | False |
| M_swing_rsi2 | KIM | 25 | -0.088 | -1,021 / -1,270 | 0.812 | 1/4 | False |
| M_swing_rsi2 | NOC | 19 | -0.146 | -1,896 / -2,028 | 0.823 | 1/4 | False |
| M_swing_rsi2 | FBIN | 19 | -0.169 | -1,949 / -2,137 | 0.901 | 0/3 | False |

## 4. Non-astrology benchmarks (descriptive, no selection)

The 16 original technical strategies at production defaults, pooled over every instrument they traded
($10,000 per trade, signal level, costs included). Development = up to 2022, holdout = 2023-01-01 to 2026-12-04.

| Strategy | Instruments | Dev trades / mean R / t | Holdout trades / mean R / t | Holdout net 1x / 2x ($) | Holdout Sharpe | Holdout max DD ($) | Years + |
|---|---|---|---|---|---|---|---|
| A_momentum | 58 | 29,535 / -0.203 / -28.7 | 27,472 / -0.201 / -27.1 | -146,086 / -309,618 | -2.58 | -152,084 | 0/4 |
| B_orb | 58 | 11,216 / -0.108 / -11.5 | 10,406 / -0.091 / -9.7 | -42,454 / -103,630 | -1.66 | -47,803 | 0/4 |
| C1_vwap_reclaim | 58 | 31,669 / -0.127 / -27.1 | 30,443 / -0.115 / -23.4 | -158,586 / -336,760 | -2.26 | -172,384 | 0/4 |
| C2_vwap_reversion | 56 | 246 / -0.308 / -4.8 | 275 / -0.176 / -2.7 | -1,306 / -2,903 | -0.84 | -1,659 | 1/4 |
| D_mean_reversion | 58 | 28,252 / -0.255 / -41.8 | 27,514 / -0.262 / -36.3 | -161,932 / -301,215 | -5.86 | -162,222 | 0/4 |
| E_trend_following | 2,120 | 13,286 / 0.122 / 3.6 | 12,967 / 0.073 / 4.2 | 221,845 / 106,323 | 0.47 | -265,637 | 3/4 |
| F_relative_strength | 56 | 20,102 / -0.119 / -13.4 | 18,061 / -0.101 / -10.6 | -84,478 / -189,176 | -1.67 | -93,484 | 0/4 |
| G_volume_breakout | 58 | 4,221 / -0.158 / -8.9 | 3,437 / -0.128 / -6.4 | 2,585 / -18,317 | 0.05 | -18,614 | 2/4 |
| H_pullback | 58 | 13,082 / -0.166 / -20.7 | 13,080 / -0.170 / -21.5 | -77,084 / -153,395 | -2.40 | -77,084 | 0/4 |
| I_intraday_reversal | 58 | 3,321 / -0.182 / -10.2 | 3,408 / -0.147 / -8.3 | -14,339 / -32,428 | -0.94 | -15,242 | 1/4 |
| J_vol_expansion | 58 | 12,927 / -0.211 / -23.1 | 11,362 / -0.203 / -20.6 | -51,706 / -119,213 | -1.27 | -53,760 | 1/4 |
| K_sector_rotation | 11 | 316 / 0.017 / 0.4 | 135 / 0.173 / 2.0 | 8,978 / 8,114 | 0.83 | -2,760 | 4/4 |
| L2_crypto_reversion | 15 | 252 / -0.375 / -5.8 | 579 / -0.234 / -5.7 | -19,991 / -57,926 | -0.59 | -33,271 | 1/4 |
| L_crypto_trend | 15 | 1,638 / -0.339 / -9.4 | 2,023 / -0.341 / -6.5 | -204,283 / -346,187 | -4.25 | -200,787 | 0/4 |
| M_swing_rsi2 | 2,317 | 41,824 / 0.005 / 1.4 | 40,473 / 0.040 / 4.9 | 1,019,293 / 664,475 | 1.26 | -333,595 | 4/4 |
| N_intraday_momentum | 52 | 15,620 / -0.258 / -51.4 | 18,975 / -0.222 / -50.4 | -102,531 / -201,222 | -4.96 | -102,713 | 0/4 |

These pooled rows are benchmarks, not validated strategies: the protocol validates per instrument, and a pooled
signal-level total ignores capital limits (thousands of overlapping $10k positions). The two positive daily rows
(E trend following, M RSI(2) pullback, both long-only on stocks) were near zero or weak in development and earned
their holdout profit in the 2023-2026 bull market; their holdout Sharpe (0.47 and 1.26 on signal-level P&L) does not
beat simply holding SPY (1.24), and no single instrument passed the per-instrument holdout. All 11 intraday
strategies and both crypto strategies lost money in both periods, as in the Dec 1 and Dec 5 studies.

Buy and hold, holdout 2023-01-01 to 2026-12-04 (equal-weight category pools are daily rebalanced):

| Benchmark | Annual return | Sharpe | Max drawdown |
|---|---|---|---|
| buy & hold POOL:bond | 5.0% | 1.00 | -6.1% |
| buy & hold POOL:commodity | 16.5% | 0.88 | -24.2% |
| buy & hold POOL:crypto_etp | 4.7% | 0.31 | -54.7% |
| buy & hold POOL:currency | 2.4% | 1.03 | -1.7% |
| buy & hold POOL:international | 14.5% | 1.04 | -13.2% |
| buy & hold POOL:sector | 16.7% | 1.04 | -18.8% |
| buy & hold POOL:us_equity_index_or_other | 14.8% | 1.05 | -18.2% |
| buy & hold POOL:us_stock | 14.5% | 0.83 | -23.6% |
| buy & hold SPY | 19.5% | 1.24 | -18.8% |
| buy & hold QQQ | 26.8% | 1.23 | -22.8% |
| buy & hold TLT | -1.8% | -0.06 | -22.4% |
| buy & hold GLD | 19.9% | 0.99 | -34.9% |
| buy & hold EFA | 14.8% | 0.99 | -14.1% |

Frozen Improved Noise Area champion (MNQ via QQQ, from the Dec 2 validation, not re-tested here): Sharpe ~1.4
2017-2026, positive every year; still NO-GO for live under Kelvin's prop gate. It remains the only strategy in the
project with a credible edge.

## 5. Which assets respond most to astronomical events?

Strongest development-period response per instrument (daily). On a randomly shifted (placebo) calendar the
largest |t| among the equity tests reaches 5.68 in 5% of placebos, so values like these are what chance
produces when ~600k combinations are tried; none passed the BH correction.

| Instrument | Category | Signal | Dev t | Dev p | Placebo 99th pct of abs t for its category |
|---|---|---|---|---|---|
| GM | us_stock | ev:perigee:pre1 | 4.78 | 7.8e-06 | 2.54 |
| POOL:forex | pool_forex | ev:last_quarter:post5 | 4.63 | 3.8e-06 | 2.67 |
| BFH | us_stock | st:venus_trine_jupiter | -4.59 | 4.3e-05 | 2.54 |
| NAD | bond | st:venus_square_neptune | 4.48 | 3.2e-05 | 2.55 |
| FX:Norway | forex | ev:last_quarter:post5 | 4.45 | 8.9e-06 | 2.60 |
| ARGX | us_stock | st:sun_trine_uranus | -4.43 | 9.2e-05 | 2.54 |
| LVS | us_stock | ev:perigee:pre1 | 4.40 | 3.3e-05 | 2.54 |
| PBW | sector | ev:perigee:pre1 | 4.38 | 9.5e-05 | 2.53 |
| CLMT | us_stock | st:moon_dec_north | -4.37 | 2.5e-05 | 2.54 |
| FX:India | forex | st:mercury_sext_neptune | 4.33 | 2.0e-05 | 2.60 |
| TPR | us_stock | ev:perigee:pre1 | 4.30 | 4.8e-05 | 2.54 |
| CWH | us_stock | st:venus_trine_jupiter | -4.29 | 1.5e-04 | 2.54 |
| IP | us_stock | ev:equinox_solstice:pre3 | -4.29 | 5.6e-05 | 2.54 |
| CXP | us_stock | st:moon_square_uranus | -4.28 | 1.1e-04 | 2.54 |
| ILTB | bond | ev:moon_max_south_dec:post3 | 4.26 | 8.5e-05 | 2.55 |

Answer: no instrument or asset class responds to astronomical events more than chance would produce.

## 6. Prop firm and personal account compatibility

No validated combination exists, so nothing is compatible with anything. For reference, the rules that would
apply: futures prop firms (Topstep, Lucid, FundedNext, MFFU) trade CME futures only, intraday, flat before the
session close, with trailing drawdowns; daily/multi-day astro or swing rules (E, K, M, every daily astro window)
are incompatible by construction. Personal Alpaca cash account: long-only stocks/ETFs/crypto, PDT limit for
intraday equities under $25k; spot FX would need a forex broker.

## 7. Universe and exclusions

* Discovered: 12,350 candidate instruments (Alpaca equities/ETFs active + delisted, crypto, FRED/EIA reference series); 21,308 excluded at discovery.
  * 17,458: exchange (OTC / non-listed: unreliable SIP data, not tradable)
  * 2,787: warrant / right / unit / preferred / note (not a common share or ETF)
  * 985: leveraged / inverse / volatility product (excluded by owner, Nov 27)
  * 38: not tradable at Alpaca
  * 19: quoted in USDC: duplicate of the USD pair (USD pair kept)
  * 13: quoted in USDT: duplicate of the USD pair (USD pair kept)
  * 5: quoted in BTC: duplicate of the USD pair (USD pair kept)
  * 3: stablecoin (pegged, no price signal)
* Daily panel: 4,826 eligible equities/ETFs (372 delisted, kept to limit survivorship bias).
  * 5,623 excluded: never eligible (price < floor or median $ volume < $2M or < 252 bars)
  * 1,536 excluded: insufficient eligible history (history too short)
  * 76 excluded: unreliable data: bad prints
  * 49 excluded: no SIP daily bars 2016-2026 at Alpaca
  * 30 excluded: insufficient liquid history (history too short)
  * 7 excluded: near-identical return stream (renamed/reused ticker or same-index tracker)
  * 1 excluded: non-positive price in data
  * 1 excluded: pegged / stale series (60% unchanged days)
* Intraday: top 100 stocks + top 40 ETFs by median 2017 dollar volume (>= 240 sessions in 2017); 5-minute technical subset = 60 symbols.
* Full lists: `exclusions_*.csv`, `universe_candidates.json` and `exclusions_discovery.json` in this folder.

## 8. Additional data that would extend the test (not purchased)

| Data | Why | Free option? |
|---|---|---|
| CME futures history (ES/NQ/MNQ, CL, GC, 6E, ZN) | true futures, prop-firm instruments, pre-2016 history | No free minute history reachable; Databento/CME DataMine are paid (declined by Kelvin) |
| Intraday spot FX with bid/ask | forex at hourly/minute resolution with real spreads | Dukascopy (free, but throttled and blocked in this environment) |
| International exchange listings | non-US stocks/indices directly | Yahoo/Stooq blocked here; free from Kelvin's own computer |
| Pre-2016 US equity history with delistings | longer astro cycles (Jupiter-Saturn etc. need decades) | CRSP is paid; Yahoo lacks delisted names |
| Space weather (Kp index, sunspots) | geomagnetic / solar-cycle hypotheses | NOAA and SILSO are free but blocked in this environment |
| Crypto before 2021 | Alpaca crypto history starts 2021 | exchange APIs (Binance/Kraken) free but blocked here |

## 9. Method, honesty notes and limits

* Every astro test compares next-bar returns with the state on vs off (Welch t), direction chosen in development,
  net of costs (1x and 2x). 200 placebo calendars per panel (the real state matrix circularly shifted by >= 126 bars)
  control for the fact that every instrument sees the same dates. BH q = 0.05 over all tests of a timeframe.
* Amendments made before results: delisted names kept in development; near-identical return streams counted once;
  5-minute subset sized to the free API (60 symbols) and hourly equity bars built from it. Logged in PROTOCOL.md.
* Limits: estimated (not quoted) historical spreads; ETF categories from names; FX and energy are close-only
  reference series (not tradable at Alpaca); Alpaca SIP starts 2016 and crypto 2021, so slow planetary cycles have
  few episodes and were dropped by the >= 10 episode rule; signal-level technical simulation ignores capital limits.

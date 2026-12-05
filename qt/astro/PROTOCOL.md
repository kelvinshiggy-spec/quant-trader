# Astro / astrology signal study: pre-registered protocol (2026-12-05)

Written and committed BEFORE any market result was computed. Research only: nothing in `qt/astro/` places orders,
changes the frozen Noise Area champion, the deployed paper bot, or the live lock. $0 budget: free data only.

## 1. Question

Do astronomical events or astrology states carry information about future returns of any reachable instrument,
on their own or as a filter on the 16 original technical strategies, after costs, multiple-testing corrections,
randomized-calendar controls and an untouched holdout?

## 2. Universe (dynamic, no fixed ticker list)

Discovery (`qt/astro/discover.py`): every Alpaca US equity/ETF, ACTIVE and INACTIVE (delisted names keep their SIP
history, which limits survivorship bias), every Alpaca crypto USD pair, and the free FRED/EIA daily mirrors on GitHub
(22 spot FX rates vs USD since 1971, WTI, Brent, Henry Hub). Excluded at discovery, with the reason logged: OTC /
non-listed, not tradable, warrants/rights/units/preferreds/notes, leveraged/inverse/volatility products (owner rule
Nov 27), crypto pairs not quoted in USD (duplicates), stablecoins.

Point-in-time eligibility on each bar (no look-ahead): prior close >= $5 for stocks (>= $2 for ETFs), trailing
60-session median dollar volume >= $2M (prior bars only), >= 252 prior bars of history.
Data-quality exclusion (whole instrument): < 500 eligible daily bars in development AND < 150 in holdout (amended
before any result: an instrument delisted before 2023 still counts in development, which limits survivorship bias; it
simply cannot be validated in holdout), duplicate histories of a renamed/reused ticker, more than
0.5% of bars with |return| > 40% (stocks) / 25% (ETFs) that reverse the next bar (bad prints), or non-positive prices.
Reference series (FX, spot energy) are close-only and not tradable at Alpaca: they are tested for information content
and costed with a tradable-proxy cost, and labelled "reference" in every table.

Intraday subset (point-in-time liquidity, not today's winners): the 100 stocks and 40 ETFs with the highest median
dollar volume in calendar 2017 among symbols trading then, plus every Alpaca crypto USD pair. Hourly astro tests on
equities use the 5-minute subset below aggregated to clock hours inside regular trading hours (a separate 1-hour
download of all 140 would cost ~15,000 requests: Alpaca serves one month of hourly bars per request). Feasibility amendment (made before any intraday or technical result, because the
free data API returns ~2,500 five-minute bars per request and shares its 200 requests/minute with the deployed bot):
the 5-minute technical strategies run on the top 40 stocks + top 20 ETFs of the same 2017 ranking, 2019-01-01 onward.

## 3. Timeframes and periods

| Timeframe | Instruments | Development | Holdout (untouched until stage 2) |
|---|---|---|---|
| 1 day | all eligible equities/ETFs (2016-2026), crypto daily, reference series (from 1971 / 1986 / 1997) | start - 2022-12-31 | 2023-01-01 - 2026-12-04 |
| 1 hour | 5-minute subset aggregated to RTH hours (2019+), crypto pairs with history before 2022-07 (24/7, 2021+) | start - 2022-12-31 | 2023-01-01 - 2026-12-04 |

Multi-day horizons enter through event windows (post 1/3/5 bars, pre 1/3 bars).

## 4. Signals (fixed definitions, conventional values, nothing fitted)

Ephemeris: PyEphem (VSOP87/ELP), geocentric apparent ecliptic longitude of date, tropical zodiac, hourly UTC grid.
States are evaluated at each bar's close (US daily 21:00 UTC, FX 17:00 UTC, energy spot 19:00 UTC, crypto daily at
the bar end, hourly bars at the hour end). Astronomical quantities are known in advance, so pre-event windows are
legitimate; returns are always from this close to the next close.

* Events -> window states post1/3/5 and pre1/3: new / first-quarter / full / last-quarter Moon, perigee, apogee,
  supermoon (syzygy closer than 360,000 km), Moon max north / max south declination, Moon equator crossing, solar
  eclipse (|Moon latitude| < 1.45 deg at new Moon), lunar eclipse (< 1.55 deg at full Moon), equinox/solstice, sign
  ingress of Sun..Pluto, retrograde and direct stations of Mercury..Pluto, Bradley-style siderograph turning points.
* States: lunar phase octant (8), waxing, Moon sign (12) and element (4), Sun sign (12; confounded with calendar
  seasonality, reported as such), retrograde Mercury..Pluto, aspects 0/60/90/120/180 within 3 deg for every pair of
  Sun..Pluto, Moon aspects to Mercury..Pluto, Moon north declination, void-of-course Moon, Bradley rising; hourly only:
  planetary day ruler and planetary hour ruler (New York sunrise/sunset).
* A signal is testable on a calendar only with >= 10 separate episodes and >= 30 bars in and out of state in
  development, and >= 3 episodes and >= 15 bars in holdout; otherwise it is excluded as "insufficient events" (logged).

## 5. Astro test (stage 1, development)

For instrument a and state s: d = mean(next-bar return | s on) - mean(next-bar return | s off), Welch t, two-sided p.
Direction = sign of d (long when positive, short when negative). Net edge per in-state bar
= direction * (mean_on - mean_all) - round-trip cost * episodes / bars_on.
Costs (1x): equities and ETFs `qt.costs.CostModel` spread tier from trailing dollar volume + 2 bps slippage per side;
crypto 25 bps taker per side + spread + 5 bps; FX reference majors 2 bps / others 8 bps round trip; energy spot 6 bps.
Stress = 2x. Shorts: allowed only for shortable equities/ETFs and reference series; crypto shorts are reported but
marked not executable at Alpaca.

Randomized astronomical controls: 200 placebo calendars per timeframe, each the real state matrix circularly shifted
by a random offset of at least 126 bars (same frequency, durations and clustering, wrong timing). Pooled class
portfolios (equal-weight per category: US stocks, broad ETFs, sector, bond, international, commodity, currency ETFs,
crypto, FX, energy spot) are tested as extra instruments.

Stage-1 survivor (all required):
1. Benjamini-Hochberg q <= 0.05 over ALL tests of the timeframe (instruments x signals),
2. |t| above the 99th percentile of placebo |t| for the same instrument category (controls for cross-sectional
   correlation: every instrument sees the same dates),
3. net edge > 0 at 1x cost.
Global check: number of BH discoveries with the real calendar vs the 200 placebo calendars (p = share of placebos with
at least as many). If the real calendar does not beat the placebos, astrology adds no information on that timeframe.

## 6. Technical strategies (16 original: A, B, C1, C2, D, E, F, G, H, I, J, K, L, L2, M, N)

Production defaults, no re-tuning, `qt.backtest.engine` signal-level mode, $10,000 per trade, next-bar fills,
stops checked on bar lows, costs as in `qt.costs` (1x and 2x). Daily E, M on every eligible daily instrument
(universe restriction lifted for this study), K on its sector ETFs; intraday A-D, F-J, N on the intraday subset
(5-minute, 2018+); L, L2 on every crypto USD pair (1 hour). Benchmark per instrument: buy-and-hold.
Stage-1 survivor per (strategy, instrument): >= 30 dev trades, BH q <= 0.05 on the t of mean R over all pairs,
mean R > 0 at 1x.

## 7. Astro x technical combinations

For each strategy and astro signal: keep only trades whose signal bar is in state (or only out of state). Pooled per
(strategy, asset category). Stage-1: filtered dev mean R > unfiltered, matched-random filter p (same acceptance count
per strategy-year, 2,000 draws) with BH q <= 0.05 over all combos, filtered mean R > 0 at 1x, >= 30 kept trades.

## 8. Holdout (stage 2) - only for stage-1 survivors, evaluated once

Validated = same direction; one-sided p < 0.05 / (number of stage-1 survivors in that family) (Bonferroni); net
profit > 0 at 1x AND 2x costs; holdout result above the 95th percentile of the 200 placebo calendars in the holdout
(astro) or of the matched-random filter (combos); >= 3 of 4 holdout years with the same sign (2026 counts as a year).
Anything else is reported as failed, with its numbers.

## 9. Ranking (GLOBAL_STRATEGY_LEADERBOARD.md)

Validated rows ranked by the average rank of: holdout net return per year at 1x, holdout Sharpe, holdout max
drawdown (smaller is better), share of positive holdout years, holdout p. If nothing validates, the leaderboard says
so and lists the best holdout results among stage-1 survivors and the benchmarks, clearly marked NOT VALIDATED.
Prop firm compatibility: futures prop firms trade CME futures intraday only (flat before the session close, no
stocks/crypto/spot FX); a row is prop-compatible only if it is intraday, on an instrument with a CME micro future
equivalent, and its drawdown fits the configured accounts. Personal accounts: Alpaca cash account is long-only, PDT
rules below $25k for intraday equities, crypto long-only; spot FX needs a forex broker.

## 10. Honesty rules

No parameter, threshold, window or definition above is changed after results are seen. Bugs found later are fixed
and disclosed with before/after numbers. Known limits: estimated (not quoted) historical spreads; ETF category from
name heuristics; reference series are not tradable as-is; Alpaca SIP history starts 2016, crypto later.

## 11. Amendments log

1. Before any result: delisted instruments kept in development (section 2); near-identical return streams counted
   once; 5-minute subset sized to the free API (60 symbols, 2019+); hourly equity bars built from it; hourly crypto
   only for pairs with development history (first bar on or before 2022-06-30).
2. After a first development-only run of the combo screen on the daily strategies (no holdout looked at): the
   trade-level matched-random filter of section 7 treats trades as independent, but hundreds of instruments signal
   on the same day, so it produced z-scores up to 14 for meaningless filters (e.g. dropping the ~400 trades taken the
   day before a Mercury station). A day-clustered analytic test was tried next and was also unreliable for rare events
   (few event days). Final test, used for every reported number: astro states are looked up by the trade's signal
   DAY (US trading day at 21:00 UTC, UTC day for crypto), and the statistic (mean R kept - mean R dropped) is
   standardised against 200 placebo calendars made by circularly shifting whole days (>= 126 days), which keeps the
   same-day clustering and the event frequency. Stage 1: one-sided p from that placebo z, BH q <= 0.05 over all
   combos, kept mean R > unfiltered and > 0, >= 30 kept trades on >= 10 distinct days. Holdout: same placebo z with
   Bonferroni over survivors, kept mean R above the 95th percentile of 200 holdout placebo calendars, net > 0 at 1x and
   2x, >= 3 of 4 years positive. This makes the test stricter, not looser.
3. Bug fixed before the hourly run: planetary day ruler mapping was shifted by one weekday (Saturday -> Saturn now
   asserted in tests/test_astro.py). It affected no reported result (planetary rulers are hourly-only).

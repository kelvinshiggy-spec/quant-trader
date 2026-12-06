# ICT / ICC / ORB / order-flow intraday study: pre-registered protocol

Written 2026-12-06 ~03:20 UTC, before any result of this study was computed. Amendments go in section 9 with a
timestamp and the reason; nothing above section 9 is edited after the first DEV result exists.

Ask (Kelvin, Dec 6): backtest ICT concepts (killzones, order blocks, liquidity sweeps, market-structure shift, fair
value gaps, Silver Bullet, OTE), ICC (indication, correction, continuation), opening-range breakout ("really check
ORB") and order-flow strategies on every instrument the project can reach for $0. Intraday only. Realistic costs,
untouched holdout, no overfitting, matched random baselines, and the deployment gate. The frozen Noise Area champion
and its paper trading are not touched.

## 1. Data ($0 only)

| Group | Source | Instruments | Window | Notes |
|---|---|---|---|---|
| Futures proxies | Alpaca SIP 1-min, 04:00-16:00 ET | SPY (ES), QQQ (NQ/MNQ), IWM (RTY), DIA (YM), GLD (GC), SLV (SI), USO (CL), UNG (NG), TLT (ZB), FXE (6E), FXY (6J) | 2017-01 .. 2026-11 | No free CME data reaches this environment; ETFs stand in for futures (correlation, not identity). |
| Sector ETFs | same | XLK XLF XLE SMH | same | |
| Large-cap stocks | same | AAPL MSFT NVDA AMZN META GOOGL TSLA AMD AVGO NFLX JPM BAC XOM UNH LLY COST WMT ORCL CRM INTC BA MU | same | Survivorship caveat: list chosen in 2026. |
| Crypto (Alpaca) | Alpaca crypto 1-min | BTC/USD ETH/USD SOL/USD | 2021 .. 2026-11 | Alpaca fees 0.25%/side. |
| Crypto (Binance) | data.binance.vision 1-min klines, downloaded on Kelvin's Mac if reachable | BTCUSDT ETHUSDT SOLUSDT | 2019 .. 2026 | Has taker-buy volume = TRUE aggressor order flow at 1-min resolution. |
| 24h FX / index CFDs | HistData.com free 1-min (Mac download, if reachable) | EURUSD GBPUSD USDJPY XAUUSD NSXUSD (Nasdaq-100 CFD) SPXUSD WTIUSD | 2017 .. 2026 | Bid-only bars, no volume; gives Asian/London/NY killzones for index and FX. |

Not obtainable for $0 here: CME futures intraday history (Databento etc. declined), CME tick/bid-ask/DOM, footprint data.
Any group that fails to download is reported as "not tested (no data)", never filled with something else.

## 2. Order flow: what is real and what is a proxy

- TRUE aggressor flow: Binance klines `taker_buy_base` per minute -> delta = 2*taker_buy - volume. Crypto only.
- PROXY (labelled "OF-proxy" everywhere): equities/ETFs have only bars (o h l c v, trade count, VWAP). Delta is
  estimated by Bulk Volume Classification (Easley, Lopez de Prado, O'Hara 2012): buy share = Phi(dP / sigma_dP)
  over 1-min bars. The proxy's quality is measured on Binance, where true delta exists (correlation of BVC delta
  with true delta), and reported. HistData has no volume, so no order-flow tests there.
- No depth-of-book, absorption-at-bid/ask, or footprint test is possible; "absorption" is approximated as a
  high-volume, small-range bar at a key level and labelled as such.

## 3. Strategy families (all intraday, flat by session end; one simulator for everything)

Sessions: equities 09:30-15:55 ET entries until 15:30, flat 15:55. 24h instruments: trading day 18:00 ET (prior
evening) to 16:00 ET, flat 15:55 ET. Levels: PDH/PDL (prior session high/low), ON (pre-market 04:00-09:29 for
equities; 18:00-09:29 for 24h), Asia (20:00-00:00 ET) and London (02:00-05:00 ET) ranges for 24h data only.
Killzones (ET): London 02:00-05:00 (24h only), NY AM 09:30-11:00 (equities) / 07:00-11:00 (24h), Silver Bullet
10:00-11:00 and 14:00-15:00, NY PM 13:30-15:30, ALL = no time filter.
Swings: 3-bar fractal (high above the 2 bars on each side), usable only after confirmation (2 bars later).

ICT
- SWEEP_MSS: price trades through a liquidity level (PDH/PDL, ON high/low, Asia/London high/low) inside a killzone,
  then within 30 bars closes back beyond the most recent opposite swing (market-structure shift). Entry: next bar
  open (MKT) or limit at the fair-value gap created by the shift leg (FVG). Stop beyond the sweep extreme.
- SILVER_BULLET: inside 10-11 / 14-15 ET (and 03-04 ET for 24h), the first 1-min FVG in the direction of the most
  recent liquidity sweep (or with no sweep requirement as a variant); limit entry at the FVG's proximal edge, stop at
  the FVG's first-candle extreme.
- OB_RETEST: displacement bar (range >= 2x 14-bar ATR) that closes beyond the last swing (break of structure); the
  last opposite-coloured candle before it is the order block; limit entry at the block's proximal edge, stop beyond
  its far edge.
- FVG_RETRACE: any FVG of size >= 0.3 ATR formed in a killzone, entered on the first retrace, stop beyond candle 1.
- OTE: after a break of structure, the impulse leg (swing to break extreme) is retraced; limit entry at the 70.5%
  level, stop beyond 100%, target the -27% extension or a fixed R.
- Killzone effect is measured by running each ICT rule in every killzone and in ALL.

ICC (indication, correction, continuation), on 1, 5 and 15-minute bars
- Indication: close beyond the last confirmed swing (break of structure). Correction: a counter-move retracing
  25-85% of the indication leg without breaking its origin. Continuation: close back beyond the indication extreme
  -> enter next bar open. Stop beyond the correction extreme. Variants: with/without VWAP-side filter.

ORB ("really check ORB"; the full grid is reported, not just the winner)
- Opening range 5, 15, 30, 60 min from 09:30 ET (all instruments; also 03:00 ET London open for 24h data).
- Entries: BREAK (stop order at the range edge), RETEST (break, then limit back at the edge), FADE (break fails,
  close back inside -> trade toward the other side).
- Stops: opposite edge, range midpoint, 0.10 and 0.25 x daily ATR(14).
- Targets: 1R, 2R, 3R, end of day.
- Filters: none, first-candle direction (Zarattini/Aziz), relative opening volume >= 1.5x 14-day average,
  gap-direction agreement, VWAP side, narrow range (OR width < 25% of daily ATR).
- At most one ORB trade per instrument per day (first trigger).

Order flow (OF-proxy on equities/ETFs/Alpaca crypto; true delta on Binance)
- CVD_DIVERGENCE: new session high/low without a new cumulative-delta high/low -> fade; stop beyond the extreme.
- DELTA_IMPULSE: 1-min delta z-score >= 3 with range >= 1.5 ATR -> continuation; stop at the bar's far end.
- ABSORPTION (proxy): volume z >= 3 and range <= 0.5 ATR at a PDH/PDL/ON level -> reversal.
- VWAP_DELTA: VWAP cross with 15-bar cumulative delta in the same direction -> trend entry.
- VALUE_AREA_80: open outside prior-day value area (volume-at-price from 1-min bars), two consecutive 30-min closes
  back inside -> target the other side of the value area (market-profile "80% rule").

Targets for ICT/ICC/OF rules unless stated: 2R, 3R, and the opposite liquidity level or EOD where it applies.

## 4. Costs (fixed before results)

- ETFs: measured half-spread per side from qt/audit/etf_costs.json (SPY $0.0091, QQQ $0.018, GLD $0.026, others
  $0.03) plus stop slippage 1-2 cents; limit entries/targets need a 1-cent trade-through.
- Stocks: 2 bps per side + 1 cent stop slippage.
- Futures view of index/commodity proxies: 0.7 bps per side (~1.4 bps round trip, as in the Dec 1 audit) +
  1 tick stop slippage. Reported next to the ETF view; selection uses the ETF view.
- Alpaca crypto: 0.25% taker per side + 2 bps. Binance: 0.10% per side (no BNB discount). A 2 bps/side
  "CME micro bitcoin" sensitivity is shown, labelled as sensitivity only.
- HistData FX/CFD: bid-only bars + typical retail spread per side (EURUSD 0.6 pip, GBPUSD 0.9, USDJPY 0.8,
  XAUUSD $0.25, NSX 1.5 pt, SPX 0.5 pt, WTI 3 c) + 1 spread stop slippage.
- Same bar touches stop and target -> stop. Stops < 2 ticks are widened to 2 ticks.

## 5. Splits

DEV = 2017-01-01 .. 2022-12-31 (Alpaca crypto: 2021-2022; Binance: 2019-2022). HOLDOUT = 2023-01-01 .. 2026-11-30,
untouched: no holdout number is computed for any config until the DEV selection list is written to disk.

## 6. Selection on DEV (all rules, all instruments; nothing chosen by eye)

Unit: net R per trade (fixed fractional risk). A config (family x variant x instrument) is a DEV candidate if
n >= 100 trades, net mean R > 0, profit factor >= 1.10, day-clustered t >= 2.0, positive net R in >= 4 of 6 DEV
years (crypto/HistData: >= 60% of years), and it beats the matched random-direction baseline (2,000 draws) with
p < 0.05 after Benjamini-Hochberg FDR 10% across EVERY DEV test run. At most the 25 best candidates by DEV t go to
the holdout, plus at most 1 per family pooled across instruments (equal-weight portfolio of that family's single
pre-declared default variant on all instruments in a group).

Matched random baseline: every real trade is re-simulated with the opposite direction and mirrored stop/target at
the same fill time; each draw flips a fair coin per trade. Tests whether direction carries information beyond the
cost-free symmetric bet. For holdout survivors a second, timing baseline (same count, random entry minute in the
same window, same stop distance and exits) is added.

## 7. Holdout verdict

A candidate PASSES if, on HOLDOUT: net mean R > 0, PF >= 1.10, beats random direction with Holm-adjusted p < 0.05
across the holdout candidates, >= 3 of 4 holdout years positive (2026 partial counts), and still positive in the
futures-cost view when it is an index proxy. Anything else FAILS. A pass is a paper-test candidate, not a go-live.

## 8. Prop gate (Kelvin, 2026-12-01 8:35 PM PT)

Only for holdout passers on index/commodity proxies: trades converted to 1 micro contract (MNQ/MES/M2K/MYM/MGC/MCL
point value x proxy move), replayed through qt/core/propsim (Lucid Flex 150K and the Topstep-style profile) with
random-direction and block-bootstrap baselines. Gate: pass > 50% (pref 65-75%) and beats random credibly, funded
survival > 60% at 120 days, positive payout EV after fees. Otherwise NO-GO; live stays disabled.

## 9. Amendments

(none yet)

- 2026-12-06 ~03:30 UTC (before any result; Kelvin added "ICC", "smc", "discretion as well"):
  * ICC was already in section 3.
  * SMC added (qt/ictlab/rules.py g_smc), on 5 and 15-minute structure executed on 1-min bars:
    SMC_CHOCH (change of character against the prevailing tf trend; limit at the order block only if it lies in the
    discount/premium half of the CHoCH leg; stop beyond the leg; 2R/3R) and SMC_BOS (with-trend break, wait for a
    pullback into the discount/premium half, then a 1-min shift -> market entry; stop beyond the pullback; target
    the leg extreme or 2R). Liquidity sweeps and order blocks are already covered by SWEEP_MSS / OB_RETEST.
  * "Discretion": a discretionary trader cannot be backtested literally. It is approximated by one rule-based
    ICT confluence model, CONFLUENCE = SWEEP_MSS with FVG entry inside a killzone AND the entry on the discount
    side of the reference open (NY 09:30 open for equities, midnight open for 24h data). Labelled as a rule-based
    stand-in, not a test of any person's discretion.
  * Random-baseline p-values on DEV use the exact normal approximation of the 2,000-draw coin-flip distribution
    (mean and variance of the per-trade coin flip are known in closed form); holdout candidates get the full
    2,000 simulated draws.
- 2026-12-06 ~04:05 UTC (found in the DEV smoke test on IWM, before any full DEV run or any holdout number):
  the coin-flip mirror is biased for LIMIT entries (selling at the very print where a limit buy filled inherits
  the 1-min bounce). For limit-entry rules (FVG / OB / OTE / Silver Bullet / SMC_CHOCH / SWEEP_MSS-FVG /
  ORB RETEST) the random-direction baseline is now a mirrored limit order on the other side of the placement price
  at the same distance, same expiry, same stop/target distances and the same conservative fill rules; the test is
  a one-sided Welch test of real-trade R vs filled-mirror R. Market/stop-entry rules keep the paired coin flip.
- 2026-12-06 ~04:35 UTC (after an interim look at DEV-only numbers for 18 instruments; no holdout computed):
  with ~50k DEV tests, BH at 10% needs p ~1e-4, so the primary track may select nothing. A SECONDARY track is
  added: the 10 best DEV configs by t that meet every DEV rule except the BH correction go to the holdout with the
  same holdout rules (Holm across those 10). A secondary pass is reported as "passed holdout, DEV significance not
  multiple-testing corrected", i.e. weaker evidence than a primary pass. Interim DEV observation that motivated
  this: the only cluster near the bar is ORB breakouts in the gap direction on QQQ/SPY (DEV t 2.0-2.9).

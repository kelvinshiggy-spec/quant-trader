# ICT, ICC, SMC, ORB and order flow on everything: results (Dec 6 2026)

**Verdict: nothing passes. 0 of 25 primary candidates and 0 of 10 secondary candidates survive the untouched
2023-2026 holdout. No ICT, ICC, SMC, order-flow or "discretionary" confluence rule clears even the development
screen on any instrument. Every DEV survivor was an opening-range breakout (plus 6 ICC and 1 sweep configs), and
they were almost all TSLA, AMD, AMZN and BA in 2017-2022; those collapsed in the holdout. The prop gate is NO-GO
because there is nothing to put through it. Live stays disabled; the frozen Noise Area champion was not touched.**

Protocol: `qt/ictlab/PROTOCOL.md` (committed before any result; three logged amendments, all made before any
holdout number existed). Code: `qt/ictlab/` (panel, rules, run, select, hold, diag, remote, tiktok).

## 1. What was tested

| | |
|---|---|
| Instruments | 50: 11 futures-proxy ETFs (SPY QQQ IWM DIA GLD SLV USO UNG TLT FXE FXY), 4 sector ETFs, 22 large-cap stocks, Alpaca BTC/ETH/SOL, Binance BTC/ETH/SOL (true taker order flow), HistData EURUSD GBPUSD USDJPY XAUUSD, Nasdaq-100 CFD (NSXUSD), S&P 500 CFD (SPXUSD), WTI |
| Data | all free: Alpaca SIP 1-min 2017-2026 (pre-market kept) + Alpaca crypto 2021-26 in the cloud; Binance and HistData 1-min 2017/19-2026 downloaded and backtested on Kelvin's Mac (the file-copy route to the cloud failed, so the same code ran there and sent back a digest) |
| Rules | 15 families, ~57,500 instrument x variant tests, ~30 million simulated DEV trades (cloud part) |
| ICT | liquidity sweep + market-structure shift (market or FVG entry), Silver Bullet (10-11, 14-15, 3-4 ET), order-block retest, FVG retrace, OTE 70.5%, each in NY AM / NY PM / London / all-day killzones |
| ICC | indication, correction (25-85%), continuation on 1/5/15-minute structure, with/without VWAP filter |
| SMC | CHoCH reversal into an order block in discount/premium; BOS continuation after a pullback into discount/premium |
| "Discretion" | rule-based ICT confluence: sweep + MSS + FVG in a killzone + entry on the discount side of the 09:30 / midnight open. A person's discretion cannot be backtested literally |
| ORB | 5/15/30/60-minute ranges (NY open; plus 03:00 London open on 24h data) x break / retest / fade x 4 stops x 4 targets x 6 filters (none, first-candle direction, relative volume, gap direction, VWAP side, narrow range): ~860-1,700 variants per instrument, ~52,000 in all |
| Order flow | CVD divergence, delta impulse, absorption (proxy), VWAP + delta, value-area 80% rule |
| Costs | measured ETF half-spreads (SPY 0.9c, QQQ 1.8c, GLD 2.6c, others 3c) + stop slippage; stocks 2 bps/side; futures view 0.7 bps/side; Alpaca crypto 0.27%/side; Binance 0.10%/side; retail FX/CFD spreads |
| Splits | DEV 2017-2022 (crypto 2019/21-2022), HOLDOUT 2023-Nov 2026, untouched until the selection file was written |

## 2. Development screen (2017-2022), median net R per trade by family

| Family | Variants | Median net R | Median R before costs | Share with net R > 0 | DEV passes |
|---|---|---|---|---|---|
| ORB | 37,096 | -0.23 | -0.02 | 11% | 441 |
| ICC | 720 | -0.14 | -0.01 | 8% | 6 |
| Liquidity sweep + MSS | 738 | -0.32 | -0.07 | 9% | 1 |
| Confluence ("discretion") | 246 | -0.36 | -0.12 | 9% | 0 |
| FVG retrace | 492 | -0.47 | -0.01 | 0% | 0 |
| OTE | 246 | -0.57 | -0.06 | 0% | 0 |
| Silver Bullet | 492 | -0.70 | -0.24 | 0% | 0 |
| Order-block retest | 246 | -1.10 | -0.33 | 0% | 0 |
| SMC BOS | 160 | -0.32 | -0.09 | 0% | 0 |
| SMC CHoCH | 160 | -0.51 | -0.16 | 3% | 0 |
| CVD divergence | 246 | -0.99 | -0.23 | 0% | 0 |
| Delta impulse | 80 | -0.42 | -0.07 | 1% | 0 |
| Absorption (proxy) | 80 | -1.59 | -0.36 | 6% | 0 |
| VWAP + delta | 80 | -0.18 | -0.02 | 3% | 0 |
| Value area 80% | 40 | -0.07 | 0.00 | 13% | 0 |

Cloud instruments shown (stocks, ETFs, Alpaca crypto). Mac instruments (Binance, HistData) were the same or worse:
every ICT/ICC/SMC/order-flow family had a median net R of -0.27 to -3.4, a best DEV t below 0, and 0 passes.
Binance ETH ORB (30-min, gap direction) was the only Mac config meeting the DEV rules; it ranked below the top-25 cut.

Read-across:
- **ICT/SMC entries lose before costs on most markets.** On the index ETFs, Silver Bullet (-0.29R gross), order
  blocks (-0.47R), OTE (-0.11R) and FVG (-0.06R) are negative even with zero costs, and their tight 1-minute stops
  (10-20 bps) make costs 0.2-0.4R per trade. On the Nasdaq/S&P CFDs and FX with 24-hour killzones it is the same.
- **Pooled family test (each family's pre-declared default variant, equal weight across a group): every one of the
  85 group x family portfolios (60 cloud + 25 Mac) is negative** (t from -1 to -79).
- **Order flow.** True aggressor flow (Binance taker volume) did not rescue anything: all order-flow families lost
  on Binance crypto too. The bar-based proxy used for stocks/ETFs agrees with true delta only moderately
  (correlation 0.50-0.53 per minute, 0.51-0.61 per 15 minutes; sign agreement 64-68%), so equity order-flow
  results are a proxy test. Real CME order flow (tick/bid-ask/DOM) is not available for $0.

## 3. Holdout (2023-Nov 2026): the verdict

Global Benjamini-Hochberg across all 57,491 tests left 449 DEV passes (442 ORB, 6 ICC, 1 sweep). The protocol
sent the top 25 by DEV t to the holdout (all TSLA/AMD ORB). A secondary track sent the 10 best that met every rule
except BH.

| Track | Configs | Passed | What happened |
|---|---|---|---|
| Primary | 25 (24 TSLA ORB, 1 AMD ORB) | **0** | TSLA 60-min ORB went from +0.10R (DEV t 5.2) to -0.002R; AMD to -0.09R |
| Secondary | 10 (TSLA/AMD ORB) | **0** | Best: TSLA 5-min ORB +0.09R/trade, t 1.94, PF 1.17, random-direction p 0.02 (Holm 0.20); fails |

Diagnostic (all 448 cloud DEV passes run on the holdout, not used for the verdict): only 34% stayed positive;
median net R fell from +0.104 (DEV) to -0.024 (holdout). AMD, AMZN, BA lost almost everywhere. The only cluster
that stayed positive in every variant was **ORB on SPY/QQQ in the gap direction** (10 of 10 configs positive, SPY
30-minute +0.07 to +0.19R/trade, best t 1.88, QQQ 15/60-minute +0.02 to +0.07R) - consistent but not
statistically significant, and thin after futures costs (+0.02 to +0.12R). It overlaps heavily with the frozen
QQQ Noise Area champion (both are morning trend-following on index ETFs).

## 4. Prop gate

Not run: the gate is applied only to holdout passers, and there are none. **NO-GO.**

## 5. The TikTok idea (@deltatrendtrading) and quantpad.ai

Read from stills of the video's burned-in captions only (no audio). The video gives no entry or exit rules. It
claims a coded strategy passes prop challenges with "93% success" and argues that because the only real loss is
the fee, you can take "big swings and completely disregard risk".

Tested in `qt/ictlab/tiktok.py`: coin-flip direction, one position per day on real 2017-2026 QQQ-proxy MNQ paths,
1-30 micros, held to the close or bracketed ($500-$1,900 stop, 1-3R), replayed through the firm rules for every
start day.

- Maths: for any zero-edge strategy the chance of hitting the target before the drawdown is at most
  drawdown / (target + drawdown): 40% for a 50K account ($3k target, $2k drawdown), 33% for Lucid Flex 150K.
  Trailing drawdowns, consistency rules and costs make it lower.
- Measured best zero-edge pass rates: Topstep-style 50K 31%, Lucid Flex 50K 30%, Lucid Flex 150K 25%. Bigger size
  lowers the pass rate. Funded accounts then blow up: 120-day survival is 0-3% at the sizes that pass most often.
- The part of the idea that holds up: because losses stop at the fee, a zero-edge bracket (5 micros, $500 stop,
  2R target) came out around break-even to slightly positive per attempt on 50K accounts (Lucid Flex 50K +$81 mean,
  5-95% range -$33 to +$281 over 20 random seeds; Topstep-style 50K +$30, range -$102 to +$222, before any extra
  monthly fees). That rests on unverified prices and payout rules, it is a lottery rather than an income, and it
  fails Kelvin's gate (pass > 50%, funded survival > 60%) by a wide margin. Most sizes lose money per attempt.
- So "93%" cannot come from sizing alone. It would need a real edge, which is what this whole study looked for and
  did not find. One first-try pass is an anecdote.

quantpad.ai (linked from the TikTok) is a paid data/AI-agent platform (CME data add-on $16/month, base price not
listed). It publishes no strategy, rules or pass rates, so there was nothing to test, and it would break the $0
budget rule. Not used.

## 6. Caveats (what could still be wrong)

- 1-minute bars: when one bar touches both stop and target we assume the stop; limit fills need a 1-tick trade
  through. This is conservative for tight-stop ICT entries. Even so, they are negative before costs, and the
  conservatism costs far less than the measured losses.
- Index futures are proxied by ETFs/CFDs. No free CME intraday history reaches this environment.
- The stock list was chosen in 2026 (survivorship). That biases results upward, and still nothing passed.
- Only rules that can be written down were tested. Many ICT/SMC concepts have several definitions; we used one
  common definition per concept, plus killzone, entry and target variants. Results for other definitions could
  differ, but no family showed even a DEV hint.

## Files

`/mnt/project-files/quant-trader/ictlab-2026-12-06/`: REPORT.md, dev_selection.json (frozen before the holdout),
holdout.json, dev_pooled.csv, dev_summary_by_family.csv, diag_all_dev_passers_holdout.csv, tiktok.json,
mac_dev_digest.json.

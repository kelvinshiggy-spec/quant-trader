# Complementary strategies and other markets: preliminary results
Sun Dec 13 2026, evening (PT). Research only: the Combine bot, Noise and all production code are unchanged.
## Bottom line
* **No new strategy or market beat MNQ Noise.** 120 pre-registered tests on 9 markets. Only 2 passed the 2016-22 screen (MNQ Noise and the old MNQ ORB), and only MNQ Noise also held up in 2023-26.
* **MGC (gold) and MYM (Dow):** no strategy works on either. Noise loses money on MYM and is flat on MGC. The best gold rule (NR7 breakout) was positive in 2016-22 but not strong enough once 120 tests are corrected for (BH q 0.23), and it made almost nothing in 2023-26.
* **Scanning MNQ + MGC + MYM and taking the strongest setup makes things worse.** 2023-26 Combine pass rate: 29%, against 52% for MNQ alone. The extra trades have no edge, so they add risk without adding profit.
* **Over 65% pass is reachable only by trading smaller, not by adding markets.** MNQ Noise at 2 units passes 66% (2023-26) but takes a median 51 sessions, against 28 at 3 units. Every combination tested lies on or below this size trade-off.
* **Turn of the month** (a published calendar effect) was strong on all four stock indices in 2023-26 but absent in 2016-22. It fails the rules set in advance, so its verdict is REJECT. It will be logged in the shadow because it costs nothing to watch.
* **Income:** five copied Noise accounts make $1,000/month plausible in the second year (68%), $2,500 possible (34%), $5,000 unlikely (4%) and $10,000 not achievable at safe size (0%). Year 1 is weaker ($8.7k mean, 28% chance of a losing year).
## What counts as validated
* Rules, candidates and pass marks were committed before any test ran (qt/complement/PROTOCOL.md).
* **Selection: 2016-22 only.** 2023-Nov 2026 was used once, for confirmation. We have seen that period before for other strategies, so a pass there is "semi-fresh" and can earn SHADOW TEST at most.
* **The only truly untouched data is the forward shadow from Mon Dec 14.** Nothing can be ELIGIBLE FOR APPROVAL by Friday. That needs at least 30 forward trades, about 6-7 weeks for a Noise-like trade rate.
* Every test was run with full costs, double costs, a 1-minute execution delay and a matched random-direction benchmark (300 replays). Multiple testing is corrected with Benjamini-Hochberg across all 120 tests. Yearly walk-forward was also run.
* Prices: free Alpaca 1-minute ETF/spot proxies, 9:30-16:00 ET only. Gold, oil, the euro and silver trade almost 24 hours, so their overnight sessions are NOT tested. Data quality is listed per market below.
## Ranked comparison (2023-Nov 2026 unless marked; Topstep 50K at equal dollar risk)
1 unit = the median risk of one MNQ Noise trade ($438). Every stream trades 3 units with the approved taper rules, so all markets carry the same dollar risk. Strategy stats are per 1 micro. Funded survival is at 1 unit over 120 sessions. Income is the five-account second-year average (after fees, before tax).
| # | Candidate | Verdict | Win | PF | $/trade | Trades/wk | Net 23-26 | Max DD | Corr w/ Noise |
|---|---|---|---|---|---|---|---|---|---|
| 1 | MNQ Noise | BASELINE (unchanged) | 44% | 1.35 | $29 | 4.6 | $25,723 | -$3,704 | 1.00 |
| 2 | MNQ turn of month | REJECT | 62% | 1.50 | $85 | 1.0 | $15,923 | -$2,187 | 0.03 |
| 3 | MYM turn of month | REJECT | 56% | 1.38 | $21 | 0.9 | $3,894 | -$1,929 | 0.01 |
| 4 | MES turn of month | REJECT | 60% | 1.57 | $43 | 1.0 | $8,049 | -$1,600 | 0.02 |
| 5 | MNQ range fade | REJECT | 54% | 1.23 | $17 | 1.6 | $5,224 | -$3,461 | -0.02 |
| 6 | MGC NR7 breakout | REJECT | 49% | 1.09 | $7 | 0.8 | $1,184 | -$2,591 | 0.02 |
| 7 | MGC Noise | REJECT | 36% | 1.08 | $4 | 4.7 | $3,471 | -$2,863 | 0.00 |
| 8 | MBT Noise | REJECT | 35% | 0.81 | -$4 | 5.0 | -$3,066 | -$4,445 | 0.07 |
| 9 | MNQ NR4 breakout | REJECT | 50% | 1.16 | $22 | 1.2 | $5,251 | -$3,744 | 0.15 |
| 10 | SIL Noise | REJECT | 37% | 0.95 | -$5 | 4.5 | -$4,735 | -$7,771 | 0.06 |
| 11 | MES Noise | REJECT | 40% | 1.07 | $3 | 5.1 | $3,134 | -$4,530 | 0.73 |
| 12 | MYM Noise | REJECT | 36% | 0.99 | -$0 | 5.0 | -$415 | -$2,444 | 0.37 |
| 13 | MNQ ORB | REJECT | 41% | 1.10 | $12 | 2.2 | $4,967 | -$4,256 | 0.43 |
| 14 | M2K Noise | REJECT | 35% | 0.87 | -$3 | 5.0 | -$3,320 | -$5,032 | 0.37 |
| 15 | MGC ORB | REJECT | 43% | 1.26 | $13 | 2.2 | $5,732 | -$1,841 | -0.03 |
| 16 | M6E Noise | REJECT | 31% | 0.61 | -$3 | 4.7 | -$2,845 | -$2,848 | 0.06 |
| 17 | MCL Noise | REJECT | 31% | 0.73 | -$5 | 5.1 | -$4,879 | -$5,411 | 0.07 |
| 18 | MYM ORB | REJECT | 36% | 0.90 | -$4 | 2.1 | -$1,513 | -$3,290 | 0.12 |
| 19 | MES ORB | REJECT | 38% | 1.00 | -$0 | 2.3 | -$51 | -$3,584 | 0.27 |

| # | Candidate | Pass | Pass <=10 | Pass <=20 | Fail <=20 | Median days | Funded alive | 5-acct $/mo | Confidence |
|---|---|---|---|---|---|---|---|---|---|
| 1 | MNQ Noise | 52% | 5.3% | 17.9% | 29% | 28 | 91% | $1,873 | 2016-22 t 4.0 (q 0.00); 2023-26 t 3.1 |
| 2 | MNQ turn of month | 41% | 4.0% | 9.3% | 14% | 68 | 100% | $118 | 2016-22 t 0.8 (q 1.00); 2023-26 t 2.3 |
| 3 | MYM turn of month | 41% | 0.9% | 2.4% | 19% | 52 | 88% | $62 | 2016-22 t 0.2 (q 1.00); 2023-26 t 1.8 |
| 4 | MES turn of month | 31% | 2.6% | 6.1% | 22% | 42 | 100% | $90 | 2016-22 t 0.6 (q 1.00); 2023-26 t 2.5 |
| 5 | MNQ range fade | 37% | 5.3% | 13.7% | 35% | 25 | 58% | -$4 | 2016-22 t 0.7 (q 1.00); 2023-26 t 1.6 |
| 6 | MGC NR7 breakout | 30% | 0.8% | 4.4% | 24% | 36 | 79% | $110 | 2016-22 t 2.3 (q 0.26); 2023-26 t 0.4 |
| 7 | MGC Noise | 35% | 6.2% | 11.7% | 40% | 29 | 55% | -$318 | 2016-22 t -1.1 (q 1.00); 2023-26 t 0.8 |
| 8 | MBT Noise | 31% | 3.9% | 9.0% | 35% | 32 | 39% | -$398 | 2016-22 t -0.2 (q 1.00); 2023-26 t -2.2 |
| 9 | MNQ NR4 breakout | 33% | 1.1% | 5.3% | 33% | 34 | 74% | $610 | 2016-22 t 2.0 (q 0.36); 2023-26 t 0.9 |
| 10 | SIL Noise | 28% | 4.0% | 10.8% | 36% | 25 | 63% | -$267 | 2016-22 t -1.0 (q 1.00); 2023-26 t -0.5 |
| 11 | MES Noise | 29% | 5.8% | 12.3% | 41% | 25 | 58% | $419 | 2016-22 t 2.4 (q 0.26); 2023-26 t 0.8 |
| 12 | MYM Noise | 22% | 2.5% | 7.8% | 45% | 27 | 83% | -$240 | 2016-22 t -0.2 (q 1.00); 2023-26 t -0.2 |
| 13 | MNQ ORB | 23% | 7.0% | 14.3% | 58% | 16 | 42% | -$257 | 2016-22 t 3.7 (q 0.01); 2023-26 t 0.8 |
| 14 | M2K Noise | 15% | 1.8% | 5.9% | 43% | 23 | 75% | -$139 | 2016-22 t -1.1 (q 1.00); 2023-26 t -1.6 |
| 15 | MGC ORB | 20% | 7.4% | 12.2% | 59% | 15 | 23% | -$390 | 2016-22 t -1.1 (q 1.00); 2023-26 t 1.7 |
| 16 | M6E Noise | 6% | 2.2% | 3.7% | 36% | 15 | 66% | -$406 | 2016-22 t -5.9 (q 1.00); 2023-26 t -5.6 |
| 17 | MCL Noise | 8% | 1.3% | 3.0% | 42% | 29 | 48% | -$343 | 2016-22 t -1.2 (q 1.00); 2023-26 t -3.6 |
| 18 | MYM ORB | 15% | 4.1% | 9.4% | 61% | 16 | 21% | -$347 | 2016-22 t 1.1 (q 1.00); 2023-26 t -0.8 |
| 19 | MES ORB | 15% | 4.0% | 10.8% | 67% | 14 | 36% | -$247 | 2016-22 t 2.5 (q 0.26); 2023-26 t -0.0 |
Zero-edge control (Noise trades with random direction, 3 units): pass 26%, fail within 20 sessions 41%. Noise beats it by 26 points.
## MNQ vs MGC vs MYM, and multi-market rules (2023-26 starts)
| System | Pass | <=5 | <=10 | <=20 | Fail <=20 | Median days | Funded alive |
|---|---|---|---|---|---|---|---|
| MNQ Noise alone (3 units) | 52% | 1.3% | 5.3% | 17.9% | 29% | 28 | 91% |
| MGC Noise alone | 35% | 2.7% | 6.2% | 11.7% | 40% | 29 | 55% |
| MYM Noise alone | 22% | 0.2% | 2.5% | 7.8% | 45% | 27 | 83% |
| MGC NR7 alone (best gold rule) | 30% | 0.2% | 0.8% | 4.4% | 24% | 36 | 79% |
| MNQ+MGC+MYM Noise: strongest-setup scanner | 29% | 3.5% | 13.2% | 22.6% | 53% | 12 | 63% |
| MNQ+MGC+MYM Noise: all at full size | 29% | 5.0% | 13.9% | 22.7% | 48% | 11 | 67% |
| MNQ+MGC+MYM Noise: equal split | 39% | 1.0% | 3.2% | 7.7% | 7% | 59 | 99% |
| MNQ+MGC+MYM Noise: MNQ priority (others only while MNQ flat) | 28% | 3.4% | 10.9% | 20.5% | 52% | 14 | 68% |
| MNQ+MGC+MYM best per market (DEV): strongest-setup scanner | 25% | 2.6% | 8.3% | 16.0% | 57% | 15 | 35% |
| All markets Noise (MNQ MGC MYM MES M2K MCL SIL): strongest-setup scanner | 21% | 3.6% | 10.9% | 16.9% | 57% | 10 | 68% |
| MNQ Noise + MNQ turn of month: equal split | 67% | 0.3% | 1.5% | 6.2% | 6% | 55 | 100% |
| MNQ Noise + MGC NR7: equal split | 58% | 0.2% | 1.2% | 5.9% | 10% | 54 | 100% |
| MNQ Noise + MNQ range fade: equal split | 58% | 0.4% | 2.3% | 8.8% | 20% | 38 | 93% |
| MNQ Noise alone at 1.5 units (size yardstick) | 70% | 0.1% | 0.6% | 0.9% | 1% | 76 | 100% |
| MNQ Noise alone at 2.0 units (size yardstick) | 66% | 0.4% | 2.0% | 6.3% | 7% | 51 | 100% |
| MNQ Noise alone at 2.5 units (size yardstick) | 58% | 0.5% | 2.9% | 10.3% | 21% | 40 | 100% |
* Daily P&L correlation with MNQ Noise (2023-26): MGC 0.00, MYM 0.37. Gold is independent of Noise, but independence only helps if the added stream makes money, and gold's does not.
* Overlapping losses: on 38% of losing days, two or more of MNQ/MGC/MYM lost together.
* "Equal split" combinations pass more often only because each trade is smaller. At the same size, MNQ Noise alone is as good or better (compare with the yardstick rows).
* A trap caught and removed: a first draft of "MNQ first" used "days when Noise did not trade", which is only known after the close. That look-ahead made the range fade look great. With the real-time version the gain disappears.
Units vs contracts: 1 unit = $438 of initial risk = the median stop of one MNQ Noise trade, so on MNQ 1 unit = 1 MNQ and the Combine plan is 3 units. Other markets: contracts per unit in ranking.csv (MGC Noise 2.25, MYM Noise 3.14). Fractional yardstick rows (1.5/2/2.5 units) are a measuring stick, not a tradable size.
## Sizing: 1, 2 or 3 MNQ (2023-26, Noise unchanged)
| MNQ | Pass | Pass <=20 | Fail <=20 | Median days | Funded alive |
|---|---|---|---|---|---|
| 1 | 77% | 0.0% | 0.0% | 83 | 91% |
| 2 | 64% | 11.3% | 10.3% | 43 | 91% |
| 3 | 52% | 17.9% | 28.8% | 28 | 91% |
Same conclusion as Dec 13: size is the dial. 3 MNQ is fastest. 2 MNQ is the only plan above a 60% pass rate that still passes some attempts within 20 sessions. 1 MNQ almost never passes within a month. No dynamic sizing rule beat fixed size in the Dec 13 study. Nothing is changed for this week.
## Income with five copied accounts (MNQ Noise, Combine 3 MNQ, funded 1 MNQ, pre-tax, after fees)
| Target / month | Year 1 (all starts) | Year 1 (2023-25 starts) | Year 2 (ladder running) | Funded at 2 MNQ, year 2 |
|---|---|---|---|---|
| $1,000 | 32% | 24% | 68% | 26% |
| $2,500 | 5% | 0% | 34% | 22% |
| $5,000 | 0% | 0% | 4% | 14% |
| $10,000 | 0% | 0% | 0% | 5% |
| Mean net / year | $8,727 | $4,906 | $22,389 | $19,102 |
| Median net / year | $5,886 | $4,868 | $20,252 | -$174 |
| Chance of a losing year | 28% | 36% | 15% | 60% |
| Fees / year | $2,429 | $2,666 | $1,220 | $2,143 |
* The five accounts copy the same signals, so a bad month hits all five at once. The simulation keeps this: every account trades the same historical days.
* **$1,000/month:** realistic from year 2 (about 2 in 3). **$2,500:** about 1 in 3, and only once 3-5 funded accounts are running. **$5,000:** 4%; funding at 2 MNQ lifts it to 15% but makes a losing year more likely than not (60%). Not recommended. **$10,000:** not achievable through Topstep at safe size. As a long-term path it needs personal IBKR capital: about 11 MNQ, roughly $280k at the $26k-per-contract safety rule, and about double that if the real edge is half the backtest.
* Rough personal-capital needs at backtest edge ($45/day per MNQ): $1k/mo ~1 MNQ (~$28k); $2.5k ~3 MNQ (~$70k); $5k ~5-6 MNQ (~$140k); $10k ~11 MNQ (~$280k).
## Verdicts (protocol section 5)
* **MNQ Noise**: BASELINE (unchanged). production baseline, keeps trading the Combine unchanged.
* **MNQ turn of month**: REJECT. failed the 2016-22 screen; strong 2023-26 on all indices, logged in shadow for information only.
* **MYM turn of month**: REJECT. failed the 2016-22 screen; strong 2023-26 on all indices, logged in shadow for information only.
* **MES turn of month**: REJECT. failed the 2016-22 screen; strong 2023-26 on all indices, logged in shadow for information only.
* **MNQ range fade**: REJECT. failed the 2016-22 screen.
* **MGC NR7 breakout**: REJECT. failed the 2016-22 screen.
* **MGC Noise**: REJECT. failed the 2016-22 screen.
* **MBT Noise**: REJECT. failed the 2016-22 screen.
* **MNQ NR4 breakout**: REJECT. failed the 2016-22 screen.
* **SIL Noise**: REJECT. failed the 2016-22 screen.
* **MES Noise**: REJECT. failed the 2016-22 screen.
* **MYM Noise**: REJECT. failed the 2016-22 screen.
* **MNQ ORB**: REJECT. failed 2023-26 confirmation.
* **M2K Noise**: REJECT. failed the 2016-22 screen.
* **MGC ORB**: REJECT. failed the 2016-22 screen.
* **M6E Noise**: REJECT. failed the 2016-22 screen.
* **MCL Noise**: REJECT. failed the 2016-22 screen.
* **MYM ORB**: REJECT. failed the 2016-22 screen.
* **MES ORB**: REJECT. failed the 2016-22 screen.
## Data quality per market
* MNQ: QQQ proxy, good (matched real MNQ 47/49, 31/31)
* MYM: DIA proxy, good
* MGC: GLD proxy, medium (RTH only)
* MES: SPY proxy, good
* M2K: IWM proxy, good
* MCL: USO proxy, medium-poor (RTH only, USO structure)
* M6E: FXE proxy, poor (thin ETF, RTH only)
* SIL: SLV proxy, medium (RTH only)
* MBT: BTCUSD proxy, medium (spot, 2021+, US-session window)
## This week
* Mon-Fri: Noise trades the Combine unchanged (run by the Combine bot, not by this study).
* A read-only shadow logs every rule above on MNQ, MGC, MYM and the other markets each evening from free Alpaca data, including days when Noise does not trade. No orders, nothing on your Mac.
* Next research steps: gold, oil and euro overnight sessions (needs the free HistData files on your Mac, only if you approve), and more families tested on Noise-flat days with causal rules.
* Friday: master report with the actual Combine results (from the Combine bot thread), forward shadow stats, updated pass odds and the final verdicts.
Topstep rules re-read today (help.topstep.com): 50K target $3,000, $2,000 trailing MLL, 55% consistency, 2 days minimum, flat by 3:10 PM CT. The API works on Combine and Practice, not on Live, and must run from your own device (no VPS). These match the bot config.
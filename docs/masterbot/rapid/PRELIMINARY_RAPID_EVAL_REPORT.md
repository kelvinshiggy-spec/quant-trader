# Rapid evaluation and five funded accounts: preliminary verdict (Sunday 6 December 2026)

Paper only. Nothing bought, live trading off, the frozen Noise champion and the running IBKR paper bot untouched.
**VERIFIED** = computed today from the existing trade logs / read today from an official firm page.
**PENDING** = not done yet or not confirmed by the firm.

## The answer in one page

| Question | Preliminary answer | Status |
|---|---|---|
| Best prop firm | **Topstep** (50K Trading Combine). The only firm in the comparison with an official, $0-software, Mac-native bot route (TopstepX API, $14.50/mo), bots allowed in the Combine and Express Funded stage, 5 funded accounts at once, copying across your own accounts allowed. | VERIFIED (official pages) |
| Best evaluation strategy | **Noise champion, unchanged entries/exits, evaluation mode = 3 MNQ + no new trades after +$450/MNQ in a day.** 2023-26: 42% pass per attempt, median 19 sessions, $301 per funded account. If you hold to your >50% pass gate: **2 MNQ** (50% pass, median 32 sessions) or **1 MNQ** (84%, median 72). | VERIFIED (backtest, DEV-chosen, 2023-26 reported) |
| Is there a strategy that passes in 1-2 days? | **No.** No real strategy passes Topstep in 2 days more than 0.7% of the time, or in 5 days more than 5%. The *only* way to pass fast is to bet big with no edge: a coin-flip bracket passes Topstep within 2 days 12-25% of the time, and that is the mathematical ceiling, not a strategy. | VERIFIED |
| Best funded-account strategy | **Noise champion at 1 MNQ, keep $2,000 above the loss limit after each payout.** Topstep 50K Express Funded, 2023-26: alive after 120 sessions 80%, $3,006 paid per account per year, 3.9 payouts. | VERIFIED (backtest) |
| Fastest realistic path to 5 funded | Topstep 50K, keep 5 Combines running and replace every failure immediately, eval 3 MNQ + $450 stop, funded 1 MNQ. **Median 33 trading sessions (~7 weeks) to 5 funded at once** (2023-26), 97% reach 5 within a year. | VERIFIED (lifecycle sim) |
| Expected costs and payouts (year 1, 5 slots) | Fees incl. replacements, activations and API: **~$2,100**. Payouts **~$12,000**, **net ~$9,900 (~$825/month)** on 2023-26 starts; 2017-22 starts: net ~$17,800. | VERIFIED (backtest); price-scaling caveat below |
| Probability of failure | Per evaluation attempt: **58% fail** (3 MNQ). Each funded account: **~20% blown within 120 sessions**. Whole programme: **18% chance of losing money over the year** (worst 10%: -$3,100); 13% chance of no payout at all. | VERIFIED (backtest) |
| Can we begin an evaluation Monday? | **Technically yes, statistically not yet, and it needs your purchase approval.** I recommend Monday = paper + forward test, and (only if you approve $63.50) one Topstep 50K Combine + API, used first on its free Practice account to prove the bot connection for 3-5 days before trading the real Combine. | Your decision |

## 1. What was tested today (all existing strategies, no new strategy development)

- 7 trade logs already built: Noise champion; ORB 60-min (shadow); Noise+ORB combined; three ICT-lab ORB near-misses
  (QQQ->MNQ 15-min, QQQ->MNQ 60-min 3R, SPY->MES 30-min); and a **coin-flip control** (random direction, 5 MNQ,
  $500 stop, 2R target) to measure what luck alone achieves.
- 11 evaluation plans: Topstep 50K/100K/150K; Lucid Flex 25K/50K/100K/150K and Pro 150K; Tradeify Growth 50K,
  Select Flex 50K, Select Daily 50K. Plus instant-funded Tradeify Lightning 50K/100K/150K.
- Sizes 1-10 MNQ (1-40 for the ORB logs), daily profit stop none / $300 / $450 per MNQ: **973 evaluation cells**.
- Strict split: settings chosen on attempts started 2017-2022 (DEV); every number in this report is attempts started
  2023-2026 (CONF) unless marked. Costs: half spread + 1 tick stop slippage + $1.22 round turn per MNQ, today's MNQ value.
- Instruments/sessions/R:R/stops beyond this were already exhausted on Dec 6 (42 challengers, 78,400 ORB cells, 50
  instruments in the ICT lab, Asia/London sessions): nothing beat the champion, so they were not re-run.

## 2. Probability of passing within 1, 2, 5 and 10 trading days (2023-26 starts)

| Strategy | Plan | MNQ | Daily stop | Pass (any time) | ≤1 day | ≤2 days | ≤5 days | ≤10 days | Median sessions | Cost per funded | Pass 2017-22 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Noise champion | Topstep 50K | 1 | $450 | 84% | 0% | 0% | 0% | 0.3% | 72 | $409 | 92% |
| Noise champion | Topstep 50K | 2 | $450 | 50% | 0% | 0% | 0.5% | 2.5% | 32 | $330 | 65% |
| **Noise champion** | **Topstep 50K** | **3** | **$450** | **42%** | 0% | 0.1% | 1.6% | 8.5% | **19** | **$301** | 45% |
| Noise champion | Topstep 50K | 6 | $450 | 27% | 0% | 0.2% | 2.5% | 10.6% | 13 | $342 | 26% |
| Noise+ORB combined | Topstep 50K | 5 | $450 | 25% | 0% | 0.1% | 3.5% | 13.6% | 10 | $353 | 28% |
| ORB 60-min | Topstep 50K | 2 | - | 34% | 0% | 0% | 0% | 0.4% | 38 | $496 | 54% |
| ICT-lab ORB 15-min | Topstep 50K | 8 | - | 14% | 0% | 0.4% | 2.9% | 6.3% | 12 | $522 | 34% |
| Noise champion | Lucid Flex 50K | 2 | $450 | 48% | 0% | 0% | 0% | 0.9% | 39 | $238 | 62% |
| Noise champion | Lucid Flex 100K | 3 | $450 | 48% | 0% | 0% | 0% | 0.3% | 45 | $444 | 61% |
| Noise champion | Lucid Pro 150K | 6 | $450 | 41% | 0.2% | 0.3% | 1.2% | 3.4% | 31 | $894 | 50% |
| Noise champion | Tradeify Select Flex 50K | 2 | $450 | 43% | 0% | 0% | 0% | 0.9% | 37 | $404 | 45% |
| Noise champion | Tradeify Growth 50K (1-day pass allowed) | 10 | $300 | 33% | 8.8% | 16.1% | 25.7% | 31.2% | 3 | $443 | 32% |
| CONTROL coin-flip | Topstep 50K | 2 | - | 26% | 0% | 12.3% | 23.3% | 26.1% | 4 | $334 | 23% |
| CONTROL coin-flip | Tradeify Growth 50K | 4 | - | 30% | 24.9% | 25.5% | 30.0% | 30.0% | 1 | $484 | 27% |

DEV-chosen winners per window (any firm): Noise+ORB combined, Tradeify Growth 50K, 8-10 MNQ, $450 stop -> 2023-26:
1 day 8.6%, 2 days 15.7%, 5 days 24.2%, 10 days 29.1%, while 71-72% of attempts fail. At Topstep 50K the DEV-chosen
winners give 0% (1 day, not allowed), 0.3% (2 days), 3.7% (5 days), 13.6% (10 days).

**Key finding: for speed, the coin-flip control matches or beats every real strategy.** Passing in 1-5 days is a
variance bet, not an edge. A clean model (`qt/masterbot/bracket_mc.py`, one zero-edge bracket a day, real costs)
confirms the ceiling:

| Zero-edge bracket (ceiling, not a strategy) | ≤1 day | ≤2 days | ≤5 days | Pass at all |
|---|---|---|---|---|
| Topstep 50K, 19 MNQ, $1,900 stop, 1:1 | 0% (2-day minimum) | 25% | 37.5% | 43% |
| Topstep 50K, 10 MNQ, $1,000 stop, 1:2 | 0% | 11% | 21% | 23% |
| Lucid Flex 50K (40% consistency), best | 0% | 0% | 22% | 30% |
| Tradeify Growth 50K, 19 MNQ, $1,900 stop, 1:2 | 33.5% | 33.5% | 46% | 46% |

A zero-edge "rapid mode" fails your gate by construction (it cannot beat random, it *is* random), puts the whole loss
limit on one trade, and may breach firm conduct rules (**PENDING**: ask Topstep in writing whether an all-in bracket
in the Combine is acceptable). I do **not** recommend it; it is shown so the ceiling is clear.

## 3. Funded stage (each funded account, 250 sessions, 2023-26 starts)

| Plan | Strategy / size | Alive at 120 sessions | Paid per account (year) | Payouts | Any payout |
|---|---|---|---|---|---|
| **Topstep 50K XFA** | **Noise 1 MNQ, $2k cushion** | **80%** | **$3,006** | 3.9 | 80% |
| Topstep 50K XFA | Noise 1 MNQ, no cushion | 23% | $1,544 | 2.3 | 89% |
| Topstep 50K XFA | Noise 2 MNQ, $2k cushion | 27% | $3,000 | 2.5 | 53% |
| Topstep 50K XFA | Noise+ORB 1 MNQ, $2k cushion | 64% | $2,646 | 3.6 | 70% |
| Topstep 50K XFA | ORB 60-min 1 MNQ | 84% | $590 | 1.4 | 60% |
| Lucid Flex 50K funded | Noise 1 MNQ, $2k cushion | 80% | $2,906 | 3.1 | 80% |
| Lucid Flex 100K funded | Noise 1 MNQ, $2k cushion | 94% | $3,107 | 3.3 | 92% |
| Tradeify Select Flex 50K | Noise 1 MNQ, $2k cushion | 79% | $3,102 | 3.7 | 80% |

Best funded strategy = the frozen champion at 1 MNQ with a $2,000 cushion. ORB and the ICT-lab logs survive but
barely pay. More contracts on a funded account cut survival to about a quarter.

## 4. Instant-funded options

| Option | What it costs / requires | Backtest (Noise champion) | Status |
|---|---|---|---|
| Tradeify Lightning 50K | one-time ~$492 (firm file); $2,000 EOD drawdown, $1,250 daily loss limit; $3,000 profit before 1st payout then $2,000; 7 trading days between payouts; ~20% consistency per payout; 90/10 | 1 MNQ, 2023-26: reaches 1st payout 53%, blown before it 26%, EV +$1,301 per purchase (2017+: 75% / +$2,208) | Rules: third-party page (Jun 2026) + Dec 6 file; bot policy = Tradeify's (sole owner, video proof, **not the same bot at another firm**, no API) |
| Tradeify Lightning 100K | ~$660; $4,000 drawdown; $6,000 before 1st payout | 1 MNQ 2023-26: 68% reach 1st payout, EV +$1,798 | same |
| LucidDirect 50K | official payout page (read today): 10 trading days per payout cycle, **20% consistency**, $3,000 profit before 1st payout then $2,500, cap $2,000 (payouts 1-3), min $500, 100% of first $10k then 90% | not simulated yet | **PENDING** (price, drawdown and daily limit not on the page read; Lucid has no API, so a Windows NinjaTrader/Tradovate bridge would be needed) |
| Topstep | no instant-funded product | - | VERIFIED |

Instant funding skips the evaluation but costs 4-10x a Topstep Combine and the 20% consistency rule fits a strategy
that earns its money in a few big days badly. Not recommended as the main route; Lightning 100K is the best of them.

## 5. Five accounts, full lifecycle (VERIFIED, 1-year simulations from every start day)

Model: 5 slots; each slot buys a Combine, passes or fails (fail = buy another next session), passes -> activation ->
funded account trading the champion at 1 MNQ until it breaches (then the slot starts again) or the year ends. All 5
run the same bot on the same days (fully correlated, as in real life). One API subscription per person. 2023-26 starts.

| Route | Reach 5 funded at once | Median sessions to 5 | Fees/yr | Payouts/yr | Net/yr (mean) | Net worst 10% | P(net loss) | Evals bought |
|---|---|---|---|---|---|---|---|---|
| Topstep 50K, eval 1 MNQ +$450 stop | 95% | 89 | $2,603 | $6,032 | $3,429 | -$3,614 | 40% | 8 |
| Topstep 50K, eval 2 MNQ +$450 stop | 96% | 60 | $2,283 | $10,360 | $8,077 | -$4,104 | 19% | 15 |
| **Topstep 50K, eval 3 MNQ +$450 stop** | **97%** | **33** | **$2,117** | **$12,011** | **$9,894** | **-$3,134** | **18%** | 18 |
| Topstep 50K, eval 6 MNQ +$450 stop | 100% | 25 | $2,139 | $12,793 | $10,654 | -$1,159 | 15% | 18 |
| Lucid Flex 50K, eval 2 MNQ +$450 stop | 93% | 65 | $1,727 | $10,474 | $8,748 | -$4,025 | 20% | 15 |
| Lucid Flex 100K, eval 3 MNQ | 93% | 76 | $3,358 | $8,388 | $5,031 | -$7,525 | 30% | 16 |
| Tradeify Growth 50K, eval 10 MNQ (rapid) | 100% | 10 | $2,445 | $8,299 | $5,854 | -$2,610 | 23% | 17 |
| Tradeify Select Flex 50K, eval 2 MNQ | 91% | 68 | $3,106 | $10,334 | $7,228 | -$7,482 | 26% | 18 |

On 2017-22 starts the same Topstep 3 MNQ route nets $17,800/yr (worst 10% +$2,200, 8% loss); 3 and 6 MNQ tie there, so
3 MNQ is preferred (higher per-attempt pass, fewer purchases). Starting one Combine a week instead of five at once
adds ~25 sessions and changes net by under 10%.

Notes: payouts are what you receive after the 90/10 split. Not modelled: Topstep's discretionary Live call-up (Live
Funded cannot use the API; XFA balances transferred to Live stop being bot-tradable), taxes, and the Dec 6 finding
that pricing old trades in "dollars of the day" instead of today's MNQ value makes five-account routes about flat.

## 6. Automation at every stage

| Firm | Evaluation | Funded (sim) | Live / real capital | Mac, $0 software? |
|---|---|---|---|---|
| Topstep | Yes, TopstepX API (official) | Yes, Express Funded, copying across up to 5 own XFAs allowed (official) | **No**: "Live funded accounts are not allowed to trade through the ProjectX API" (official, read today). Call-up is at Topstep's discretion. Orders must come from your own computer (no VPS). | **Yes** (Python API, $14.50/mo) |
| Lucid | Bots allowed (Dec 5 read) | Bots allowed | Unverified | No API; needs NinjaTrader/Tradovate on Windows (PENDING) |
| Tradeify | Allowed if sole owner + live video proof; **same bot may not be used at another firm** | same | Elite Live not addressed | No API (Tradovate/NinjaTrader/TradingView) |
| FundedNext Futures | Allowed in Challenge (official, read today) | Allowed on funded accounts (official) | Not stated | Tradovate/NinjaTrader (PENDING: not simulated) |
| Apex, Alpha Futures, Take Profit Trader, Funded Family One | excluded (bans or unreadable rules, Dec 2) | | | |

No firm allows a bot on live capital via API today. Every route ends with the bot on simulated funded accounts only.

## 7. Monday

Recommended (pending your approval, which I have not assumed):
1. Keep the IBKR paper bot and the forward books running (no change).
2. If you approve **$63.50** (Topstep 50K Combine $49 + API $14.50 with code `topstep`): buy it; that also unlocks
   Topstep's free Practice account. Run the bot on **Practice** for 3-5 sessions to prove the TopstepX connection
   (it has never placed an order). Only then switch it to the real Combine at 3 MNQ + $450 stop.
3. Do not buy five at once. Add Combines one at a time once the first connection works, up to 5 running.
4. Ask Topstep in writing: (a) API copying to 5 own XFAs, (b) what happens to bot accounts on a Live call-up.

What stays NO-GO under your Dec 1 gate: per-attempt pass >50% is met only at 1-2 MNQ (not the fastest route); funded
survival lower bound (bootstrap) was 46-47% on Dec 6, below 60%; and the forward test has no unseen data yet.

## 8. PENDING research

- LucidDirect and FundedNext Futures full simulations (rules partly verified).
- Bootstrap confidence bands for the lifecycle table (the Dec 6 bootstrap of the earlier route gave $4.1k-16.4k net).
- Live call-up modelling for Topstep.
- Written confirmations from Topstep (copying, call-up, whether an all-in bracket is acceptable in the Combine).
- Real MNQ (not QQQ proxy) re-run: the Dec 6 Yahoo MNQ check matched 47/49 trades (r 0.977); IBKR real-data check
  still pending Sunday's IB Gateway login.

Files: `data/mb/rapid/eval_grid.csv` (973 cells), `funded_grid.csv`, `instant_lightning.csv`, `lifecycle.csv`,
`bracket_mc.json`; code `qt/masterbot/rapid_eval.py`, `qt/masterbot/bracket_mc.py`.

Sources (read Dec 6 2026): [Topstep API access](https://help.topstep.com/en/articles/11187768-topstepx-api-access),
[Topstep multiple XFAs](https://intercom.help/topstep-llc/en/articles/8284218-multiple-express-funded-accounts),
[Topstep Live call-up](https://intercom.help/topstep-llc/en/articles/13747178-live-account-call-up-call-down-process),
[LucidDirect payouts](https://intercom.help/lucid-trading/en/articles/11404669-how-do-luciddirect-payouts-work),
[FundedNext Futures bots](https://helpfutures.fundednext.com/en/articles/14298560-is-the-usage-of-automated-trading-systems-eas-and-bots-allowed-in-fundednext-futures),
[Tradeify Lightning (third-party, Jun 2026)](https://damnpropfirms.com/futures-prop-firms/tradeify-instant-funding/).

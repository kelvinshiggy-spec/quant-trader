# Topstep 50K: master brief results and readiness verdict (Sunday 6 December 2026)

Answers Kelvin's "Master trading bot" brief of 6 Dec 21:33 UTC. Nothing was bought, no paid-account order was sent,
live trading stays disabled, the Noise champion is unchanged (`qt/master/champion.py` hash as pre-registered), and ORB
stays secondary. Experiments live in `qt/experimental/` and never touch production settings.

Kinds of evidence, kept apart throughout:

- **Real MNQ:** TopstepX 1-minute MNQ, 7 Oct-4 Dec 2026, 26 sessions, 31 trades. It was already seen today, so it is not
    a holdout.
- **Proxy:** the frozen champion on QQQ 1-minute bars, Jan 2016-Dec 2026, priced in today's MNQ dollars.
    - DEV = attempts started 2017-22. All choices are made here.
    - CONF = attempts started 2023-26. Seen in earlier studies, so it is confirmation, not proof.
- **Forward:** TopstepX Practice from Sunday 6 Dec, 3 PM PT. This is the only untouched holdout, judged by
    the pre-registered rules in `qt/topstep/config/preregistration.json`.

## Verdicts

| Area | Verdict | Evidence |
|---|---|---|
| Strategy | CONDITIONALLY READY | 10 years of proxy data: PF 1.46-1.52 at 1 MNQ. Real MNQ: 31 trades, same direction as the proxy, PF 1.47, but only 26 sessions. |
| Technical | CONDITIONALLY READY | Safety self-test PASSED 37/37 on TopstepX Practice (6 Dec, 3:03 PM PT). The bot has been running on Practice since then, with its heartbeat checked. Still missing: forward fills during New York hours (from Monday). |
| Evaluation (paid Combine) | CONDITIONALLY READY | Needs a passed self-test, 3-5 clean Practice sessions and your `authorize`. Expected pass rate is about 50% per attempt, not 80-90%. |
| Express Funded | CONDITIONALLY READY | Simulation only: 1 MNQ, Standard path, $2,500 cushion. CONF: 77% of accounts alive after 120 days. |
| Payouts | INSUFFICIENT DATA | No funded account yet. Simulated first payout comes a median of 67-79 trading days after funding. |
| Five accounts | NOT READY | Start with one. The fleet code is tested offline only, and identical trades give no diversification. |
| Live trading | NOT READY | Topstep bans the API on Live Funded accounts. Personal live trading is gated (PR #12). |

## 1. Baseline check (real MNQ, 26 sessions)
- **Verified from the bot's own output:** 31 trades, +$2,027 at 1 MNQ after $1.24/trade, PF 1.47, win rate 48.4%,
    worst day -$704, best day +$1,963.
- **Proxy on the same sessions:** 31 trades, same first direction on all 18 traded days, $2,613 in today's dollars.
- **Why real is lower (-$586):** the trade-by-trade match on Kelvin's Mac (`replay`, 6 Dec 21:52 UTC) splits it
    into three parts. Commissions are not the cause: $38 on both sides.

    | Group | Trades | Real MNQ | Proxy | Difference |
    |---|---|---|---|---|
    | Same entry and exit minute | 22 | $816 | $914 | -$98 (price path and fill prices: MNQ vs scaled QQQ) |
    | Different entry or exit minute | 8 | $853 | $1,690 | -$837 (MNQ's own bars hit a stop, target or signal at another time) |
    | Trade on one side only | 1 + 1 | $358 | $9 | +$349 |

    The main cause is the data, not execution assumptions or costs. MNQ futures and QQQ do not follow exactly the same
    intraday path, so 8 of 31 trades left at a different minute. The real-MNQ run uses MNQ's own bars, so it is the
    better estimate. Slippage is modelled identically in both and cannot be measured until forward fills exist.

## 2. Rules verified today (help.topstep.com)
The rule engines (`qt/topstep/config/topstep_rules.json`, `compliance.py`) are per account kind: Combine, Express
Funded (Standard or Consistency payout path), Practice, and Live (always refused).

Re-read today:
- **Consistency at Topstep:**
    - Combine: best day at most 55% of profit, otherwise the target rises to best day / 0.55. The best day locks at
    3:10 PM CT.
    - XFA Consistency path: largest day at most 40% of net profit, at least 3 trading days, resets after each payout.
- **Payout Policy:**
    - Caps: Standard $2,000, Consistency $3,000; double ($4,000 / $6,000) with the DLL bought at Combine checkout.
    Yours has it.
    - Minimum $125. Up to 50% of balance. 90/10 split.
    - Standard needs 5 winning days of at least $150 and positive profit since the last payout.
    - After any payout the MLL is permanently $0.
    - Requests Sunday 5 PM CT to Friday 5 PM CT.
- **XFA parameters (page dated 3 Nov 2026):** up to 5 active XFAs; the payout path is chosen at activation;
    Back2Funded allows 2 reactivations.
- **Unchanged from this morning:** target $3,000; MLL $2,000 trailing end-of-day, checked in real time, locks at
    $50,000; 2 minimum days; 50 micros; DLL $1,000; XFA starts at 20 micros; API banned on Live; own device only; no
    VPN/VPS; trading hours and holiday closes; news-day caps.
- **Flagged, not verified:**
    - The higher XFA scaling tiers are an image we cannot read. The bot trades 1 MNQ funded, far below any tier.
    - The DLL payout-cap doubling is labelled "limited-time".

## 3. Replay of the trade sequence at 1-10 MNQ and adaptive
`python -m qt.topstep replay` walks the trades one at a time through the 50K Combine.
- An intraday touch of the MLL fails the account at that trade's time. Later profits are not counted.
- The DLL ends the day without failing the account.
- The target is max($3,000, best day / 0.55), with at least 2 trading days.

**Real MNQ, first start 7 Oct 2026** (output on Kelvin's Mac, `data-local/topstep/replay_real.json`):

| Size | Result | When | Trading days | Net $ | Worst day | Reason |
|---|---|---|---|---|---|---|
| 1 MNQ | not finished | - | 18 | +2,027 | -704 | data ended at 68% of the target; never near the MLL |
| 2 MNQ | not finished | - | - | about +4,050 | -1,000 (DLL) | the +$3,926 best day raised the target to about $7,140 (consistency) |
| 3 MNQ | FAILED | 4 Nov 10:00 ET | 6 | -1,377 | -1,000 | MLL touched intraday (open loss -$626 on top of earlier losses) |
| 4 MNQ | FAILED | 2 Nov 10:30 ET | 3 | -1,169 | -1,000 | MLL touched intraday |
| 5 MNQ | FAILED | 2 Nov 10:30 ET | 3 | -961 | -1,000 | MLL touched intraday |
| 6 MNQ | FAILED | 2 Nov 10:30 ET | 3 | -753 | -1,000 | MLL touched intraday |
| 7-10 MNQ | FAILED | 30 Oct 10:30 ET | 2 | -546 to 0 | -2,000 to -2,078 | MLL touched intraday |
| Adaptive plan | FAILED | 17 Nov 11:00 ET | 12 | -785 | -1,000 | MLL touched intraday (3 MNQ, open loss -$1,084) |

Rows are from a photo of the Terminal. The 1 and 2 MNQ rows were partly cut off, so their "not finished" outcome
comes from the summary and totals.

**Every start date inside these 43 business days:**
- No size passed; the window is too short.
- 1 MNQ never failed.
- 2 MNQ failed 2% of starts.
- 3-10 MNQ failed 72-98% of starts.
- The adaptive plan failed 16% of starts; the rest were still open when the data ended.

**Reading:** late October to mid-November 2026 was a losing stretch for the champion. On real MNQ it would have ended
any Combine started on 7 Oct at 3 MNQ or more, including the adaptive plan. 1 MNQ would have survived and been
68% of the way to the target. This is one draw from the roughly 50% of adaptive attempts that fail. It does not
change the pre-registered plan (no tuning on this data).

**Chained attempts:** fail, reset, start again, on proxy starts. This is what decides the plan:

| Plan | Funded within about 2 years | Median sessions to funded | Mean attempts | Mean Combine fees |
|---|---|---|---|---|
| 1 MNQ, DEV / CONF | 97% / 88% | 97 / 93 | 1.1 | $476 / $571 |
| Adaptive, DEV / CONF | 100% / 99% | 47 / 46 | 1.8-2.0 | $298 / $358 |

The adaptive plan fails more single attempts, but it reaches a funded account about twice as fast and more cheaply,
even after resets. That is why it stays the plan. 1 MNQ remains the choice if you would rather avoid individual
failures than save time and fees.

**Proxy, every start date 2016-2026 (about 2,700 attempts per size):**

| Size | Pass | Fail | Median days to pass | Within 2 / 5 / 10 / 20 days |
|---|---|---|---|---|
| 1 MNQ | 75.2% | 18.4% | 53 | 0.0 / 0.3 / 1.9 / 7.3% |
| 2 MNQ | 47.2% | 52.8% | 23 | 0.0 / 2.1 / 8.7 / 21.0% |
| 3 MNQ | 37.5% | 62.5% | 14 | 0.3 / 4.2 / 13.3 / 27.0% |
| 4 MNQ | 28.0% | 72.0% | 10 | 0.6 / 5.4 / 14.8 / 22.5% |
| 5 MNQ | 22.0% | 77.9% | 9 | 0.7 / 5.7 / 12.9 / 18.8% |
| 6 MNQ | 20.0% | 80.0% | 9 | 0.7 / 5.0 / 11.5 / 16.1% |
| 7 MNQ | 15.6% | 84.4% | 9 | 0.3 / 4.3 / 9.5 / 13.3% |
| 8 MNQ | 12.5% | 87.5% | 9 | 0.3 / 3.0 / 7.2 / 10.7% |
| 9 MNQ | 12.2% | 87.7% | 9 | 0.4 / 3.1 / 6.9 / 9.8% |
| 10 MNQ | 9.6% | 90.3% | 11 | 0.2 / 2.3 / 4.6 / 7.3% |
| Adaptive (pre-registered plan) | 49.6% | 50.4% | 17 | 1.0 / 5.5 / 13.9 / 30.0% |

"Adaptive" means 3 MNQ, no new entries after +$1,350 in a day, 1 MNQ after 2 losing days, and 1 MNQ within $1,000
of the target.

**Monte Carlo (10,000 paths of 20-session blocks, adaptive plan):**
- Pass 48.2%; spread across batches 46.1-50.5%.
- Median 16 trading days to pass (mean 19.1).
- Pass within 2 / 5 / 10 / 20 days: 1.1% / 5.6% / 15.0% / 30.7%.

## 4. What stops it passing (ranked by effect on pass probability)
1. **Fixed-dollar barriers versus size.** This is the dominant cause.
    - The champion makes about +$26 per day per MNQ, with a daily swing of about $263.
    - At n MNQ the $2,000 loss limit is 7.6/n daily swings away, while the edge per swing stays the same.
    - Above 2 MNQ, luck decides most attempts. 7-10 MNQ fail 84-90% of the time.
    - Fix: the adaptive plan, or 1 MNQ when pass probability matters more than time and fees.
2. **Too little edge to pass quickly.** At 1 MNQ the $3,000 target is about 115 average days of edge away.
    - Passing in 2-5 days happens only on lucky runs: 1-6% at any size.
    - Nothing in the variant search added edge (section 5).
3. **Bad stretches (regimes).** Examples: 2025 starts passed 12%; the worst 60 days were -$2,251 per MNQ.
    - No filter chosen on 2017-22 predicted them (follow-up study).
    - The 20-day trend filter raises the pass rate but halves the speed (section 5).
4. **Consistency rule.** A big day (for example +$1,963 at 1 MNQ on real MNQ) raises the target to best day / 0.55.
    - The $1,350 day stop limits this.
5. **Costs (minor).** Doubling slippage and commission cuts the pass rate by only 1.4 points (44.1% to 42.7%).
6. **Exits, R:R, entry window, session.** No measurable effect (section 5).
7. **Execution and software.** Unknown until forward data exists.
    - The pre-registered fidelity rule (≥90% matching entries, ≤2 ticks slippage, zero breaches) will measure this.

## 5. Improvement loop (`qt/experimental/topstep_lab.py`, journal in `data/topstep/lab/journal.json`)
**Acceptance bar, set before the run:**
- DEV Combine pass rate +5 points or more;
- DEV funded net per year not lower;
- block-bootstrap P(better mean daily $) of at least 0.90.

The same engine reproduces the champion. Pass rates in this table use day-level paths, so they sit about 10 points
below the trade-level figures. The comparison between variants is like-for-like.

| Variant (all others = champion) | DEV pass | DEV days | DEV funded $/yr | DEV PF | P(better) | CONF pass | CONF funded | Decision |
|---|---|---|---|---|---|---|---|---|
| Champion (stop 2 widths, target 3 = 1:1.5) | 44.1% | 32 | 4,514 | 1.52 | - | 46.7% | 2,781 | baseline |
| R:R 1:1 | 45.7% | 32 | 4,539 | 1.49 | 0.12 | 43.1% | 2,481 | reject |
| R:R 1:1.25 | 46.9% | 36 | 4,402 | 1.50 | 0.17 | 46.7% | 2,875 | reject |
| R:R 1:2 | 49.4% | 34 | 4,459 | 1.51 | 0.28 | 45.5% | 2,988 | reject |
| R:R 1:2.5 | 49.4% | 36 | 3,728 | 1.46 | 0.01 | 46.2% | 3,115 | reject |
| R:R 1:3 | 46.8% | 37 | 3,752 | 1.47 | 0.03 | 44.9% | 3,171 | reject |
| Dynamic R:R (no target, signal exit) | 48.7% | 39 | 3,774 | 1.47 | 0.01 | 44.8% | 3,088 | reject |
| Tighter stop 1.5 | 46.9% | 35 | 4,431 | 1.50 | 0.18 | 46.2% | 2,659 | reject |
| Wider stop 3 | 47.8% | 33 | 4,560 | 1.47 | 0.09 | 44.2% | 2,209 | reject |
| Break-even after +1 width | 44.8% | 30 | 4,491 | 1.53 | 0.36 | 41.5% | 1,254 | reject |
| Trailing stop 2 widths | 49.5% | 36 | 5,196 | 1.56 | 0.82 | 47.6% | 1,806 | reject (bootstrap; CONF funded down) |
| Trailing 1.5, no target | 46.2% | 33 | 4,843 | 1.58 | 0.64 | 42.4% | 2,392 | reject |
| Flat by 15:00 ET | 41.9% | 32 | 2,407 | 1.37 | 0.01 | 44.1% | 1,933 | reject |
| No entries before 10:30 | 45.3% | 35 | 4,146 | 1.48 | 0.03 | 46.5% | 1,316 | reject |
| No entries after 14:00 | 48.8% | 41 | 2,788 | 1.41 | 0.01 | 44.8% | 1,993 | reject |
| NY open only (entries to 12:00) | 46.6% | 45 | 2,590 | 1.43 | 0.00 | 41.7% | 1,220 | reject |
| Breakout-strength confirmation | 46.0% | 39 | 3,283 | 1.51 | 0.02 | 47.7% | 1,626 | reject |
| Skip FOMC days | 48.4% | 36 | 5,295 | 1.62 | 0.92 | 45.2% | 2,313 | reject (+4.3 pts; CONF worse) |
| Skip CPI/payroll days | 50.7% | 41 | 3,524 | 1.48 | 0.02 | 45.8% | 1,668 | reject |
| Skip low-volatility regime | 45.4% | 41 | 3,439 | 1.55 | 0.00 | 51.5% | 1,678 | reject |
| Skip extreme volatility | 43.1% | 41 | 3,029 | 1.48 | 0.00 | 48.5% | 2,154 | reject |
| Skip gaps > 1% | 37.6% | 34 | 2,688 | 1.42 | 0.00 | 38.8% | 2,202 | reject |
| 20-day trend alignment | 53.9% | 66 | 2,550 | 1.63 | 0.00 | 61.2% | 1,228 | reject (half the trades, twice as slow); research shadow only |
| Nasdaq-vs-S&P strength | 45.6% | 36 | 3,844 | 1.51 | 0.16 | 46.4% | 2,220 | reject |

**ORB, independently and combined** (trade-level, adaptive Combine plan, funded 1 MNQ):

| Setup | Pass DEV / CONF | Funded $/yr DEV / CONF | Funded alive 120 days DEV / CONF |
|---|---|---|---|
| Noise | 55.7% / 50.4% | 4,485 / 2,777 | 86% / 77% |
| ORB | 45.2% / 29.9% | 2,946 / 228 | 70% / 81% |
| Both | 44.1% / 28.9% | 5,029 / 2,330 | 55% / 35% |

ORB stays secondary (research only). Combining them is faster (median 14-18 days) but fails more often.

**Sessions:**
- The champion is defined on the New York cash session (opening range against the previous close, 30-minute
    checks 10:00-15:30 ET). Restricting it to the open, morning or midday lowered results (table above).
- Asian, London and overnight sessions would need a different strategy. The Dec 6 study of ICT/ORB/session setups on
    50 instruments found none that passed (PR #7).
- The 26 real 24-hour MNQ sessions are too few to test new sessions without overfitting.
- Best session for evaluation and funded trading: the full NY session, as frozen.

**Result: no variant beat the frozen champion.** Recommended for production: unchanged.

## 6. Express Funded: payout path and withdrawals (`qt/topstep/funded_study.py`)
Tested 90 settings:
- path: Standard or Consistency;
- cushion: $0 to $3,500;
- withdrawal: maximum, or capped at $1,000 or $500;
- funded size: 1-3 MNQ.

The choice was made on DEV and matches the current setting: **1 MNQ, Standard, keep $2,500, withdraw the maximum
allowed**.

| 1 MNQ, $2,500 cushion, max withdrawal | Alive 120 days | P(1st / 2nd / 3rd payout in a year) | Median days to 1st | Net $/month |
|---|---|---|---|---|
| Standard, DEV | 86% | 89 / 85 / 76% | 79 | 374 |
| Standard, CONF | 77% | 76 / 66 / 65% | 67 | 231 |
| Consistency, DEV | 88% | 88 / 58 / 24% | 96 | 262 |
| Consistency, CONF | 82% | 64 / 45 / 18% | 86 | 122 |

- Consistency gives a bigger first payout but far fewer repeat payouts. Standard is preferable.
- Smaller withdrawals did not raise long-run net.
- A $0 cushion halves survival (Standard CONF alive 23%).
- 2-3 MNQ funded raises speed but kills survival (alive 120 days 7-21% in CONF).

## 7. One to five accounts (`qt/topstep/robust.py`)
Setup: staggered weekly, same signal on every account (fully correlated), $85/month per Combine plus $14.50 API,
replacing failed accounts, one year.

| Accounts | Net/month DEV | Net/month CONF | P(losing year) CONF | Cash reserve p90 | P(2+ funded lost the same day) CONF |
|---|---|---|---|---|---|
| 1 | $265 | $124 | 24% | $939 | - |
| 2 | $533 | $256 | 23% | $1,534 | 22% |
| 3 | $789 | $380 | 22% | $2,129 | 30% |
| 4 | $1,036 | $496 | 22% | $2,860 | 32% |
| 5 | $1,273 | $604 | 22% | $3,489 | 34% |

Accounts multiply both profit and loss, because the trades are identical. Expansion plan:
- one Combine first;
- add a slot only after the payouts already received exceed $1,500 per open slot (PR #12 ladder);
- maximum 5.

## 8. Answers to the 20 questions
1. **Did the $2,027 strategy pass at any size?** No, not in 26 sessions.
    - 1 MNQ reached 68% of the target without risk to the account.
    - 2 MNQ's big day triggered the consistency rule.
    - 3-10 MNQ and the adaptive plan all touched the MLL (30 Oct-17 Nov).
2. **Rule breaches:** none in compliant sizes; MLL touches at larger sizes are listed in the replay.
3. **What prevented passing:** see section 4. Mainly the barrier-to-size problem, plus too little time in a
    26-session sample.
4. **What needed fixing:** sizing (adaptive plan), the funded cushion, and the MLL-room rule (fixed this morning).
    No strategy change was earned.
5. **Implemented today:**
    - the 1-10 MNQ replay tool;
    - the local status page with a virtual Combine;
    - the bot writes a status file;
    - the funded path study;
    - the Monte Carlo and 1-5 account study;
    - the 23-variant lab;
    - the pre-registration amendment (your decision).
6. **Best validated strategy:** the frozen Noise champion.
7. **Evaluation size:** the adaptive plan (base 3 MNQ). 1 MNQ only if you prefer about 75% pass at about 53 days
    and higher monthly fees.
8. **Funded size:** 1 MNQ.
9. **R:R:** the champion's 1:1.5 (stop 2, target 3 noise widths). Nothing from 1:1 to 1:3 was reliably better.
10. **Session:** the NY cash session, entries 10:00-15:30 ET as frozen.
11. **Evaluation pass probability:** about 45-50% per attempt (CONF 50.4%, Monte Carlo 48.2%). 80-90% is reachable
    only at 1 MNQ (75%), and costs about 3x the time.
12. **Speed:** median 16-17 trading days among passes. 5.5% within 5 days, about 1% within 2 days.
13. **First payout eligibility:** 76-89% of XFAs within a year. Per Combine attempt, about 0.5 x 0.8 = about 40%.
14. **Time to first payout:** Combine median about 17 trading days, plus funded median 67-79 trading days. About
    4-5 months in total.
15. **Payout path:** Standard.
16. **Withdrawal:** the maximum allowed (50% of balance, cap $4,000) while keeping $2,500 in the account.
17. **Net per month, CONF (DEV):**
    - 1 account: $124 ($265);
    - 3 accounts: $380 ($789);
    - 5 accounts: $604 ($1,273).
18. **Costs and failure risk:**
    - fees: $85/month per Combine + $14.50 API;
    - P(losing year): 22-24% (CONF);
    - reserve needed (p90): $939 for 1 account, $3,489 for 5.
19. **Compliant with verified rules:** yes, for every rule we could read. Two items are flagged in section 2, and
    neither affects 1 MNQ funded trading.
20. **Ready for real-time paper:** yes. The self-test passed 37/37 and the bot has been running on Practice since
    6 Dec 3:03 PM PT. The first possible trade is Monday 7 Dec after 7 AM PT.
21. **Before trading the paid Combine:**
    - self-test passed (done 6 Dec);
    - 3-5 Practice sessions that meet the fidelity rule;
    - you run `authorize`.
22. **Before real-money execution:** not possible on Topstep Live by API. Personal IBKR live has its own gate
    (60 forward trades, $26k, drills, your written authorization).

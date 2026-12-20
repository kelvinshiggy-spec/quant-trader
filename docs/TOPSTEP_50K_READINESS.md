# Topstep 50K: final optimization, compliance and readiness (Sunday 6 December 2026)

Paper/simulated accounts only. Nothing traded, nothing bought by me, live trading off, the frozen Noise champion and
the IBKR paper bot untouched. **Base** = trades priced at today's MNQ value; **real-MNQ haircut** = every trade $ x0.875
(the Dec 6 real-MNQ check: real MNQ $3,559 vs proxy $4,069 on 49 recent trades). Settings were chosen on attempts
started 2017-2022 (DEV); every headline number is attempts started 2023-2026 (CONF, not a clean holdout: it was
examined on Dec 6, so treat it as confirmation, not proof).

## 1. Best evaluation configuration
Noise champion (frozen entries/exits), Topstep 50K Combine, **No Activation Fee path with the $1,000 Daily Loss Limit**:
- **3 MNQ**, no new entries once the day is **+$1,350**, and **1 MNQ after 2 losing days in a row** until a winning day.
- NY session only (10:00-15:30 ET checks, flat 15:59 ET), no entries within 5 minutes of CPI/NFP/PPI/FOMC windows.
- Chosen by the pre-set rule "most passes within 20 sessions among settings with >= 50% DEV pass rate".

| 2023-26 starts | Base | Real-MNQ haircut |
|---|---|---|
| Pass per attempt | **43.9%** (90% CI 30-58%) | **51.8%** |
| Fail (MLL breach) | 55.9% | 47.6% |
| Median trading days, passing attempts | 25 (quartile 16) | 32 (quartile 19) |
| Sessions per pass incl. failed attempts | 54 (~2.6 months) | 59 |
| Eval cost per pass ($85/month) | ~$312 | ~$317 |
By start year: 2017-19 58-60%, 2020 49%, 2021 35%, 2022 45%, 2023 59%, 2024 67%, **2025 10%**, 2026 39%.

## 2. Fastest statistically defensible passing time
**About 4-5 weeks (median 22-25 trading days) for an attempt that passes.** Passing in 5-10 days is *not* supported:
the best real-strategy setting reaches only ~6% within 10 days at this risk; settings that push it to 10-13% (4-6 MNQ)
cut the pass rate to 29-35% (more resets, and repeated aggressive blow-ups look like Topstep's banned "account
stacking"). 2-5 days: 0-1.5%. Topstep's 2-day minimum + 55% consistency makes a 2-day pass need a 2-day $3,000 run.

## 3. Probability of passing within each window (2023-26 starts, attempts that started on each day)
| Setting | 2 d | 3 d | 5 d | 10 d | 15 d | 20 d | 30 d | Any time |
|---|---|---|---|---|---|---|---|---|
| **Pick: 3 MNQ, +$1,350 day stop, 1 MNQ after 2 losing days** | 0.1% | 0.3% | 1.3% | 5.9% | 10.8% | 16.4% | 27.9% | **43.9%** |
| same, real-MNQ haircut | 0.1% | 0.2% | 0.6% | 4.7% | 8.7% | 14.7% | 24.7% | 51.8% |
| 3 MNQ + 1 MNQ when < $1,000 to target | 0.1% | 0.4% | 1.5% | 5.7% | 12.0% | 19.4% | 29.5% | 43.8% |
| 3 MNQ, $450/MNQ day stop (Dec 6 pick) | 0.1% | 0.3% | 1.2% | 6.2% | 11.6% | 18.9% | 30.9% | 39.7% |
| 2 MNQ, $450/MNQ day stop | 0% | 0% | 0.5% | 2.0% | 5.9% | 11.0% | 20.0% | 46.7% |
| 1 MNQ | 0% | 0% | 0% | 0.3% | 1.5% | 2.0% | 4.0% | 84.0% |
| Volatility-adjusted ($1,200 risk/trade) | 0.2% | 1.3% | 3.6% | 8.4% | 13.8% | 19.5% | 27.6% | 40.3% |
| Remaining-drawdown sizing (50%) | 0% | 0.2% | 0.9% | 3.7% | 7.3% | 10.9% | 19.8% | 57.9% |
| Profit-target sizing (remaining / $500) | 0% | 0% | 0.1% | 2.4% | 6.9% | 10.3% | 18.7% | 62.0% |
| 4 MNQ, $300/MNQ day stop (fastest median) | 0.3% | 0.8% | 2.9% | 9.8% | 18.9% | 25.9% | 31.2% | 34.8% |
| ORB 60-min (secondary), best | 0% | 0% | 0.5% | 4.2% | 9.0% | 13.6% | 18.7% | 29.0% (3 MNQ) |
Families tested (118 Noise settings + 6 ORB, each also with the haircut): fixed vs adaptive size, volatility-adjusted
risk, remaining-drawdown, profit-target, consistency-aware day stops, personal daily loss caps, consecutive-loss
cuts, near-target size reduction, room guard, firm DLL on/off. R:R and stop variants, London/Asian sessions: already
exhausted on Dec 6 (42 challengers, 78,400 ORB cells, HistData sessions): Noise loses outside NY; not re-run.
ORB stays research/shadow: it passes less and slower than Noise at every size.

## 4. Best funded configuration (Express Funded 50K)
**1 MNQ, Standard payout path, retained cushion $2,500, Topstep DLL $1,000 (from checkout; payout cap $4,000).**
| 2023-26 starts | Base | Haircut |
|---|---|---|
| Alive after 60 / 120 / 250 sessions | 91% / **77%** (CI 60-92%) / 66% | 85% at 120 |
| First / 2nd / 3rd payout | **76%** / 66% / 65% | |
| Payouts per account per year (after 90/10) | **$2,777** (median $3,263), 3.5 payouts | $2,408 |
| Median sessions from funding to first payout | 68 | |
Standard beats Consistency (40% rule) at every cushion: Consistency pays $1,220-1,734/yr vs Standard $2,090-3,025.
Cushions (Standard, DLL): $1,000 $2,090 (alive 41%), $1,500 $2,788 (65%), **$2,000 $3,025 (77%)**, **$2,500 $2,777
(77%)**, $3,000 $2,504 (82%). DEV prefers $2,500 (the $2,000-2,500 band is flat); 2 MNQ funded halves survival.
The checkout DLL adds ~+$170/yr per account (base) and +4 points survival on DEV.

## 5. Best payout path
Standard path: 5 winning days of $150+ -> request; the MLL drops to $0 after the first payout, so the cushion IS the
account's life. Back2Funded ($549 with DLL, only before any payout, within 30 days): worth buying if an XFA breaches
before its first payout and fewer than 5 accounts are funded (it skips ~50 sessions of Combine for ~$240 more than the
expected Combine cost per pass).

## 6. Recommended withdrawal schedule
At every eligibility point (5 winning days >= $150 since the last payout, net positive since the last payout) request
**min(50% of balance, $4,000, balance - $2,500)**, only if >= $125. Typical: first payout ~3 months after funding, then
about every 2 months. Request on a weekday before 12 PM CT for same-day Prop-to-Brokerage (US), no fee.

## 7. Expected net payouts (one-year programme, $85/month Combines, $14.50/month API, 2023-25 starts)
| Programme | Payouts | Fees | Net mean | Net median | Worst 10% | P(loss) | 5 funded reached |
|---|---|---|---|---|---|---|---|
| 1 account slot (replace on failure) | $1,967 | $526 | **$1,441** | $1,638 | -$905 | 24% | - |
| 5 slots, one new Combine a week | $8,945 | $1,924 | **$7,020** | $7,482 | -$3,404 | 24% | 99% (median 72 sessions) |
| 5 slots, haircut | $6,877 | $2,396 | $4,482 | $5,753 | -$5,444 | 35% | 88% |
| 5 slots, Live call-up after payout #5 | $1,805 | $1,862 | -$57 | -$331 | -$3,404 | 59% | |
| 5 slots, Live call-up after payout #10 | $4,213 | $1,894 | $2,319 | $1,811 | -$3,404 | 29% | |
2017-22 starts: 5 slots net $15,502 (P(loss) 9%). All five accounts trade the same signal on the same days: no
diversification. A Live call-up closes **all** XFAs (Topstep, can't be declined) and the API can't trade Live, so the
automated programme ends there; Live starts at 20% of the combined XFA balances (min $10,000, rest in reserve) and
must be traded by hand.

## 8. Topstep rules implemented (official help centre, read 2026-12-06; qt/topstep/config/topstep_rules.json)
Combine: $3,000 target; $2,000 MLL trailing end-of-day balance, locks at start, breached in real time incl. unrealized;
55% consistency (target becomes best day / 0.55); 2 min days; 5 minis / 50 micros; optional $1,000 DLL (flatten until
5 PM CT, not a violation, fixed at checkout, carries to XFA). XFA: $0 start, MLL -$2,000 trailing, locks $0, $0 after
any payout; scaling plan (chart image unreadable: we cap at 1 MNQ, far below any tier); 5 XFAs max; copier allowed up
to $750K buying power; inactivity > 30 days closes. Payouts: Standard / Consistency rules, caps $2k/$3k ($4k/$6k with
checkout DLL), min $125, 90/10. Back2Funded. Sessions: day 5 PM-3:10 PM CT, flat by 3:10 PM CT, holiday table (Dec 24
early, Dec 25 + Jan 1 closed). Tier 1 news (CPI/NFP/PPI 7:25-7:35 CT, FOMC 12:55-1:05 + 1:25-1:35 CT): MNQ new opens
capped (50K: 3 micros) -> bot makes no entries in window +/- 5 min; calendar through 2027-12-31 (BLS + Fed).
Prohibited: HFT, SIM-fill exploits, orders outside the BBO, full max size into news, account stacking, hedging across
accounts, external/slow data feeds (bot now trades on Topstep's own MNQ bars), VPS/VPN/remote servers (bot refuses
cloud markers and non-Mac platforms). API: Combine/XFA/Practice yes, Live no. Live: all XFAs close on call-up.

## 9. Compliance and risk-management test results
Central engine `qt/topstep/compliance.py`; the runner can only reach TopstepX through `GuardedBroker`, which checks
every order with a fresh broker snapshot. Opening orders need all 30+ checks; exits/stops always pass if they reduce the
position. **24 offline tests pass** (tests/test_topstep_compliance.py, tests/test_topstep_runner.py): authorization
(Practice allowlist; Combine needs your signed authorization file + a passed Practice self-test < 7 days; Live/unknown
never), own device, rules freshness (blocks after 14 days without re-verification), news-calendar coverage, session /
holidays / weekend / flat time, Tier 1 windows, connection, API silence, stale market data, stale account,
position + balance reconciliation, no pyramiding, working-entry and duplicate client-id prevention, mandatory stop on
the correct side, stop distance, risk per trade, firm DLL bound, personal daily loss cap, daily profit stop, 45%
consistency guard, target-reached stop, losing-streak breaker, pacing + entries/day (anti-HFT), slippage guard,
inside-BBO for limits, firm + bot position limits, never full size, cross-account hedge block, aggregate risk across
accounts, MLL room + 1.25x margin; kill switch (cancel all + flatten), persistent state across restarts, end-to-end
runner with a fake TopstepX. **Not yet run against TopstepX**: `python -m qt.topstep selftest` does all of it on your
Practice account (needs your API key and the market open).

## 10. Remaining blockers
1. Practice self-test on the real TopstepX API (needs the account + API key; field names of a real account and the
   account naming are unverified until then).
2. Real-MNQ check via TopstepX bars and IBKR (`mnq-check`): the haircut 0.875 is from 49 Yahoo-priced trades only.
3. Your explicit authorization for the Combine (and separately for any XFA; XFA trading is also off in code).
4. Statistics: base pass rate 43.9% (CI 30-58%) is under your 50% gate; it clears 50% only with the real-MNQ haircut
   (51.8%) and in DEV (51.2%). 2025 starts passed only 10%. Funded survival meets your 60% gate (77%, CI 60-92%).
5. Multi-account process (one runner per account + shared aggregate check) is designed and tested in the engine but
   the 5-account launcher is not built (not needed until a second account exists).
6. Ask Topstep in writing: resting take-profit limit orders vs "orders outside the best bid/offer"; bot behaviour
   if called up to Live.
7. IBKR: Sunday 1-MNQ order-path test still pending (separate thread); the IBKR bot keeps running.

## 11. Exact account and checkout options
Trading Combine **$50K**, path **No Activation Fee**, **Daily Loss Limit ON** ($85/month; path and DLL can't be changed
later). If the Standard path also offers the DLL at checkout, it's equivalent in cost per pass. Referral code (50% off
first month until Dec 7) if you have one. Then: Dashboard -> Accounts -> Add-ons -> **Activate Practice Account**;
ProjectX API at dashboard.projectx.com with code **topstep** ($14.50/month); at XFA activation choose **Standard**
payout path. Don't buy more Combines yet; add them one a week after the first one runs cleanly (your approval).

## 12. GO / NO-GO
- **GO now:** Practice connection, safeguard self-test and Practice forward run on your Mac (docs/TOPSTEP_SETUP.md).
- **NO-GO today for trading the paid Combine.** It becomes a conditional GO when the Practice self-test passes, 3-5
  clean Practice sessions are logged, and you authorize it. The statistics are borderline on your 50% gate (44% base /
  52% real-MNQ); the money at risk is the $85/month fee, not capital.
- **NO-GO:** live trading, Live Funded automation (banned by Topstep), martingale/all-in "fast pass" modes, buying the
  other four Combines before the first account has run cleanly.

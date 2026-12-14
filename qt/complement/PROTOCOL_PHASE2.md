# Phase 2 protocol (pre-registered before any phase-2 result)

Written 2026-12-14 ~14:10 UTC (Mon 6:10 AM PT), before any phase-2 computation, in response to Kelvin's 2026-12-14
04:48 UTC list (real futures data, Asia/London sessions, causal Noise-inactive strategies, >65% pass without a slower
median or worse funded survival, forward shadow, Friday report) and the gap list (funded sizing/daily stop, payout timing
and cushion, news days, correlated MLL hits across five copied accounts, live slippage). Production untouched.
Same data budget, criteria A-D and verdict rules as PROTOCOL.md; selection on 2016-22 only, 2023-Nov 2026 once.

## New candidate families (cloud data, all causal: every condition known at the decision bar)
* **P  Pre-open drift** (Boyarchenko, Larsen & Whelan 2023 "The Overnight Drift"; Topstep's trading day runs
  5 PM - 3:10 PM CT, so a 04:00-09:30 ET hold is allowed and never overlaps Noise, which first trades at 10:00 ET).
  Long at the open of the 04:00 / 06:00 / 08:00 ET bar, exit at the 09:30 ET open; protective stop 2 x the prior
  14-day mean |04:00->09:30 move|. 3 variants. Equity indices + MGC (ETF pre-market prints, futures costs).
* **A  Late breakout on Noise-quiet days**: only if no Noise signal has fired by 13:00 ET (checked causally at each
  30-min check), enter on the first 1-min close beyond the session high/low made before 13:00, between 13:00 and
  15:00 ET; stop at the session midpoint; target 1.5R or the close. 2 variants (with / without VWAP side confirm).
Both families join the 120 phase-1 tests in the BH correction (q <= 0.10 over all tests).

## Combine policy search for >65% pass (MNQ Noise entries/exits unchanged)
Pre-set grid, chosen on DEV starts 2017-22, judged once on CONF starts 2023-Nov 2026:
base 2 / 3 MNQ x daily profit stop {none, $900, $1,350} x firm DLL {$600, $1,000} x taper {as approved, none} x
step sizing {off; 2 MNQ until the MLL cushion exceeds $2,500 then 3; 3 MNQ until +$1,500 then 2}.
Target (all on CONF): pass_final >= 65% AND median sessions to pass <= 33 (approved plan 28 + 5) AND fail<=20 not
higher than the approved plan AND funded alive-120 not lower. A policy meeting this on DEV and CONF is reported as a
CANDIDATE POLICY (Kelvin decides); nothing changes this week.

## Funded stage (XFA, MNQ Noise)
Grid: size 1 / 2 MNQ x daily loss stop {none, $500, $750} x cushion kept after payouts {$1,500, $2,500, $3,500} x
payout request {as soon as eligible, only once the balance exceeds cushion + $1,000}. Chosen on DEV (max mean
payouts over 250 sessions subject to alive-250 >= 80%), judged once on CONF.

## News, correlation, slippage (descriptive, no selection)
* Noise P&L on CPI / NFP / PPI / FOMC days vs other days; FOMC 14:00 and 14:30 ET checks fall inside Topstep's Tier-1
  windows (13:55-14:05, 14:25-14:35 ET; 50K Combine micro cap 3, pending orders do not fill).
* Five copied accounts: distribution of the most XFAs breached within any 10-session window per simulated year.
* Combine fills this week vs the shadow's expected fills (Friday, from the Combine thread's data).

## Real futures and Asia/London (needs Kelvin's approval of a read-only Mac session)
Free sources: Yahoo MNQ=F / NQ=F / MGC=F / GC=F / YM=F / MYM=F / CL=F / 6E=F (1h ~2 years, 5m ~60 days); HistData
24-hour XAUUSD / NSXUSD / SPXUSD / WTI / EURUSD 1-min already on the Mac; TopstepX MNQ 1-min since 2026-10-07.
Dukascopy is on this environment's allow-list but answered HTTP 429 (rate limited) on 2026-12-14.
Session families on 24h data: Noise and ORB anchored at Tokyo 19:00 ET, London 03:00 ET, plus pre-open drift; the
same A-D criteria; 1h Yahoo bars are only used to replicate the sign and size of hourly-resolution effects.

## Amendment 2026-12-14 14:10 UTC (before any 24-hour result; Kelvin approved the Mac session at 14:02 UTC)
24-hour data source on the Mac: Dukascopy 1-minute bid candles (free; the cloud gets HTTP 429), symbols XAUUSD (MGC),
USA30IDXUSD (MYM), USATECHIDXUSD (MNQ), USA500IDXUSD (MES), LIGHTCMDUSD (MCL), EURUSD (M6E), 2016-01 .. 2026-12-11.
Sessions inside Topstep's trading day (18:00 ET -> 16:10 ET): **Tokyo** 19:00 ET for 480 min, **London** 03:00 ET for
390 min (ends 09:30 ET), plus **US** 09:30 ET for 390 min as a CFD-vs-ETF fidelity check. Families on each: N (Noise rule,
checks every 30 min), O (ORB 60-min, frozen params), R (range fade), V (NR7/NR4 on that session's range). Drift family
on 24-hour data: long 18:00 -> 09:30, 02:00 -> 09:30, 02:00 -> 04:00 ET (Boyarchenko et al. European-open window).
Same A/B criteria; BH over all phase-1 + phase-2 tests. Yahoo MNQ=F / MGC=F / MYM=F (1h ~2y, 5m ~60d) are used only to
measure CFD-vs-futures fidelity (return correlation, sign agreement), never to choose a rule.

# Complementary strategies and multi-market study: pre-registered protocol

Written 2026-12-13 ~23:15 UTC (Sun 3:15 PM PT), **before any result of this study was computed**, in response to
Kelvin's messages of 2026-12-13 22:59 UTC (complementary strategies, strict validation, $1k-$10k/month feasibility,
shadow week, Friday verdicts), 23:00 UTC (expand to MGC, MES, MCL, M2K, MYM, M6E, MBT) and 23:02 UTC (priority
MNQ, MGC, MYM; best strategy per market; multi-market combinations at equal dollar risk; "scan all three and take
only the strongest qualified setup" vs MNQ alone). Branch `claude/project-thread-eh6gls`, code `qt/complement/`.

Production is untouched: the frozen Noise champion (qt/master/champion.py sha256 24b597a9..., qt/core/noise_area.py)
keeps trading the Topstep 50K Combine under its approved plan. Nothing here sends orders.

## 0. What is and is not untouched (honest data budget)

* **DEV 2016-2022**: chose the Noise champion and has been mined by ~200k earlier tests (sprint, ICT lab, ORB grid,
  multimarket, noiseopt). Used here for **selection only**.
* **CONF 2023-01-01 .. 2026-11-30**: already examined for Noise, ORB, ICT lab and multimarket families, **never for the
  new families below**. Used **once** per candidate, after selection, never to choose. Because the period itself is
  known to us (e.g. 2025 was bad for Noise), a CONF pass is labelled "semi-fresh" and can earn at most SHADOW TEST.
* **Genuinely untouched: the forward shadow from Mon 2026-12-14** (plus Dec 7-11, reported, never used for choices).
  ELIGIBLE FOR APPROVAL needs forward evidence (section 5), which cannot accumulate by Friday Dec 18. Stated now.
* Instrument replication: a rule chosen on one market and applied unchanged to other markets is reported as a
  breadth check, not as a holdout.

## 1. Instruments and data (free only, $0 rule)

Alpaca SIP 1-minute bars, split-adjusted, regular session 09:30-16:00 ET, 2016-01 .. 2026-12-11. ETF proxies:

| Micro | Proxy | Quality |
|---|---|---|
| MNQ | QQQ | good (47/49 and 31/31 trades matched real MNQ) |
| MYM | DIA | good (same index, ETF liquidity lower than SPY) |
| MGC | GLD | medium: RTH only (gold trades ~23 h; London/Asia hours not testable here) |
| MES | SPY | good |
| M2K | IWM | good |
| MCL | USO | medium-poor: RTH only, fund structure changed in 2020, intraday returns only |
| M6E | FXE | poor: thin ETF, RTH only, wide spreads |
| SIL | SLV | medium: RTH only |
| MBT | Alpaca BTC/USD spot 2021+ (US-session window) | medium: spot vs CME basis, 2021+ only |
| ZN/ZB | TLT | medium: duration differs; reported only |

Costs: futures view of qt/masterbot/research.py (half a tick each side on market fills, one extra tick on stops,
round-turn commission per micro from the Topstep table). USO/FXE/TLT/BTC: commission per micro from the same table and
spread = half a futures tick converted by price ratio. $ per micro at today's contract value (P&L in returns x current
notional). Every rule also re-run at **2x costs** and with **one extra minute of execution delay**.

## 2. Candidate families (fixed list; every variant counts in the multiple-testing correction)

Run on every instrument (calendar family on equity indices only). Decisions use completed bars only; fills at the next
bar's open; stop checked before target inside a bar.

* **N  Noise (frozen champion rule)**, 1 variant: band from the prior 14 sessions, VWAP confirm, checks every 30 min,
  stop 2 bands, target 3 bands, flat at the close. On MNQ this is the baseline.
* **O  ORB reference**, 1 variant: the frozen Dec 6 ORB (60-min range, gap + VWAP filter, stop 0.25 ATR, 3R,
  last entry 150 min). Previously rejected on QQQ; included so every market has it.
* **R  Range-day fade (new; built to trade when Noise is flat)**, 4 variants: from start minute S (60 or 120) to 14:30
  ET, checked every 15 min, only while price has stayed inside today's noise area at every 30-min check so far;
  fade when price is at least z (0.5 or 0.75) of the half-band away from VWAP toward a band edge; stop = band edge +
  0.25 band; target = VWAP at entry; time exit 15:30. One trade a day. Variants S x z.
* **G  Gap fade (new)**, 4 variants: gap g = (open - prior close) / ATR14 with |g| in [0.15, 0.6) or [0.6, 1.2); after
  m (5 or 15) minutes, if the first m minutes did not extend the gap (bar-m close back toward the prior close vs the
  open), fade toward the prior close; target = prior close; stop = session extreme in the gap direction + 0.1 ATR;
  time exit 12:00 ET. Variants band x m.
* **V  Compression breakout (new, Crabel NR4/NR7)**, 2 variants: after an NR7 (or NR4) day, first touch of the prior
  day's high (long) or low (short) between 09:45 and 14:00 ET; stop 0.5 ATR; target 2R; flat at the close.
* **C  Calendar (equity indices only; published effects)**, 3 variants: (C1) turn of month: long open -> close on the
  last trading day and first 3 trading days of each month (Lakonishok & Smidt 1988); (C2) pre-holiday: long
  open -> close on the session before an NYSE holiday (Ariel 1990); (C3) FOMC day: long 10:00 -> 13:55 ET (Lucca &
  Moench 2015 pre-announcement drift). Protective stop 2 noise bands.

Benchmarks for every candidate: **matched random** (same sessions, same entry/exit minutes, random direction, 500
draws; for long-only calendar rules: long on randomly drawn non-event sessions with the same window) and the MNQ Noise
baseline.

## 3. Acceptance criteria (fixed before testing)

* **A (DEV 2016-22, selection)**: >= 60 trades; mean $ per trade > 0 at 1x costs; t >= 2.0 and Benjamini-Hochberg
  q <= 0.10 across ALL DEV tests of this study; matched-random one-sided p <= 0.05; mean > 0 at 2x costs; >= 4 of
  the 7 DEV years positive. Per family x instrument, only the best-t variant that passes A goes on.
* **B (CONF, once)**: mean > 0; t >= 1.5; profit factor >= 1.10; mean > 0 at 2x costs and with 1-minute delay;
  >= 2 of the 4 CONF years positive.
* **C (walk-forward)**: anchored yearly 2019-2026, each year traded with the family x instrument variant chosen from
  earlier years only (best t, nothing if none positive): pooled out-of-sample mean > 0.
* **D (portfolio value, Topstep 50K at equal dollar risk)**: added to MNQ Noise (or replacing it), on CONF start dates:
  eventual pass not lower, (pass<=20 - fail<=20) at least 3 points better, funded 120-session survival not more than
  2 points lower; daily P&L correlation with Noise < 0.30.

Equal dollar risk: each stream is expressed in "MNQ-equivalent units" (1 unit = the median initial risk $ of 1 MNQ
Noise trade at today's value), so 3 units on any market risks what 3 MNQ risks on Noise. Integer-contract feasibility
per market is reported separately.

## 4. Topstep and funded simulation

qt/dual/sim.py rules (help.topstep.com, verified 2026-12-06; re-check before Dec 20): $3,000 target, $2,000 trailing
MLL breached on worst open P&L, 55% consistency, 2 days minimum, firm DLL $1,000, pre-registered taper policy
(3 units, no entries after +$1,350/day, half size after 2 losing days, 1 unit within $1,000 of target, no entries
within $150 of the MLL). Every session a start (DEV starts 2017-22; CONF starts 2023-Nov 2026), horizon 250 sessions.
Pass and fail within 2/5/10/20 sessions, eventual pass, median sessions to pass, 90% block-bootstrap CI; funded XFA
Standard (1 unit, $2,500 cushion, $4k cap) alive at 120 sessions and payouts. Size frontier 1/2/3 units (and
1-3 room-based) per market. Overlapping positions in a multi-market day are processed in entry order (approximation,
stated in results).

Multi-market rules compared (all MNQ-equivalent units, same policy):
* **MNQ only** (baseline); **each market alone**;
* **All-in equal split**: every qualified signal on MNQ, MGC, MYM taken at 1/3 of the size;
* **Strongest-setup scanner**: one position at a time; when flat, take the first qualified signal; if several fire at
  the same minute take the largest signal strength (distance beyond the band in band widths);
* **MNQ first, others only on MNQ-flat days**.
Correlation of daily P&L and overlap of losing streaks (days where >= 2 markets lose) reported for MNQ/MGC/MYM.

## 5. Verdicts

* **REJECT**: fails A, or passes A and fails B.
* **CONTINUE RESEARCH**: passes A and B but fails C, or passes A and misses B only on t (mean > 0, t < 1.5).
* **SHADOW TEST**: passes A, B and C. Runs read-only in the forward shadow from Mon Dec 14.
* **ELIGIBLE FOR APPROVAL**: passes A-D AND >= 30 forward shadow trades with mean > 0 and shadow fills within 2 ticks of
  the replay. Not reachable by Friday Dec 18; earliest realistic date is reported.
No candidate goes to the Combine or to live money without Kelvin's explicit approval.

## 6. Income feasibility ($1k / $2.5k / $5k / $10k per month)

Five copied accounts trade identical signals: losses are fully correlated. Modelled with the existing rolling 5-slot
lifecycle (qt/masterbot/rapid_eval) on the baseline and on any SHADOW-or-better stream, bootstrap of whole calendar
blocks (keeps cross-account correlation): probability of reaching each monthly target in year 1/2, accounts needed,
fees and resets, expected annual net, probability of a losing year. Targets that need more than Topstep's 5 XFAs or
leverage above the pre-registered plan are labelled unrealistic rather than modelled with more risk.

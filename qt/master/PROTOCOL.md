# Master optimization protocol (pre-registered 2026-12-02 ~04:45 UTC, before any of these runs)

Champion frozen: Improved Noise Area (qt/master/champion.py). Data: QQQ/SPY/GLD 1-min SIP as MNQ/MES/MGC proxies ->
every result is PRELIMINARY (no free futures data). 2023-26 has been seen: it is contaminated for new choices.

## A. Signal/exit candidates (each a single switch; economically motivated; no future information)
F1 skip FOMC statement days, F2 skip CPI and payroll release days (official dates, qt/core/config/econ_calendar.json),
F3 skip quiet regime (14-day noise level in bottom third of trailing 252 days), F4 skip extreme regime (top 10%),
F5 skip big overnight gaps (|gap| > 1%), F6 higher-timeframe alignment (long only if prior close > 20-day SMA of
closes, short only if below), F7 Nasdaq-vs-S&P relative strength (long only if QQQ return since open > SPY's, short
only if lower), F8 breakout strength (price beyond the band by >= 0.25 band widths), F9 no entries before 10:30,
F10 no entries after 14:00, F11 long only, F12 short only, X1 break-even stop after +1 band width, X2 trailing stop
at 2 band widths from the best price, X3 time exit at 15:00, X4 target 2 instead of 3 band widths, X5 stop 1.5.

## B. Walk-forward (nested, chronological)
Test years 2019..2026; training = all years before the test year (anchored, from 2017). In each fold: start from the
champion; greedily add the candidate that raises TRAINING daily Sharpe (1 MNQ, net) the most, if by >= 0.10, until
none does. Apply the fold's selection to the test year only. Concatenated 2019-26 test years = the walk-forward (WF)
series. Report the champion over the same years. No candidate is chosen on test data.

## C. Risk / account layer (scale-free: f = daily P&L sigma per contract as a share of the max loss)
Topstep official 50K/100K/150K rules (target 3k/6k/9k, MLL 2k/3k/4.5k EOD trailing, real-time breach, consistency 55%
of target raises target, DLL optional 1k/2k/3k, 2 min days, no time limit, max 50/100/150 micros, $49/$99/$199 a
month, $149 activation; funded: same MLL, floor resets to start after each payout, 5 x $150 days, 50% of balance up to
$2k/$3k/$5k, 90% split). Challenge horizon: up to 250 trading days, fees charged monthly. f grid {0.05..0.30};
contracts = max(1, round(f x MLL / sigma)). f is chosen on 2017-22 (first-half data) by expected net payout per
attempt subject to pass rate; funded policy (f after funding, cushion kept before withdrawing {0, 1x, 2x MLL}) chosen
the same way.

## D. Evidence
Pass rate on WF series with challenges started every day (overlapping) + effective N (= days / mean challenge length);
block-bootstrap (20-day blocks) 10,000 challenge paths; uncertainty of the edge via 200 outer resamples x 500 inner
paths -> 90% interval. Matched random: same entry times, frequency, exits and sizes with random direction.
Costs 1x/2x/3x. Gate (Kelvin): pass probability > 50% (lower 90% bound > 50% for GO), beats matched random,
positive net payout expectancy after fees, funded 120-day survival reported. Otherwise NO-GO.

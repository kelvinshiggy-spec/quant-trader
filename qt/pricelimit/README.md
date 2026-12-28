# Price-limit check (Topstep's 2% rule): built Dec 27-28, 2026, OFF until Kelvin approves

**Rule.** Topstep lists "holding a position within 2% of a product's price lock limit" as prohibited conduct, in every
account type including the Combine (help.topstep.com 10296582 and 8284225). CME's MNQ limits in the strategy's hours are
downside only: -7%, then -13% and -20% from the prior day's 3:00 PM CT price (CME price-limit FAQ). The zone starts at -5%.

**What the check does** (`price_limit` in `qt/topstep/config/topstep_bot.json`, `enabled: false`):
* no new trade when MNQ is 4.5% or more below yesterday's close; tried again at the next half-hour check;
* an open trade is closed at -4.75% or lower, before the zone; a refused close is retried with a new order id;
* the same at every deeper level (simpler and stricter than the literal rule, which allows e.g. -8%);
* yesterday's close unknown: no new trades; stops, targets and the 3:59 PM ET close work as before;
* up moves are not affected (CME has no upside limit in these hours).

**History** (`python -m qt.pricelimit.study`, QQQ 1-minute proxy, 2,744 full sessions, Jan 2016 - Dec 24, 2026, replay
matches the champion's trade file within 0.3%): it acts on 18 days (12 with an open trade closed, 6 with only new trades
refused): 1 in 2018, 5 in 2020, 6 in 2022, 3 in 2025, 3 in 2026 (Jun 5, Nov 5, Nov 20).
Every affected trade was a short. Without it the bot would have held a trade inside the zone on 10 days, most recently
Nov 5 and Nov 20, 2026. P&L effect at 1 MNQ and today's prices: +$1,102 over 11 years, but -$1,419 without 2020-03-18
(9 days better, 9 worse): treat it as neutral. It is a rule-compliance measure, not an improvement in edge.

**Limits.** QQQ stands in for MNQ; yesterday's 4:00 PM ET price stands in for CME's reference; the bot checks about
every 5 seconds on a price up to 20 seconds old, so a sudden drop can still carry an open trade into the zone briefly.

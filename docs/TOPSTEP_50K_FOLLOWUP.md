# Topstep 50K: follow-up study and updated readiness verdict (Sunday 6 December 2026, evening)

Answers Kelvin's 10-point brief of 6 Dec 18:27 UTC. Paid Combine trading and Live trading stay **disabled**; nothing
was bought or traded. Noise champion entries/exits unchanged (`qt/master/champion.py` sha256 24b597a9...68bdc9d4,
same as the frozen backup). ORB stays research/shadow only. Choices use attempts started 2017-22 (DEV); 2023-26
(CONF) is reported but was already looked at, so it is confirmation, not proof. Base $ = trades at today's MNQ value.

## Verdict
- **GO** for Practice: connect, run the safeguard self-test, then forward sessions on the Practice account.
- **NO-GO** today for the paid Combine. It becomes a conditional GO only after all of these:
    1. The Practice self-test passes on TopstepX.
    2. The real-MNQ check passes its pre-registered rule. *Status 6 Dec:* thresholds met on 26 sessions
    (77.6% of proxy, PF 1.47), but that is informational only (fewer than 120 sessions); see section 2.
    *Kelvin's decision 6 Dec 21:35 UTC:* accept it for the gate, provided the first 3-5 Practice sessions pass the
    pre-registered forward fidelity and stop rules.
    3. 3-5 clean Practice sessions are logged.
    4. You run `authorize`.

    The statistics alone don't justify more than that. 2023-26 attempts pass 50.9% (90% CI 37-65%), within
    10/20/30 trading days 5.6/17.8/29.0%. 2025 starts passed only 12%.
- **NO-GO** for: live trading, Live Funded automation (Topstep bans API on Live), and buying Combines 2-5 before the
    first account runs cleanly.
- **Settings changed today, both on 2017-22 evidence:**
    - **MLL rule in the safety engine fixed.** The rule I shipped earlier today would have frozen accounts near the
    Maximum Loss Limit. This cut simulated passes from 44% to 24% and funded survival from 80% to 30%.
    - **New sizing: the profit-target taper.** The Combine drops to 1 MNQ once it is within $1,000 of the target.

## 1. Self-test and rules
- **Self-test:** `python -m qt.topstep selftest` is ready (Practice only). It needs your API key and the market open
    (Sunday 3 PM PT onward). **Not yet run.**
- **Rules re-read on help.topstep.com today:** scaling plan, prohibited conduct, API access, Live call-up. New facts:
    - A 50K XFA starts on the "2-lot" tier (20 micros). Going over the contract limit is ignored if fixed within 10 s.
    - Prohibited conduct: trading outside the best bid/offer, an "external or slow data feed", cross-account hedging,
    account stacking, VPN/VPS.
    - The API page says all trading must come from your own device, no HFT, Practice is the test environment, and
    Live accounts are not allowed.
    - Live call-up: the starting balance is 20% of your cumulative XFA balances (minimum $10k); the call-up is at
    Topstep's discretion.
- **Engine fix (bug):** an XFA trading below its start balance was allowed 0 contracts. It now gets the first scaling
    tier.

## 2. Real MNQ data (not QQQ)
The cloud has no route to free MNQ minute data, and paid data is out of budget, so the download runs on your Mac:
`python -m qt.topstep mnq-history`.
- **Sources it tries:**
    - TopstepX history, contract by contract, as far back as the API serves (unknown until tried).
    - IBKR paper, including expired contracts, if your data permissions allow.
    - Yahoo MNQ=F: 1-minute bars for ~30 days, 5-minute bars for ~60 days.
- **Backtest:** `python -m qt.topstep real-backtest` runs the frozen champion on **MNQ's own bars** (signals, stops,
    targets and fills all from MNQ), then the Topstep simulators. When fed QQQ bars, the same pipeline reproduces the
    frozen QQQ trade log exactly (61/61 trades, P&L r = 0.99999).
- **Result (run on Kelvin's Mac, 6 Dec 19:36 UTC):** TopstepX served 1-minute MNQ only back to 7 Oct 2026, giving
    26 sessions (7 Oct to 4 Dec). Yahoo gave 1m from 8 Nov and 5m from 8 Oct. The IBKR download timed out on the
    weekend and was stopped.

    | Same 26 sessions | Real MNQ bars | QQQ proxy |
    |---|---|---|
    | Trades | 31 | 31 |
    | Days traded | 18 | 18 |
    | Same first direction | 100% | |
    | Total $ (1 MNQ) | +$2,027 | +$2,613 (today's $) |
    | Per session | $77.9 | $100.5 |
    | Win rate / profit factor | 48.4% / 1.47 | |
    | Worst / best day | -$704 / +$1,963 | |

- **Judged against the pre-registered rule:** real per-session $ is 77.6% of the proxy (rule: at least 50%), and the
    profit factor is 1.47 (rule: above 1.0). Both thresholds are met. But only 26 sessions exist, below the 120 the
    rule requires, so the result is **informational only, not a formal pass**. It agrees with the earlier Yahoo check
    (49 trades, real $ = 0.875 x proxy). With 26 sessions the 77.6% ratio is too noisy to replace the 0.875 haircut.
    Nothing was tuned on it, and the Topstep simulators were not run because there are fewer than 60 sessions.
- **Why a formal pass isn't possible right now:** free real-MNQ minute history reachable today covers about 2 months.
    Longer history needs IBKR permissions for expired futures, which may need a paid data subscription (outside
    the $0 budget).

## 3. Why 1 MNQ passes ~80% and 3 MNQ ~40%
Topstep's barriers are fixed dollars: +$3,000 to pass and a $2,000 trailing loss limit. With n contracts, the daily
edge grows n-fold but the daily swing also grows n-fold. Measured against the barrier, the edge therefore shrinks as
1/n (champion: +$26/day, sd $263 per MNQ in 2023-26). At 1 MNQ the loss limit is ~7.6 daily swings away, so the edge
has time to work. At 3 MNQ it is ~2.5 swings away and luck dominates.

| 2023-26 starts (firm DLL only) | 1 MNQ | 2 MNQ | 3 MNQ | 4 MNQ | 6 MNQ |
|---|---|---|---|---|---|
| Pass per attempt | 81% | 42% | 37% | 31% | 27% |
| Same trades with the edge removed | 13% | 17% | 16% | 18% | 13% |
| Median trading days of a pass | 91 | 34 | 23 | 18 | 17 |
| Sessions per pass incl. failed attempts | 142 | 73 | 51 | 51 | 54 |
| Combine fees per pass ($85/mo) | $509 | $375 | $336 | $350 | $385 |

- **Fees:** 1 MNQ wins per attempt but costs the most per pass ($509) and takes ~7 months per pass.
- **Programme value:** in the one-year programme, 1 MNQ nets $176 per slot (2023-26) against $1,491 for the pick.
- **Time cost:** every month spent in the Combine is a month without payouts.

## 4-5. Adaptive 1-3 MNQ sizing and the joint objective
**Setup:**
- **Families tested:** fixed 1/2/3, profit-target taper, remaining-drawdown, distance-to-target,
    volatility-adjusted $ risk, volatility caps (1-3 MNQ by recent swing) and strategy-health caps. 320 variants in
    all, each paired with the funded settings.
- **Score:** net payouts minus all fees for one account slot over a year (Combine -> XFA -> payouts, replaced on
    failure). This prices pass rate, speed, fees, funded survival and payouts together.
- **Hard requirements on 2017-22:** pass >= 50% and funded alive-120 >= 60%.

| Best variant per family | Pass 17-22 | Pass 23-26 | Median days 23-26 | 1-slot net 17-22 | 5-slot net 23-26 | P(loss) 5-slot |
|---|---|---|---|---|---|---|
| **Profit-target taper (new pick)** | 55.7% | **50.9%** | 27 | $3,180 | **$7,248** | **22%** |
| Fixed 3 MNQ, Dec 6 pick | 51.1% | 43.6% | 25 | $3,217 | $7,020 | 24% |
| Strategy-health cap (top 2017-22 score) | 51.8% | 36.3% | 22 | $3,455 | $7,340 | 28% |
| Volatility cap | 51.1% | 43.9% | 25 | $3,143 | $6,915 | 24% |
| Volatility-adjusted $ risk | 58.9% | 44.0% | 27 | $3,097 | $7,230 | 27% |
| Remaining-drawdown sizing | 72.1% | 52.9% | 47 | $1,750 | $3,275 | 47% |
| Distance-to-target sizing | 78.5% | 58.6% | 54 | $2,016 | $3,436 | 41% |
| Fixed 2 MNQ | 65.8% | 45.4% | 34 | $2,994 | $5,986 | 28% |
| Fixed 1 MNQ | 87.9% | 70.5% | 92 | $1,481 | $781 | 50% |

**What it shows:**
- No adaptive rule beats fixed 3 MNQ by more than noise. The top 2017-22 scorer (the health cap) failed in 2023-26.
- The new pick follows a survival-first tie-break that I applied on 2017-22 numbers only: among rules within
    $300/yr of the best score, take the highest pass rate. That selects the taper, and 2023-26 agrees.
- **Real-MNQ haircut sensitivity (x0.875):** taper pass 58.4%, 5-slot net $3,920.

**MLL finding from the lifecycle drill:**
- The engine first refused any trade whose stop could reach the MLL. Near the limit that freezes the account, and a
    frozen Combine can only be reset. In 2023-26 that rule alone would drop the pick to 24% pass and 30% funded
    survival.
- Topstep liquidates at the MLL anyway, which caps the loss. The engine now allows such trades and only blocks
    entries within $150 of the MLL.
- The strict mode is still in the code (`mll_room_policy: strict`) if you prefer it.

**Funded settings: unchanged.** 1 MNQ, Standard path, $2,500 cushion, firm DLL. Alive after 120 sessions: 80%
(2023-26, 90% CI 49-94%).

## 6. 2025 and market regimes
- **What happened in 2025:** the champion made $3,183 per MNQ, against $7,300-7,600 in 2023-24. Its day-to-day
    swing was higher ($319 vs ~$215), and the worst 60-day stretch was -$2,251.
- **Consistency trap:** a +$3,618 day on 9 Apr 2025 raised the target for anyone mid-Combine.
- **Regime test:** 12 pre-open features, 36 buckets with edges fixed on 2017-22 (realised volatility and its
    percentile, ATR expansion, efficiency ratio, trend vs 50/200-day, distance from the 52-week high, open gap, and
    the champion's own 20/60/120-day results and drawdown).
- **Result: no stand-aside regime is supported.** No bucket loses money on 2017-22 (every bucket's mean day is
    positive). 2025's weak buckets (champion near its equity high, low ATR, high 120-day results) were positive in
    2017-22, so a filter for them would be fitted to 2025.
- **What stays:** the existing hard stand-asides (Tier 1 news windows, holidays and early closes, Topstep flat time,
    daily loss/profit stops, loss-streak breaker).
- **Honest note:** a 2025-like year will hurt again. In the simulation, 2025 starts passed 12% and 5-slot
    programmes started in 2025 lost money.

## 7. Strategy
- **Noise champion:** unchanged and verified by hash.
- **ORB:** stays shadow/research. It passes less and slower at every size and was not retuned.

## 8. Five-account launcher (`python -m qt.topstep fleet`)
- **Processes:** one bot process per account, each with its own compliance engine, risk state and TopstepX session.
- **Peer reports and cross-account checks:** every bot publishes its broker position and open risk every 15 s.
    Before every entry, each bot reads the others' reports:
    - an opposite position anywhere blocks the entry (no hedging);
    - total open risk is capped at $6,000;
    - a missing or stale (> 45 s) report from any peer blocks entries.
- **Independent monitor:** runs with its own read-only logins and checks every 20 s:
    - no Live or unknown account kinds;
    - contracts within each account's limit;
    - no long/short split across accounts;
    - fleet total no more than 15 MNQ;
    - each account at least $150 above its MLL;
    - a silent bot must not be holding a position.

    On a problem it writes `KILL_<id>` and flattens that account. A hedge or a cap breach kills the whole fleet.
- **Supervision:** crashed bots restart with back-off, at most 3 times an hour, then that account stops. If the
    monitor dies, every bot stops entering.
- **Guarantees:** the launcher buys nothing, and Combine/XFA accounts need `AUTHORIZATION_<id>.json`. XFA order
    entry stays off in the adapter.
- **Tests:** 5 fleet tests and 2 new engine tests, all passing (31 Topstep tests in total).

## 9. Lifecycle: Combine -> Express Funded -> payouts -> IBKR
- **Software drill (`python -m qt.topstep.drill`):** real champion trades replayed on 2027 sessions through the bot's
    own compliance engine, risk state and payout code. It covers authorization, news windows, daily stops, the
    consistency guard, the firm DLL, the MLL and the target-reached stop.
    - **Showcase:** the Combine passes in 26 sessions (+$4,220), then the XFA makes payouts of $490 and $675. The MLL
    locks at the start balance after the first payout.
    - **Ledger:** after a 35% tax reserve, 100% goes to IBKR until $26k (bookkeeping only). Personal live trading
    stays DISABLED.
    - **Agreement with the simulator:** on 120 random Combine starts the drill and the simulator agree on the outcome
    94% of the time (pass 49% vs 50%).
- **Payout helper:** TopstepX has no payout API. The bot tells you when a Standard payout is due and how much:
    min(50% of profit, $4,000, profit - $2,500 cushion).
- **Statistics:**

    | Programme (2023-25 starts) | Net per year | P(loss) |
    |---|---|---|
    | One slot | $1,491 | 24% |
    | Five slots, weekly | $7,248 (5 funded by ~76 sessions) | 22% |
    | Live call-up after payout #5 | ~$0 | 52% |
    | Live call-up after payout #10 | $2,618 | 27% |

    The PR #12 reinvestment model (Dec 6 pick) projects a median IBKR balance of $21.7k after 3 years and $53k after 5
    at the backtest edge. At half the edge, only 22% of paths ever trade live. The taper changes the 2017-22 one-slot
    value by -$37/yr.

## 10. Unseen data
- **No unseen QQQ history is left:** every 2016-26 day has been looked at.
- **Pre-registration:** `qt/topstep/config/preregistration.json` was written before any real-MNQ download or Practice
    session. It names:
    - the configurations: taper primary, Dec 6 pick challenger, 1 MNQ reference;
    - the pass/fail rules for the real-MNQ backtest and for forward sessions, including stop-and-review thresholds of
    -$926 / -$1,225 / -$1,363 per MNQ after 20/40/60 sessions;
    - that no parameter may change on that data.
- **What counts as unseen:**
    - **Real-MNQ backtest:** never used for any choice. It is different data on the same calendar period, so it tests
    the instrument, not the time period.
    - **Forward Practice sessions:** the only truly new time period.

# Tradeify (and Vest Markets) vs Topstep for the frozen Noise champion

Read 2026-12-06. Strategy frozen (FINAL_BOT_CONFIG), nothing bought, live trading stays disabled.

## Verdict

**Keep Topstep 150K as the one prop firm. Do not add Tradeify; it can only replace Topstep, and it should not.**

1. **Tradeify cannot "join" Topstep.** Its bot rule (Guidelines for Traders, Oct 17 2026): you must be the sole owner,
   Tradeify scans other accounts for similar orders, asks for *a live video of you enabling the code on your own PC*,
   and "using it across multiple firms is against Tradeify's policy". Personal accounts (IBKR) are fine. So the same
   bot at Topstep and Tradeify is a rule breach.
2. **No API, so the ProjectX adapter does not work there.** Tradeify's supported platforms (Oct 17 2026) are Tradovate
   (Tradovate, NinjaTrader, TradingView), Rithmic (Tradesea, Quantower, Sierra Chart, R|Trader) and WealthCharts.
   ProjectX is not listed (ProjectX ended third-party service on 2026-02-28 and is Topstep-only). An old "API" article
   about the ProjectX API is still in the help centre, but no Tradeify account runs on ProjectX today. The Mac routes are
   the same dead ends that ruled Lucid out: NinjaTrader 8 in a Windows VM (bridge not built), a paid TradingView webhook
   bridge (~$50/month, and doubtful under the "own PC" video rule), or Rithmic R|Protocol (needs conformance). Topstep is
   still the only official, Mac-native Python route.
3. **On the numbers it is a near tie, not a win.** Best Tradeify plan (Select 150K + Flex payouts) earns +$3,177 per
   attempt vs Topstep's +$3,326, with a lower pass rate (58% vs 65%) but far lower fees ($369 once vs ~$1,325). Both fail
   Kelvin's gate on the same check (the bootstrap lower bound of the pass rate is under 50%).
4. **Vest Markets is out.** Official docs: "API trading is not currently available on any Vest Capital account, in the
   Evaluation Phase or the Funded Phase." It is a USDC-margined perpetuals exchange (Vest Exchange, Panama; Vest Labs NY),
   not CME futures, so the bot could not run there at all and MNQ results would not transfer. Not simulated.

When Tradeify would make sense: only if the bot moves to NinjaTrader 8 on Windows and Kelvin drops Topstep. Then Select
Flex 150K is the cheapest way to try (one-time $369, $258 with code DEC until Dec 31).

## Head to head (frozen champion log, QQQ proxy, sigma $646, 1 MNQ on every plan, starts 2017+)

| Plan | Pass | Pass 90% boot | Random pass | Alive 120d | Paid per funded | Fees per attempt | EV per attempt | Gate |
|---|---|---|---|---|---|---|---|---|
| Topstep Combine 150K | 65.2% | 42-72% | 14% | 75.7% | $7,128 | $1,325 | **+$3,326** | NO-GO (lower bound) |
| Tradeify Select 150K + Flex | 58.2% | 29-60% | 10% | 68.3% | $6,091 | $369 | **+$3,177** | NO-GO (lower bound) |
| Tradeify Lightning 150K (instant) | 65.1%* | 28-72% | 8% | 78.3% | $3,566 | $796 | +$2,770 | NO-GO (lower bound) |
| Tradeify Select 150K + Daily | 58.2% | 29-60% | 10% | 44.3% | $4,223 | $369 | +$2,090 | NO-GO (+ survival) |
| Tradeify Growth 150K | 69.8% | 42-74% | 14% | 77.8% | $2,659 | $369 | +$1,487 | NO-GO (lower bound) |
| Topstep Combine 100K | 51.7% | 33-56% | 15% | 53.2% | $4,721 | $501 | +$1,941 | NO-GO |
| Tradeify Select 100K + Flex | 42.0% | 19-41% | 10% | 54.4% | $4,790 | $265 | +$1,747 | NO-GO |
| Tradeify Growth 100K | 54.7% | 34-60% | 16% | 61.3% | $1,735 | $255 | +$694 | NO-GO |
| Topstep Combine 50K | 41.3% | 27-46% | 19% | 20.7% | $2,498 | $196 | +$835 | NO-GO |
| Tradeify 50K plans | 23-40% | | | 18-34% | | | +$257 to +$509 | NO-GO |

\* Lightning has no evaluation: "pass" = reached the first payout (profit goal $9,000, 20% consistency) within 500
sessions; median 241 sessions (about a year). Survival counted from day one.

Why Growth passes most but pays least: its evaluation has no consistency rule and a $5,000 drawdown (easiest pass), but
the funded account needs a $156,500 balance, five $250 days and a 35% consistency rule per payout, and the frozen policy
keeps the drawdown as a cushion, so it averages 1.1 payouts.

Sensitivities (150K):

| Case | Topstep 150K | Tradeify Select Flex 150K |
|---|---|---|
| Base | +$3,326 | +$3,177 |
| Moved to Live after 3 payouts (Tradeify Elite eligibility; Topstep call-up) | +$358 | +$1,291 |
| Paid automation bridge $50/month (no Tradeify API) | n/a (API $14.50 already in) | +$2,669 |
| Code DEC (-30%, until Dec 31 2026) | n/a | +$3,288 |

The cheap one-time fee is Tradeify's real advantage: a failed attempt costs $369 instead of months of $199 + API. But a
failed attempt is still common on both (35-42%), and the extra platform work (Windows + NT8 bridge) plus giving up
Topstep's official API outweigh a ~$150 EV difference that is inside the noise.

## Tradeify rules used (official help centre, read 2026-12-06)

- All accounts: EOD trailing drawdown enforced in real time (touch = fail); never locks in evaluation; on funded it
  locks at start + $100 when the EOD balance reaches drawdown + $100 or at the first payout request. Flat by 4:45 PM ET
  (auto-close). Max 12 minis / 120 micros on 150K. At least one trade per week (13 of 567 weeks in the champion log had
  none: Tradeify would e-mail a warning first). Up to 5 funded accounts. Hedging banned (across own accounts too). News
  allowed. Funded payouts need >50% of trades and of profit from holds >10 s (champion holds minutes).
- Select eval 150K: target $9,000, drawdown $4,500, no DLL, 40% consistency, 3 min days, no time limit, ~$369 one-time,
  no activation fee. Flex payouts: every 5 winning days >= $250, 50% of profit, cap $4,500 (bought after Sep 1 2026),
  min $250, 90%. Daily payouts: daily, buffer $3,600, cap $2,500, DLL $1,750, drawdown $3,500.
- Growth 150K: target $9,000, drawdown $5,000, soft DLL $3,750, no eval consistency, 1 min day, ~$369. Funded: 35%
  consistency, 5 days >= $250, balance >= $156,500 to request, min $1,500, caps $2,500 / $3,000 / $4,000 / $5,000.
- Lightning 150K: instant funded, ~$796, drawdown $5,250, soft DLL $3,000, goals $9,000 then $4,500 per payout,
  consistency 20% / 25% / 30%, caps $3,000 (x3) then $3,500, min $1,000, 90%.
- Elite Live: after 3 payouts on one account (or 10 total) Tradeify may select you; once selected it is mandatory, all
  sim accounts close, live starts at $0, 80/20. Bots on Elite Live are not addressed.
- Per-size prices are third-party (propfirmtp.com, verified Dec 3 2026); the help centre gives only the ranges
  (Select $109-$369, Growth $99-$369, Lightning $345-$796), which match.

Sources: help.tradeify.co articles 12268167, 10495915, 12853921, 12853966, 11083796, 10495938, 10495932, 10495897,
10468320, 10468265, 13252431, 10468318, 10468221, 12969284; docs.vestmarkets.com/vest-capital/overview;
FinanceMagnates (Nov 17 2025) on ProjectX ending third-party service.

## Code

- `qt/core/config/firms/tradeify.json`: 12 plans (Select Flex, Select Daily, Growth, Lightning x 50/100/150K) as data.
- `qt/core/propsim.py`: `lock: null` = never locks; new `type: instant` path (`funded_sched`) with per-payout profit
  goals, consistency and caps; per-plan funded horizon.
- `scripts/tradeify_compare.py`: reruns everything above.
  `python -m scripts.tradeify_compare champion_trade_log_2016_2026.csv OUT_DIR`
- Results: `/mnt/project-files/quant-trader/tradeify-2026-12-06/` (one JSON per plan + summary.csv).

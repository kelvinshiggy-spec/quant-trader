# Improved Noise Area bot: forward test runbook (2026-12-02)

The strategy is **frozen** (owner instruction, 2026-12-02). No parameter, filter or rule changes. Source of truth:
`qt/core/noise_area.py` (`CHAMPION`), `qt/master/FINAL_BOT_CONFIG.json`, `qt/core/config/bot.json`.
**Paper only. Live trading is disabled** in code (the settings loader refuses live keys; no futures adapter exists).

## 1. What runs, and where

| Piece | Where it runs | What it does |
|---|---|---|
| NOISE sleeve (`qt/daytrade/live.py`) | Cloud VM `daytrade` container, every 15 s | 9:00 ET prep (14-day noise band, size), checks at 10:00, 10:30 ... 15:30 ET, market entries, broker stop at 2 band widths, 3-band-width target, market exit at 15:57 ET |
| Forward tracker (`qt/core/forward.py`) | Same container, 16:05 ET | Day record, simulated Topstep 150K challenge, daily report, weekly report (last session of the week), milestone checks |
| Free MNQ archive (`qt/core/mnq_data.py`) | Same container, 16:25 ET | Downloads Yahoo MNQ=F 1-minute bars (last ~30 days), keeps them in `data/mnq/`, compares QQQ and MNQ decisions |
| Dashboard "MNQ bot" tab | Cloud VM `api` container | Status, heartbeat, latest data time, position, P&L, win rate, PF, drawdown, challenge progress, checks, trades, milestones, gates, reports, kill switch |

**Instrument:** the bot is built for **MNQ**. On Alpaca it trades **QQQ shares as a proxy** (about 85 shares, sized
like 1 MNQ on a 150K account). Every number is shown twice: *paper* (what the QQQ paper account actually made) and
*MNQ-equivalent* (the same fills restated as MNQ contracts at $82 per QQQ point minus $1.24 per round trip). Neither
is a futures result. Actual MNQ results need a futures platform (see section 6).

## 2. Safety controls (all automatic)

| Control | Behaviour |
|---|---|
| Duplicate orders | Every order has a deterministic client order id (date + check time), so a restart can never send the same order twice. Hard cap of 12 entries a day; hitting it stops entries and raises a critical alert. |
| Unintended positions | Every cycle the broker's QQQ position is compared with what the bot expects. After 3 mismatches in a row, shares the bot doesn't know about are closed at market (critical alert; booked as an execution error, not a strategy trade); a second time the same day also suspends the sleeve. If the bot thinks it holds more than the broker, the sleeve is suspended. A position is sized only from a *finished* entry order (a part-filled order is waited on; one cancelled part-filled is closed, never left behind). |
| Stop-loss | Placed at the broker right after the fill and **confirmed** (order status read back). Not confirmed or rejected: position closed at market, sleeve suspended. If the stop later disappears it is placed once more; the second time the position is closed and the sleeve suspended. |
| Take-profit | Watched against the live quote every 15 s; touching it sends a market exit (Alpaca can't hold a stop and a limit on the same shares). |
| Flat by the close | Plain market order at 15:57 ET (Alpaca paper let market-on-close orders expire on Dec 3 and 4). A close order the broker drops is sent again at market, up to twice, before 16:00. Any position still open at 16:03 is a critical incident and is closed at the next open. |
| Stale data | No bar for 3+ minutes and no quote: the check is skipped and logged. The heartbeat shows the newest data timestamp. |
| Daily loss | All day-trading sleeves together: -$1,000 flattens and stops for the day. |
| Simulated prop max loss | Topstep 150K: $4,500 end-of-day trailing, breached in real time. Touching it intraday flattens the sleeve for the day; the attempt is recorded as failed and a new one starts. |
| Forward drawdown kill | MNQ-equivalent drawdown beyond $6,000 (about the 1st percentile of the backtest's 100-trade drawdown) suspends the sleeve until the owner resumes it. |
| No sizing up after losses | Size depends only on trailing volatility and the account's fixed drawdown, never on P&L. |
| Connection loss | The loop never exits; it retries with back-off. After ~1 minute of failures an alert goes out; broker stops stay active at Alpaca meanwhile. Docker restarts a crashed container; the VM health script restarts exited services. |
| Kill switches | Dashboard "MNQ bot" tab: **Suspend** (no new entries) and **Flatten and suspend**. Control tab: Emergency shutdown (all strategies). |
| Prop rules for servers | The Topstep/ProjectX adapter refuses to run when `QT_DEPLOYMENT=cloud` (Topstep forbids VPS/remote servers). |

Alerts and reports go to the dashboard event log and, when configured, Telegram or email (`NOTIFY_LEVEL=important`).

## 3. Forward-test milestones (pre-registered before the first forward trade)

Bands come from `qt/core/config/forward_baseline.json`: 20,000 resamples of the frozen champion's 2,554 backtest
trades, scaled to today's price, for the same number of trades. Below the 5th percentile = **warning** (review);
below the 1st = **fail** (sleeve suspended, owner told). MNQ-equivalent P&L of the first *n* trades.

| Milestone | Pass rule | Backtest median | Warning below (5th pct) | Fail below (1st pct) |
|---|---|---|---|---|
| First 5 sessions | No critical incident, ≤ 2 missed checks, ≤ 5 warnings | | | |
| 25 trades ("20–30") | Net P&L | +$642 | -$1,769 | -$2,706 |
| | Win rate | 40% | 24% | 20% |
| | Profit factor | 1.29 | 0.44 | 0.25 |
| | Max drawdown | -$1,065 | -$2,409 | -$3,181 |
| 50 trades | Net / win rate / PF / drawdown | +$1,341 / 40% / 1.29 / -$1,576 | -$2,138 / 30% / 0.64 / -$3,406 | -$3,466 / 26% / 0.46 / -$4,372 |
| 100 trades | Net / win rate / PF / drawdown | +$2,690 / 41% / 1.29 / -$2,199 | -$2,308 / 33% / 0.79 / -$4,553 | -$4,186 / 30% / 0.65 / -$5,871 |
| All trade milestones | Slippage vs the champion's cost model | | > 2x | > 3x |

At about 0.95 trades per session, 25 trades take ~5 weeks, 50 ~10–11 weeks and 100 ~5 months. Nothing forces trades.

**What these can and can't show.** Even if the bot works exactly like the backtest, it is net negative after 100
trades about 19% of the time. The milestones test whether the live bot behaves like the backtest (and catch a broken
implementation or a dead edge). They cannot prove the edge: at ~$54 a day average against ~$646 daily swings,
that takes roughly 570 sessions (2+ years).

## 4. Live trading gates (all required; none met today)

1. 100-trade review passed (every metric at or above its 5th percentile, slippage ≤ 2x the model).
2. No unresolved critical incident in the last 20 sessions.
3. Actual MNQ validation: the frozen rules on real MNQ 1-minute data over the forward period agree with the QQQ
   decisions on ≥ 90% of checks, and the MNQ result is inside the same bands.
4. A futures execution adapter built and run on that platform's free simulator for ≥ 20 trades with zero errors.
5. Written confirmation from the chosen prop firm that this automated bot is allowed (template in
   `/mnt/project-files/quant-trader/prop-firms-2026-12-02.md`, section 6).
6. The owner's 2026-12-01 gate, unchanged: challenge pass rate credibly above 50%. **Not met**: 57% estimate,
   90% interval 40–75% (`qt/master/VALIDATION_REPORT.md`, reconciled). Forward trades may be added as unseen data and
   recomputed the same way; the gate itself doesn't move.
7. Kelvin's explicit written approval for real money.

## 5. Launch instructions

### Cloud (already running)
Nothing to do. The bot runs on the Google Cloud VM with the rest of the paper system. Open the dashboard on the
iPhone, sign in, and the first tab is **MNQ bot**. Alpaca paper orders show at https://app.alpaca.markets (paper).

### Your own computer (optional; needed later for Topstep)
Topstep requires orders to come from your own computer. The same bot runs locally like this:

1. Install **Python 3.11 or newer** from https://www.python.org/downloads/ (Windows: tick "Add Python to PATH").
2. Download the code: on GitHub open `kelvinshiggy-spec/quant-trader`, switch to branch
   `claude/project-thread-x19jj8`, click **Code → Download ZIP**, and unzip it.
3. Open Terminal (Mac) or PowerShell (Windows) in the unzipped folder and run:
   `python -m pip install -r requirements.txt`
4. In Alpaca, open a **second paper account** (Alpaca dashboard → account menu → "Open new paper account") and
   create API keys for it. Using a separate paper account keeps the local bot from fighting the cloud bot over the
   same QQQ position.
5. Run `python -m qt.local setup` and paste the new paper key, secret, and a dashboard password when asked.
   They are saved only in `.env.local` on your computer.
6. Run `python -m qt.local`. Leave the window open and the computer awake from 6:30 AM to 1:30 PM Pacific on
   trading days. Dashboard: http://127.0.0.1:8080 (user `admin`).
7. `python -m qt.local status` prints the heartbeat and totals. Ctrl+C stops it; an open position keeps its broker
   stop and its close order.

## 6. MNQ data and futures simulators ($0 budget)

* **Free and automated:** Yahoo Finance `MNQ=F` 1-minute bars, last ~30 days only, unofficial (no SLA, personal-use
  terms). The bot archives them daily from 2026-12-02, so real MNQ history grows by one session per day, and the
  dashboard shows QQQ-vs-MNQ decision agreement once 15 sessions are stored (the first download backfills ~20).
* **Free, needs your computer:** NinjaTrader's simulator (no time limit, 14-day live data trial) can show how far
  back MNQ 1-minute history goes, but our Python bot can't trade through it without a paid API.
* **Not free:** multi-year MNQ minute history (Databento, CME DataMine intraday), the Topstep/ProjectX API
  ($14.50–$29/month), the Tradovate API ($25/month), Rithmic ($100/month). None purchased.
* Prop-firm automation rules: `/mnt/project-files/quant-trader/prop-firms-2026-12-02.md`.

## 7. Remaining blockers before any live deployment

1. No actual MNQ fills: every result is QQQ-based until a futures account (prop or broker sim) is connected.
2. Topstep's API costs $14.50–$29/month and Live Funded accounts can't use it; $0 budget means it isn't connected.
3. Written automation confirmation from the prop firm is outstanding (Kelvin sends the template message).
4. The historical gate is not met (lower 90% bound 40% < 50%).
5. 100 forward trades will take about 5 months.

# IBKR paper trading: real MNQ futures for the frozen bot

Built 2026-12-04. **Paper only.** The code refuses any IBKR account that is not a paper account (paper ids start
with `DU`) and refuses the live ports 4001/7496. There is no setting that turns this off.

## What runs

| Layer | File | What it does |
|---|---|---|
| Strategy | `qt/core/noise_area.py` | Frozen Improved Noise Area, unchanged |
| Risk | `qt/core/risk.py`, account `ibkr_paper_150k_mirror` | Same sizing as the frozen config: 1 MNQ at today's volatility (hard cap 2) |
| Runner | `qt/core/runner.py` | Broker-independent: checks at :00/:30 from 10:00 to 15:30 ET, entries, exits, flat by 15:59 ET |
| Execution | `qt/ibkr/adapter.py` | IBKR through IB Gateway (`ib_async` 3.0.0): front-month MNQ, market orders, stop + target + timed close as one OCA group |
| Service | `python -m qt.ibkr` (or `python -m qt.local`) | Loop, reconnects, heartbeat `ibkr`, trades in kv `ibkr_noise_trades` and `data-local/ibkr/trades.csv` |

**Signal:** QQQ 1-minute bars from Alpaca's free feed, exactly as the strategy was validated (QQQ was the MNQ proxy
in every test). The bands are percentages, so the stop (2 band widths) and target (3 band widths) are applied to
the real MNQ fill price. `IBKR_SIGNAL=mnq` would use MNQ's own bars from IBKR, but that needs a paid CME
subscription (below), so it is off.

**Protection at IBKR's side:** every entry gets three exit orders linked so that the first one to fill cancels the
others: the protective stop, the profit target, and a market order that only wakes up at 3:59 PM ET. So the
position is closed by IBKR even if your computer sleeps or the bot crashes. If the stop is not confirmed, the bot
closes the position and pauses itself.

## What it costs

| Item | Cost | Source (read 2026-12-04) |
|---|---|---|
| IBKR free trial (simulated account, delayed data) | $0, no deposit | IBKR FAQ "What does the free trial account include?" |
| IBKR paper account attached to a real account | $0, but IBKR says it opens "once your live account has been funded" | IBKR FAQ "What is a Paper account?" |
| Futures data on paper without a subscription | $0, 10 minutes delayed | IBKR "PaperTrader delayed data" page |
| CME real-time Level 1 (non-professional) | **USD 1.55/month**, needs a funded account with at least USD 500 | IBKR market data pricing |
| IB Gateway, `ib_async` | $0 | |

Nothing paid is needed: the bot decides on real-time QQQ from Alpaca, and IBKR simulates the MNQ fills. The 10-minute
delay only affects the MNQ quote shown in logs. **Not verified yet:** whether a free-trial login can use the API
(IB Gateway), and how closely IBKR's paper fills track the real market (IBKR says paper fills come from the top of
the book and may be kinder than live). The first week of fills will show both.

## Step by step (about 30 minutes, on a Windows or Mac computer)

IB Gateway is a desktop program, so this part needs a computer. Your iPhone is enough to watch results (step 8).

1. **Open an IBKR login.**
   - Easiest ($0, no deposit): go to interactivebrokers.com, choose **Free Trial**, and sign up with your email.
     You get a simulated account with a username and password.
   - If the free trial cannot connect in step 5, open a normal IBKR account instead (no minimum deposit), then
     in **Client Portal → Settings → Paper Trading Account** create the paper login. IBKR says the paper login
     unlocks once the real account has money in it. Your real money is never traded: the bot refuses live accounts.
2. **Allow futures.** In Client Portal → **Settings → Trading Permissions**, add **Futures** for the United
   States. (A free trial may already allow it.)
3. **Install IB Gateway.** On interactivebrokers.com search for "IB Gateway", download the **Stable** version,
   and install it. It must be version 10.51 or newer (IBKR requires this for API connections from December 2026).
4. **Log in to IB Gateway.** Choose **IB API** and **Paper Trading**, then enter your **paper** username and
   password (for a normal account the paper username is different from your main one).
5. **Check the API settings.** In IB Gateway: **Configure → Settings → API → Settings**.
   - Socket port: **4002**
   - Untick **Read-Only API** (the bot needs to place paper orders)
   - Keep **Allow connections from localhost only** ticked
   - Under **Lock and Exit**, set the auto-restart time to after 5 PM Eastern (for example 11:45 PM)
6. **Get the bot code** (skip if you already ran the local bot):
   install Python 3.11+ from python.org (Windows: tick "Add Python to PATH"), download this repository's
   branch as a ZIP from GitHub and unzip it, open Terminal (Mac) or PowerShell (Windows) in that folder, and run
   `python -m pip install -r requirements.txt`.
7. **Turn on the IBKR bot.** In the same window run:
   - `python -m qt.local ibkr-setup` (press Enter for port 4002). If you have no `.env.local` yet it first asks
     for Alpaca paper keys (used only to read QQQ prices; your existing paper keys are fine because the Alpaca copy
     of the bot is not started unless you say so) and a dashboard password.
   - `python -m qt.local` to start. Leave it running with the computer awake from 6:30 AM to 1:05 PM Pacific on
     trading days.
8. **Watch it on your iPhone.** Install **IBKR Mobile**, log in with the **paper** username, and you will see the
   MNQ positions, orders and fills. On the computer, `python -m qt.local status` prints the heartbeat and totals.

**Pause / resume:** `python -m qt.local ibkr-pause` stops new entries (an open trade keeps its stop, target and
3:59 PM exit). `python -m qt.local ibkr-resume` restarts entries, including after the bot paused itself.

**Weekly:** IB Gateway restarts itself every night but asks you to log in again about once a week (usually Sunday).
If it is logged out, the bot keeps retrying and sends an alert; open IB Gateway and log in.

## Why not on the cloud server

The current Google Cloud server has 1 GB of memory and is already full with the Alpaca bot. IB Gateway is a Java
program that needs several hundred MB more. Running it there would mean a bigger server, which costs money, so it
was not done. For a personal IBKR account the code itself is allowed to run in the cloud (`FIRM_EXECUTION`).

## Live trading

Disabled. Going live would need: a review after 100 forward trades, IBKR fills compared with the real market,
removing the paper-only check in a reviewed change, and Kelvin's explicit approval.

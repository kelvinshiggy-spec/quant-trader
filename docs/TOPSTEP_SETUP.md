# Topstep 50K: Practice connection and safeguard self-test on your Mac

Everything here runs on **your Mac** (Topstep forbids orders from servers, VPS or VPN). The bot only trades the free
**Practice** account until you authorize the Combine yourself (step 9). Live Funded accounts can never be traded by the
API (Topstep rule), and the code refuses them.

## 1. Topstep website (after you buy the 50K Combine)
1. Topstep Dashboard -> **Accounts** -> **Add-ons** -> Practice Account -> **Activate**. If it is greyed out, finish the
   ID verification email first. The Practice account only exists while the Combine subscription is active and stops
   when you pass, so we test on it first.

## 2. ProjectX API subscription ($14.50/month)
1. Go to **dashboard.projectx.com** -> Create Account (email, a **username**, a password). Write the username down.
2. ProjectX Dashboard -> **Subscriptions** -> **ProjectX API Access** -> enter card -> promo code **`topstep`** -> confirm.
3. Open **TopstepX** (topstepx.com) -> **Settings (gear)** -> **API** -> **ProjectX Linking** -> **Add Link** -> confirm.
4. Back in the ProjectX Dashboard, refresh: your Topstep accounts should be listed. (If not: allow pop-ups, or try an
   Incognito window, then repeat step 3.)
5. TopstepX -> Settings -> API -> **Add API Key** -> copy the key. Keep it private: it can trade every account you own.

## 3. Unpack the bot
1. In Finder, open **Downloads** and double-click **quant-trader-topstep.zip**. You get a folder
   `quant-trader-topstep`. (It uses the Python you already installed for the IBKR bot; nothing new to install, and the
   running IBKR bot is not touched.)

## 4. Connect (read-only, no orders)
Open **Terminal** and paste these one at a time:

```
cd ~/Downloads/quant-trader-topstep
~/quant-trader/.venv/bin/python -m qt.topstep setup
```
Type your ProjectX **username**, paste the **API key** (it stays hidden while you paste), then type the **id of the
account named PRACTICE** from the list it prints.

```
~/quant-trader/.venv/bin/python -m qt.topstep check
```
It logs in, lists your accounts, finds the MNQ contract, downloads Topstep's own MNQ bars and shows the balance. Nothing
is traded. I can read the result from `data-local/topstep/connect_report.json`.

## 5. Safeguard self-test (Practice only, needs the futures market open: Sunday after 3 PM PT, weekdays)
```
~/quant-trader/.venv/bin/python -m qt.topstep selftest
```
Part A trips every safeguard on purpose with nothing sent (no stop, oversize, kill switch, stale data, duplicate,
lost connection, unreconciled position/balance, unknown loss limit, daily loss cap, losing streak, slippage, hedge,
cloud, Live account, unauthorized Combine, outdated rules, news window) and confirms Topstep received no order.
Part B places **one** 1-MNQ trade on Practice with a stop and target, checks the stop is at Topstep, reconciles,
simulates a restart, refuses a duplicate and a second entry, then uses the kill switch to cancel and flatten.
Part C checks broker rejections and reconnection. Report: `data-local/topstep/selftest_report.json`.

## 6. Real MNQ data and backtest (replaces the QQQ proxy; can run any time, market open or not)
```
~/quant-trader/.venv/bin/python -m qt.topstep mnq-history
~/quant-trader/.venv/bin/python -m qt.topstep real-backtest
```
The first command downloads free real MNQ minute bars: TopstepX (as far back as the API allows), IBKR paper (only if
IB Gateway is running) and Yahoo. Each source that fails is just noted. The second runs the frozen champion on MNQ's own
bars and the Topstep simulators. Results: `data-local/topstep/mnq_history_report.json` and `realmnq_*.json`. I read
them from your Downloads folder. The older check still works:
`~/quant-trader/.venv/bin/python -m qt.topstep mnq-check topstep 2025-01-01`.

## 7. Practice forward run (NY session)
```
TOPSTEP_ORDERS=true caffeinate -i ~/quant-trader/.venv/bin/python -m qt.topstep run
```
Leave the Terminal window open. Stop with Ctrl+C. Status any time (new Terminal window):
`cd ~/Downloads/quant-trader-topstep && ~/quant-trader/.venv/bin/python -m qt.topstep status`

## 8. Kill switch
`~/quant-trader/.venv/bin/python -m qt.topstep kill` cancels every order, flattens and blocks new entries (also works by
creating the file `data-local/topstep/KILL`). Clear with `... unkill`. If the Mac or internet is down, flatten in
TopstepX by hand: the broker-side stop protects the open trade meanwhile, and Topstep flattens everything at 3:10 PM CT.

## 9. Trading the paid Combine: ONLY after you decide
Requires: a passed Practice self-test within 7 days before you authorize, then
`~/quant-trader/.venv/bin/python -m qt.topstep authorize <COMBINE_ID> combine` (type the authorization sentence), then
start the bot on that account (`TOPSTEPX_ACCOUNT=<COMBINE_ID> TOPSTEPX_KIND=combine TOPSTEP_ORDERS=true ... run`).
Evaluation settings: 3 MNQ, Topstep's $1,000 Daily Loss Limit, no new trades after +$1,350 in a day, 1 MNQ after
two losing days in a row until a winning day, 1 MNQ once within $1,000 of the profit target, NY session only, no
entries 5 minutes around CPI/NFP/PPI/FOMC. The bot sizes down (never up) when a rule would refuse the full size.

## 10. More than one account (later, one at a time, your approval)
```
~/quant-trader/.venv/bin/python -m qt.topstep fleet add <ID> practice|combine     # combine needs authorize first
~/quant-trader/.venv/bin/python -m qt.topstep fleet run                            # all bots + the monitor
~/quant-trader/.venv/bin/python -m qt.topstep fleet status
~/quant-trader/.venv/bin/python -m qt.topstep fleet kill                           # every account: cancel, flatten, stop
```
The monitor logs in separately and stops any account that breaks a limit (no hedging across accounts, contract
limits, 15 MNQ fleet cap, loss-limit buffer, silent bot holding a position).

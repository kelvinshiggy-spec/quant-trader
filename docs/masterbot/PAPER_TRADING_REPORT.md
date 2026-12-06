# Paper trading and forward testing (spec section 16)

Genuinely unseen data starts **Monday 2026-12-07**. Everything before that was examined by at least one study.

## What runs

| Portfolio | Where | Orders | State |
|---|---|---|---|
| IBKR paper, frozen champion, MNQ | Kelvin's Mac (`qt.local`, clientId 17) | real paper orders | running since Dec 5, untouched |
| Alpaca paper NOISE sleeve (QQQ) | cloud VM | paper orders | running since Dec 2 |
| Master bot virtual books (`qt/masterbot/forward.py`) | Mac (`LOCAL_BOTS=ibkr,master`) or by hand | **none** | ready; first run after Dec 7 close |

Virtual books in `forward.py`, each 1 MNQ, same engine and costs as the backtest:
- `noise`: frozen champion mirror (the IBKR bot's own fills stay the record of truth);
- `orb_shadow`: QQQ 60-minute gap+VWAP breakout, 0.25 ATR stop, 3R target (frozen 2026-12-06);
- `combined`: Noise priority, ORB only while Noise is flat;
- `topstep_50k / 100k / 150k`: a running virtual Combine each (1 / 2 / 2 MNQ), EOD-trailing MLL with intraday breach,
  target, 55% consistency, fees; restarts after a pass or breach;
- `personal_ibkr`: $50,000 virtual account, 2% risk per trade, IBKR margin check, rejections logged.

Recorded per trade/day: signals, trades, side, entry/exit minute, hold, exit reason, R, $, daily totals, equity, drawdown,
Topstep balance/floor/status, personal-account rejections. Stored in kv `mb_forward` (dashboard tab **Master bot**,
`/api/masterbot`) and `data/mb/forward/summary.json` + `trades.csv`.

## Test of the forward job on old data (not a result)

Running `forward.update` on Sep-Dec 2026 bars with the start moved to Nov 1 (a plumbing test only) produced 27 Noise
and 10 ORB trades, Topstep books active, personal book trading, no errors. That window is not unseen.

## Milestones (pre-registered, unchanged from Dec 2: `qt/core/config/forward_baseline.json`)

5 clean sessions (operations), then 25 / 50 / 100 trades compared with the backtest's 5th and 1st percentile; a fall
below the 1st percentile suspends. ORB activation needs: >= 100 forward ORB trades, combined forward result better than
Noise alone, and Kelvin's approval.

## How Kelvin starts the master-bot books on the Mac (optional)

1. Stop the bot window (Ctrl+C) only at a time with no open position (after 4 PM ET or before 9:30 AM ET).
2. In Terminal: `cd ~/quant-trader` and update the code (new ZIP of the branch, as on Dec 5).
3. Edit `.env.local`: `LOCAL_BOTS=ibkr,master`.
4. Start as before: double-click `start-bot.command`.
5. Dashboard -> **Master bot** tab shows the books after the first close.

Or run it once a day by hand without touching the bot: `cd ~/quant-trader && .venv/bin/python -m qt.masterbot.forward`.

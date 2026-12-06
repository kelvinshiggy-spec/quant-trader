# Central risk manager (spec section 13)

Code: `qt/masterbot/risk_manager.py`; limits: `qt/masterbot/config/risk.json` (one `default` block + profiles
`ibkr_paper`, `personal_ibkr`, `topstep_50k`, `topstep_100k`, `topstep_150k`). Every order from every strategy passes
`RiskManager.check()` before it reaches any broker adapter. Tests: `tests/test_masterbot.py` (risk part: 9 tests).

## Protections

| Protection | How it works | Default |
|---|---|---|
| Emergency kill switch | `State.kill_switch` refuses every new order | off |
| Broker connection | no order while disconnected | |
| Stale / missing data | last bar older than the limit -> no order | 150 s |
| Protective stop required | order without a valid stop on the correct side is refused; stops are set before entry and never widened | |
| Duplicate orders | each signal id is accepted once | |
| Max risk per trade | $ cap and % of equity; for prop accounts optionally a share of the remaining loss allowance | $1,500 / 2% |
| Prop floor buffer | contracts are reduced until a stop-out cannot reach the MLL floor minus a buffer | $250 |
| Daily loss limit | no new entries after the day's loss reaches it (not reset between sessions) | $1,000 (prop: per profile) |
| Weekly drawdown limit | same, per week | $2,500 |
| Loss streak | halve size after 4 losses in a row; pause 60 min after 6 | |
| Volatility | size capped at the abnormal-day maximum when realised-vol percentile >= 95% or the day is abnormal | 1 contract |
| Spread / slippage | refuse when spread > 4 ticks or average slippage of the last 5 fills > 4 ticks | |
| Max contracts per trade / total / correlated group | MNQ, NQ, MES, ES, MYM, M2K, QQQ, SPY, DIA, IWM are one equity-index group | 2 / 2 / 2 (Topstep 50K: 1) |
| Max simultaneous positions | | 2 |
| One position per symbol | no adding, no averaging down, no pyramiding | |
| No conflicting positions | refuses a trade opposite to an open position in a correlated instrument | |
| Trading hours | no entries within N minutes of the mandatory flat time | IBKR 15:59 ET; Topstep 16:10 ET with 15 min buffer |
| Scheduled news | within 2 min of a high-impact release, size capped (and never above 50% of the prop firm's max) | |
| Never | martingale, revenge trading, averaging down, size increase after losses | enforced by the sizing code |

Owner overrides may only **tighten** limits; raising a limit needs Kelvin's approval (file note in `risk.json`).

## How strategies share it (execution hierarchy, `qt/masterbot/orchestrator.py`)

1. data integrity -> 2. regime label -> 3. Noise scan -> 4. ORB scan -> 5. risk validation -> 6. Noise priority ->
7. ORB only with spare capacity and only in `active` mode (currently `shadow`) -> 8. confluence logged without extra
size -> 9. no conflicting or duplicate positions -> 10. no trade if nothing qualifies.

## Not yet wired to a live broker

The running IBKR paper bot (frozen runner, clientId 17) keeps its own, older caps ($1,000 daily stop, 1-2 MNQ) and
was not changed or restarted. The central risk manager is used by the master bot's orchestrator, the forward
virtual books and the Topstep profiles; wiring it in front of the IBKR runner is a later step that needs a restart of
the running bot (Kelvin's call).

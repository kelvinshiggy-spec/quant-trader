# Independent audit + 2017-2023 validation protocol (written 2026-12-02 ~00:20 UTC, before any 2017-2023 result was seen)

Strategies and parameters: frozen exactly as in qt/daytrade/crt_orb.py (12 variants: CRT+FVG 4, ORB+retest 8). No re-optimisation.

## Already established (2024-2026 data, before this protocol)
- Implementation: independent re-implementation (qt/audit/strategies.py + execution.py) matches the bot on 22,518 of 22,518 trades (SPY/QQQ/GLD).
- 60 random trades (30 per strategy) re-derived from raw timestamped bars: 60/60 consistent.
- Gross R per trade on SPY/QQQ/GLD 2024-26: ORB variants +0.04..+0.15R, CRT variants -0.04..-0.12R.
- The bot's index-ETF cost model (0.5 bps half spread + 2 bps slippage per side) = 0.22-0.37R per trade because stops are only 14-24 bps wide.

## Validation (untouched period 2017-01-03 .. 2023-12-29)
Primary instruments (futures-equivalent): SPY, QQQ, GLD (Alpaca SIP 1-min) and, independently, Dukascopy
USA500IDXUSD / USATECHIDXUSD / XAUUSD 1-min bid/ask (CFDs; NOT CME futures - no free CME intraday history exists).
Secondary: the frozen 40-symbol universe (names listed after 2017 have fewer days).

Costs:
- ETFs: measured cost model from the real-quote audit on 2024-2026 trades (qt/audit/quote_audit.py), fixed before validation;
  reported alongside the bot's original model.
- Dukascopy: actual bid/ask candles (enter at ask/bid, exits on the correct side) + CME micro commission $0.62/side converted
  with micro multipliers (MES $5/pt, MNQ $2/pt, MGC $10/oz) + 1 tick stop slippage, ticks 0.25/0.25/0.10.

Pass (per variant, same bar as the Dec 1 protocol): >= 200 trades, mean net R > 0 at 1x and 2x costs, PF >= 1.10,
>= 60% of calendar years positive, Holm-adjusted p <= 0.05 over the 12 variants (one-sided t-test on net R per trade).
A variant counts as a real edge only if it passes on BOTH the ETF data and the independent Dukascopy data.
Nothing found in 2017-2023 is used to change parameters.

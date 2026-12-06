# MFE / MAE analysis of the champion (spec section 21)

2,562 champion trades, QQQ 1-minute proxy for MNQ, in R (1R = distance to the 2-band stop). File:
`data/mb/champion_mfe_mae.csv` (one row per trade: MFE, MAE, exit, R).

| Percentile | 10% | 25% | 50% | 75% | 90% |
|---|---|---|---|---|---|
| MFE, all trades (best open profit) | 0.04R | 0.11R | 0.30R | 0.77R | 1.47R |
| MAE, all trades (worst open loss) | -0.77R | -0.46R | -0.23R | -0.11R | -0.04R |
| MAE of winners | -0.38R | -0.21R | -0.11R | -0.05R | -0.01R |
| MFE of losers | 0.02R | 0.06R | 0.15R | 0.33R | 0.62R |

- Only **3.3% of losers were ever up 1R**: a break-even or trailing rule has little to protect, which is why those
  challengers did not help.
- Only **5% of winners were ever down more than 0.5R**: a tighter stop would cut few winners, which is why tighter
  stops change little.
- **9.6%** of trades reach the 1.5R target. Of stopped trades, 13.8% would have reached the target later.
- Trades closed by the band signal left on average 0.57R that later came back; trades closed at the target would have
  gone on average another 1.0R. Neither is exploitable: the "no target" and wider-target variants show the extra
  gains are offset by trades that give it back (flat plateau in `RISK_REWARD_OPTIMIZATION.md`).
- Average hold 105 minutes; 10:00 ET entries have the largest MFE (0.68R) and are the most profitable hour.

Conclusion: the champion's exits are already near the best simple rules for its MFE/MAE profile.

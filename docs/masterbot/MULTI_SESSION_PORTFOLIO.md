# Multi-session portfolio (spec section 22)

Question: is a portfolio of the best 1, 2, 3 or all sessions (or a dynamic choice) better than one session?

## Candidate sessions after validation

| Session | Validated strategy | Tradable on Topstep / IBKR with free data? |
|---|---|---|
| NY cash (10:00-15:59 ET) | Noise champion on Nasdaq-100 | yes (MNQ, QQQ signal) |
| NY morning | ORB 60-min (shadow; 94% same direction as the champion) | yes |
| Hong Kong / Tokyo | ORB 60-min on the Nasdaq-100 CFD (passes 2016-22; Tokyo fades on 2023-26) | MNQ trades then, but the study used CFD data; no free MNQ overnight intraday data to confirm |
| Every other session / market | none | |

## Portfolios

| Portfolio | Result |
|---|---|
| Best 1 session (NY, champion) | +0.060R per trade, $71,459, max DD -$5,058, Sharpe 1.45 (2016-26, 1 MNQ) |
| Best 2 (NY champion + NY ORB) | = Track C: $74,816, max DD -$6,554, Sharpe 1.39, weaker on 2023-26. **Not better.** |
| Best 3 (+ Hong Kong ORB) | not built: the only extra candidate rests on one CFD cell; a combined test would need MNQ overnight data (not free) and would be selected on data already seen |
| All sessions | every non-Nasdaq or non-NY Noise session loses money; adding them only adds losses |
| Dynamic session choice | no regime or session signal passed validation, so there is nothing to switch on |

Central daily and weekly loss limits are shared across sessions and **not reset between sessions** (risk manager);
the Topstep trading day runs 6 PM-4:10 PM ET, so an overnight session's loss counts against the same day.

**Conclusion: one session (New York, champion) is the best validated portfolio.** Forward shadow books will show
whether the NY ORB adds anything; an Asian-session Nasdaq ORB stays research until MNQ overnight data can be tested.

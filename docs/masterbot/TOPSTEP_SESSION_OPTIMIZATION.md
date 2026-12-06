# Topstep per session (spec section 22)

Topstep trades CME futures from 6 PM ET (Sunday-Thursday) to the 3:10 PM CT (4:10 PM ET) flat time. All 22 study
sessions fall inside that window, so the session question for Topstep is only which ones have an edge.

| Session | Topstep-tradable product | Validated edge | Topstep use |
|---|---|---|---|
| NY cash 10:00-15:59 ET | MNQ | Noise champion | **yes** (simulations in `TOPSTEP_ACCOUNT_COMPARISON.md`) |
| NY morning | MNQ | ORB 60-min (shadow) | no; adding it lowers funded survival (50K: 37% vs 73% at 120 days) |
| Asia / Europe / overnight | MNQ, MES, MGC, MCL, M6E ... | none validated | no |

Rules that matter per session:
- An overnight trade belongs to the next Topstep trading day; its loss counts toward that day's consistency and the
  MLL. The champion holds nothing overnight.
- Flat by 4:10 PM ET; the champion exits at 3:59 PM ET.
- No full-size positions into scheduled news: the risk manager caps size within 2 minutes of FOMC/CPI/NFP. The champion's
  first check is at 10:00 ET, after the 8:30 ET releases; FOMC (2 PM ET) falls inside its window and FOMC days were
  slightly negative (-0.04R, 88 trades) but skipping them did not pass validation.

Best Topstep session schedule: **New York cash session only, champion only, 1 MNQ on a 50K Combine.**

# Astro / astrology research engine (research only)

Tests astronomical events and astrology states, the 16 original technical strategies, and their combinations across
a dynamically discovered universe. Never places orders; nothing here is imported by the engine. Protocol:
`PROTOCOL.md` (committed before results, amendments logged at the end). Results: `results/GLOBAL_STRATEGY_LEADERBOARD.md`.

| File | Role |
|---|---|
| `discover.py` | Every Alpaca equity/ETF (active + delisted) and crypto pair, plus free FRED/EIA mirrors; exclusion log |
| `fetch.py` | Rate-limited, incremental downloads (parquet cache; a file on disk is never downloaded again) |
| `ephemeris.py` | Offline PyEphem positions on an hourly grid 1970-2027 (cached) |
| `signals.py` | Events (phases, perigee, eclipses, ingresses, stations, Bradley turns) and states (signs, aspects, retrogrades, void-of-course Moon, planetary hours) at bar closes |
| `panel.py` | Point-in-time eligibility, costs, bad-print and duplicate-history checks, hourly bars from 5-minute data |
| `study.py` | Vectorised Welch tests, 200 placebo calendars, BH, holdout evaluation |
| `run_astro.py` | Astro-only stage 1 + stage 2 (`daily` or `hourly`) |
| `technical.py` | 16 strategies (`daily`, `intraday`, `crypto` stages, parallel) |
| `combos.py` | Per-instrument technical validation + astro x technical filters with whole-day placebo calendars |
| `report.py` | GLOBAL_STRATEGY_LEADERBOARD.md |

Re-run (needs `ALPACA_PAPER_API_KEY` / `ALPACA_PAPER_API_SECRET`; about 1.5 hours, mostly the free API's rate limit):

1. `pip install -r requirements.txt ephem`
2. `python -m qt.astro.discover data/astro/meta`
3. `python -m qt.astro.fetch daily data/astro` and `python -m qt.astro.fetch reference data/astro`
4. `python -m qt.astro.select data/astro`
5. `python -m qt.astro.fetch intraday data/astro data/astro/meta/intraday_5min_symbols.txt` and `python -m qt.astro.fetch crypto data/astro`
6. `python -c "from pathlib import Path; from qt.astro import panel; panel.hourly_equity_from_min5(Path('data/astro'))"`
7. `python -m qt.astro.run_astro data/astro data/astro/out daily` and `... hourly`
8. `python -m qt.astro.technical data/astro data/astro/out daily` (then `intraday`, `crypto`)
9. `python -m qt.astro.combos data/astro data/astro/out` and `python -m qt.astro.report data/astro data/astro/out`

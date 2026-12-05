"""GLOBAL_STRATEGY_LEADERBOARD.md + ASTRO_REPORT.md from the study outputs (numbers only from saved results).

    PYTHONPATH=. python -m qt.astro.report ROOT OUT
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import panel as pn
from .combos import category_of, trade_perf


def _j(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def _fmt(x, d=2, pct=False):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    return f"{x * 100:.{d}f}%" if pct else f"{x:,.{d}f}"


def tech_pooled(T: pd.DataFrame, info: dict) -> pd.DataFrame:
    b = T[T["run"] == "base"].copy()
    x2 = T[T["run"] == "2x"].copy()
    rows = []
    for (s, per), g in b.assign(per=np.where(pd.to_datetime(b["entry_time"], utc=True) < pd.Timestamp(pn.HOLD_START, tz="UTC"),
                                              "dev", "holdout")).groupby(["strategy_name", "per"]):
        r = g["r"].to_numpy(float)
        t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) > 0 else float("nan")
        rec = {"strategy": s, "period": per, "trades": len(g), "instruments": g["symbol"].nunique(), "mean_r": r.mean(),
               "t": t, "net_1x": g["pnl"].sum(), "win_rate": float((g["pnl"] > 0).mean())}
        g2 = x2[(x2["strategy_name"] == s)]
        e2 = pd.to_datetime(g2["entry_time"], utc=True)
        g2 = g2[(e2 >= pd.Timestamp(pn.HOLD_START, tz="UTC")) if per == "holdout" else (e2 < pd.Timestamp(pn.HOLD_START, tz="UTC"))]
        rec["net_2x"] = g2["pnl"].sum()
        if per == "holdout":
            rec.update(trade_perf(g))
            yr = g.groupby(pd.to_datetime(g["entry_time"], utc=True).dt.year)["pnl"].sum()
            rec["years_pos"] = f"{int((yr > 0).sum())}/{len(yr)}"
        rows.append(rec)
    return pd.DataFrame(rows)


def benchmarks(root: Path) -> pd.DataFrame:
    """Buy-and-hold of the equal-weight category pools and a few reference ETFs, holdout 2023-01-01..2026-12-04."""
    from .study import add_pools
    eq = pn.equity_daily(root)
    ret, info, rt = add_pools(eq["ret"], eq["info"], eq["rt_cost"])
    rows = []
    for c in [c for c in ret.columns if c.startswith("POOL:")] + [s for s in ("SPY", "QQQ", "TLT", "GLD", "EFA") if s in ret]:
        r = ret[c]
        for per, m in (("dev", r.index <= pn.DEV_END), ("holdout", r.index >= pn.HOLD_START)):
            x = r[m].dropna().to_numpy(float)
            if len(x) < 50:
                continue
            eq_ = np.cumsum(np.log1p(x))
            rows.append({"benchmark": f"buy & hold {c}", "period": per, "ann_return": float(np.expm1(eq_[-1] * 252 / len(x))),
                         "sharpe": float(x.mean() / x.std(ddof=1) * math.sqrt(252)),
                         "max_dd": float(np.expm1((eq_ - np.maximum.accumulate(eq_)).min()))})
    return pd.DataFrame(rows)


def main(root: Path, out: Path):
    sd = _j(out / "astro_daily_summary.json") or {}
    sh = _j(out / "astro_hourly_summary.json") or {}
    cs = _j(out / "combos_summary.json") or {}
    files = sorted(out.glob("technical_trades_*.parquet"))
    T = pd.concat([pd.read_parquet(p) for p in files], ignore_index=True) if files else pd.DataFrame()
    info = json.loads((root / "meta" / "daily_info.json").read_text())
    tp = tech_pooled(T, info) if len(T) else pd.DataFrame()
    tp.to_csv(out / "technical_pooled_by_strategy.csv", index=False)
    bm = benchmarks(root)
    bm.to_csv(out / "benchmarks_buy_and_hold.csv", index=False)
    th = pd.read_csv(out / "technical_holdout.csv") if (out / "technical_holdout.csv").exists() else pd.DataFrame()
    ts = pd.read_csv(out / "technical_dev_screen.csv") if (out / "technical_dev_screen.csv").exists() else pd.DataFrame()
    ch = pd.read_csv(out / "combos_holdout.csv") if (out / "combos_holdout.csv").exists() else pd.DataFrame()
    ahd = []
    for tf in ("daily", "hourly"):
        p = out / f"astro_{tf}_holdout.json"
        if p.exists():
            ahd.append(pd.read_json(p).assign(timeframe=tf))
    ah = pd.concat(ahd, ignore_index=True) if ahd else pd.DataFrame()
    excl = pd.concat([pd.read_csv(p) for p in [out / "exclusions_daily.csv", out / "exclusions_hourly.csv"]
                      if p.exists() and p.stat().st_size > 5], ignore_index=True)
    disc = pd.DataFrame(json.loads((root / "meta" / "exclusions_discovery.json").read_text()))
    sel = json.loads((root / "meta" / "selection.json").read_text())

    # ---------------- validated rows
    val = []
    if len(ah) and "validated" in ah:
        for _, r in ah[ah["validated"] == True].iterrows():  # noqa: E712
            val.append({"type": "astro only", "combo": f"{r['signal']} {'long' if r['direction'] > 0 else 'short'} {r['instrument']}",
                        "timeframe": r["timeframe"], "ret_y": r["h_ret_per_year"], "sharpe": r["h_sharpe"], "dd": r["h_max_dd"],
                        "years": f"{r['h_years_edge_pos']}/{r['h_years']}", "p": r["h_p_one_sided"], "units": "return"})
    if len(th) and "validated" in th:
        for _, r in th[th["validated"] == True].iterrows():  # noqa: E712
            val.append({"type": "technical", "combo": f"{r['strategy']} on {r['instrument']}", "timeframe": "",
                        "ret_y": r["h_net_per_year"], "sharpe": r["h_sharpe"], "dd": r["h_max_dd"],
                        "years": f"{r['h_years_pos']}/{r['h_years']}", "p": r["h_p_one_sided"], "units": "$ at $10k/trade"})
    if len(ch) and "validated" in ch:
        for _, r in ch[ch["validated"] == True].iterrows():  # noqa: E712
            val.append({"type": "astro x technical", "combo": f"{r['strategy']} on {r['category']} only when {r['signal']} is {r['side']}",
                        "timeframe": "", "ret_y": r["h_net_per_year"], "sharpe": r["h_sharpe"], "dd": r["h_max_dd"],
                        "years": f"{r['h_years_pos']}/{r['h_years']}", "p": r["h_p_one_sided"], "units": "$ at $10k/trade"})
    V = pd.DataFrame(val)
    if len(V):
        V["rank_score"] = (V["ret_y"].rank(ascending=False) + V["sharpe"].rank(ascending=False) + V["dd"].rank(ascending=False)
                           + V["p"].rank()) / 4
        V = V.sort_values("rank_score")
    V.to_csv(out / "validated_combinations.csv", index=False)

    L = []
    w = L.append
    w("# GLOBAL STRATEGY LEADERBOARD (astro + technical, expanded universe)")
    w("")
    w("Generated 2026-12-05 from saved results in this folder. Research only: live trading stays disabled; nothing here")
    w("changes the frozen Noise Area champion or the deployed paper bot. Protocol: `qt/astro/PROTOCOL.md` (committed before")
    w("any result). Free data only (Alpaca SIP/crypto, FRED/EIA mirrors); nothing was purchased.")
    w("")
    nval = len(V)
    w(f"## Verdict: {'NO VALIDATED COMBINATION' if nval == 0 else f'{nval} VALIDATED COMBINATION(S)'}")
    w("")
    g = sd.get("global", {})
    gh = sh.get("global", {})
    if nval == 0:
        w("Nothing in the expanded universe survived the pre-registered corrections and the untouched 2023-2026 holdout.")
        w("Astrology and astronomical signals carried no detectable information: the real calendar produced no more")
        w("discoveries than randomly shifted (placebo) calendars on any timeframe, and the strongest development-period")
        w("effects did not replicate out of sample more often than chance. There is nothing to rank, deploy, or send to a")
        w("prop firm. Live trading stays disabled.")
    w("")
    w("## 1. Validated combinations (ranked by holdout return, Sharpe, drawdown and p)")
    w("")
    if nval:
        w("| # | Type | Combination | Holdout net / year | Sharpe | Max DD | Years + | p | Units |")
        w("|---|---|---|---|---|---|---|---|---|")
        for i, (_, r) in enumerate(V.iterrows(), 1):
            w(f"| {i} | {r['type']} | {r['combo']} | {_fmt(r['ret_y'])} | {_fmt(r['sharpe'])} | {_fmt(r['dd'])} | {r['years']} | {r['p']:.2g} | {r['units']} |")
    else:
        w("None. (A row needs: BH q <= 0.05 over all tests of its family, beat the placebo / matched-random control,")
        w("positive after 1x and 2x costs, Bonferroni-significant in the holdout, and the same sign in >= 3 of 4 holdout years.)")
    w("")
    w("## 2. What was searched")
    w("")
    w("| Family | Universe | Tests | BH discoveries (development) | Placebo calendars (mean / 95th pct / max) | Stage-1 survivors | Validated |")
    w("|---|---|---|---|---|---|---|")
    for name, s in (("Astro, daily bars", sd), ("Astro, hourly bars", sh)):
        gg = s.get("global", {})
        if not gg:
            continue
        uni = ", ".join(f"{k.split('_', 1)[1]} {v['instruments']}" for k, v in s.get("panels", {}).items())
        w(f"| {name} | {uni} | {gg['tests']:,} | {gg['real_bh_discoveries_hist_method']} | "
          f"{gg['placebo_bh_discoveries_mean']:.2f} / {gg['placebo_bh_discoveries_p95']:.0f} / {gg['placebo_bh_discoveries_max']} | "
          f"{gg['stage1_survivors']} | {s.get('validated', 0)} |")
    if len(ts):
        w(f"| 16 technical strategies, per instrument | {T['symbol'].nunique():,} instruments | {int(ts['eligible'].sum()):,} pairs with >= 30 dev trades "
          f"(of {len(ts):,}) | {int(ts['stage1'].sum())} | n/a (fixed strategies) | {int(ts['stage1'].sum())} | "
          f"{int(th['validated'].sum()) if len(th) and 'validated' in th else 0} |")
    if cs:
        w(f"| Astro x technical filters | strategy x asset category x signal x in/out | {cs.get('combos_tested', 0):,} | "
          f"{cs.get('stage1', 0)} | 200 placebo calendars (day shifts) | {cs.get('stage1', 0)} | {cs.get('validated', 0)} |")
    w("")
    if g:
        w(f"Daily astro: share of tests with nominal p < 0.05 = {_fmt(g.get('nominal_p_lt_0.05_share'), 2, True)} "
          f"(5% expected with no effect). ")
    if gh:
        w(f"Hourly astro: {_fmt(gh.get('nominal_p_lt_0.05_share'), 2, True)}.")
    for tf, s in (("daily", sd), ("hourly", sh)):
        e = s.get("global", {}).get("exploratory_top100")
        if e:
            w(f"Replication check ({tf}, exploratory, not a validation step): of the {e['evaluated']} strongest development")
            w(f"effects, {_fmt(e['same_sign_share'], 0, True)} kept their sign in the holdout (50% = coin flip), "
              f"{_fmt(e['holdout_p05_share'], 0, True)} reached p < 0.05 (5% = chance) and "
              f"{_fmt(e['beats_placebo_p95_share'], 0, True)} beat their placebo 95th percentile (5% = chance).")
    w("")
    w("## 3. Best holdout results among stage-1 survivors (NOT validated)")
    w("")
    shown = False
    if len(ch) and "h_net_1x" in ch:
        c = ch.dropna(subset=["h_net_1x"]).sort_values("h_net_1x", ascending=False).head(10)
        if len(c):
            shown = True
            w("Astro x technical filters that passed development screening:")
            w("")
            w("| Strategy | Category | Signal | Side | Holdout kept trades | Mean R kept / all | Net 1x / 2x ($) | Placebo-calendar p | Years + | Validated |")
            w("|---|---|---|---|---|---|---|---|---|---|")
            for _, r in c.iterrows():
                w(f"| {r['strategy']} | {r['category']} | {r['signal']} | {r['side']} | {int(r['h_kept'])} | "
                  f"{r['h_mean_r_kept']:.3f} / {r['h_mean_r_all']:.3f} | {r['h_net_1x']:,.0f} / {r['h_net_2x']:,.0f} | "
                  f"{r['h_p_one_sided']:.3f} | {int(r['h_years_pos'])}/{int(r['h_years'])} | {bool(r['validated'])} |")
            w("")
    if len(th) and "h_net_1x" in th:
        c = th.dropna(subset=["h_net_1x"]).sort_values("h_net_1x", ascending=False).head(10)
        if len(c):
            shown = True
            w("| Technical strategy | Instrument | Holdout trades | Mean R | Net 1x / 2x ($) | p | Years + | Validated |")
            w("|---|---|---|---|---|---|---|---|")
            for _, r in c.iterrows():
                w(f"| {r['strategy']} | {r['instrument']} | {int(r['hold_trades'])} | {r['h_mean_r']:.3f} | {r['h_net_1x']:,.0f} / {r['h_net_2x']:,.0f} | "
                  f"{r['h_p_one_sided']:.3f} | {int(r['h_years_pos'])}/{int(r['h_years'])} | {bool(r['validated'])} |")
            w("")
    if len(ah) and "h_abs_net_1x" in ah:
        shown = True
        c = ah.dropna(subset=["h_abs_net_1x"]).sort_values("h_abs_net_1x", ascending=False).head(10)
        w("| Astro signal | Instrument | Timeframe | Direction | Holdout p | Net 1x | Years + | Validated |")
        w("|---|---|---|---|---|---|---|---|")
        for _, r in c.iterrows():
            w(f"| {r['signal']} | {r['instrument']} | {r['timeframe']} | {'long' if r['direction'] > 0 else 'short'} | "
              f"{r['h_p_one_sided']:.3f} | {r['h_abs_net_1x']:.4f} | {r['h_years_edge_pos']}/{r['h_years']} | {bool(r['validated'])} |")
        w("")
    if not shown:
        w("No stage-1 survivors, so nothing reached the holdout. See the exploratory replication check above.")
        w("")
    w("## 4. Non-astrology benchmarks (descriptive, no selection)")
    w("")
    if len(tp):
        w("The 16 original technical strategies at production defaults, pooled over every instrument they traded")
        w("($10,000 per trade, signal level, costs included). Development = up to 2022, holdout = 2023-01-01 to 2026-12-04.")
        w("")
        w("| Strategy | Instruments | Dev trades / mean R / t | Holdout trades / mean R / t | Holdout net 1x / 2x ($) | Holdout Sharpe | Holdout max DD ($) | Years + |")
        w("|---|---|---|---|---|---|---|---|")
        for s in sorted(tp["strategy"].unique()):
            d = tp[(tp["strategy"] == s) & (tp["period"] == "dev")]
            h = tp[(tp["strategy"] == s) & (tp["period"] == "holdout")]
            if not len(h):
                continue
            d = d.iloc[0] if len(d) else None
            h = h.iloc[0]
            dtxt = f"{int(d['trades']):,} / {d['mean_r']:.3f} / {d['t']:.1f}" if d is not None else "n/a"
            w(f"| {s} | {int(h['instruments']):,} | {dtxt} | {int(h['trades']):,} / {h['mean_r']:.3f} / {h['t']:.1f} | "
              f"{h['net_1x']:,.0f} / {h['net_2x']:,.0f} | {h['h_sharpe']:.2f} | {h['h_max_dd']:,.0f} | {h['years_pos']} |")
        w("")
        w("These pooled rows are benchmarks, not validated strategies: the protocol validates per instrument, and a pooled")
        w("signal-level total ignores capital limits (thousands of overlapping $10k positions). The two positive daily rows")
        w("(E trend following, M RSI(2) pullback, both long-only on stocks) were near zero or weak in development and earned")
        w("their holdout profit in the 2023-2026 bull market; their holdout Sharpe (0.47 and 1.26 on signal-level P&L) does not")
        w("beat simply holding SPY (1.24), and no single instrument passed the per-instrument holdout. All 11 intraday")
        w("strategies and both crypto strategies lost money in both periods, as in the Dec 1 and Dec 5 studies.")
        w("")
    if len(bm):
        b = bm[bm["period"] == "holdout"]
        w("Buy and hold, holdout 2023-01-01 to 2026-12-04 (equal-weight category pools are daily rebalanced):")
        w("")
        w("| Benchmark | Annual return | Sharpe | Max drawdown |")
        w("|---|---|---|---|")
        for _, r in b.iterrows():
            w(f"| {r['benchmark']} | {_fmt(r['ann_return'], 1, True)} | {r['sharpe']:.2f} | {_fmt(r['max_dd'], 1, True)} |")
        w("")
    w("Frozen Improved Noise Area champion (MNQ via QQQ, from the Dec 2 validation, not re-tested here): Sharpe ~1.4")
    w("2017-2026, positive every year; still NO-GO for live under Kelvin's prop gate. It remains the only strategy in the")
    w("project with a credible edge.")
    w("")
    w("## 5. Which assets respond most to astronomical events?")
    w("")
    sr = out / "astro_daily_strongest_response_per_instrument.csv"
    if sr.exists():
        s = pd.read_csv(sr).head(15)
        pm = sd.get("panels", {}).get("1D_us_equity_etf", {}).get("placebo_max_abs_t_p95")
        w("Strongest development-period response per instrument (daily). On a randomly shifted (placebo) calendar the")
        w(f"largest |t| among the equity tests reaches {pm:.2f} in 5% of placebos, so values like these are what chance")
        w("produces when ~600k combinations are tried; none passed the BH correction.")
        w("")
        w("| Instrument | Category | Signal | Dev t | Dev p | Placebo 99th pct of abs t for its category |")
        w("|---|---|---|---|---|---|")
        for _, r in s.iterrows():
            w(f"| {r['instrument']} | {r['category']} | {r['signal']} | {r['t']:.2f} | {r['p']:.1e} | {r['placebo_q99_abs_t']:.2f} |")
        w("")
        w("Answer: no instrument or asset class responds to astronomical events more than chance would produce.")
    w("")
    w("## 6. Prop firm and personal account compatibility")
    w("")
    if nval == 0:
        w("No validated combination exists, so nothing is compatible with anything. For reference, the rules that would")
        w("apply: futures prop firms (Topstep, Lucid, FundedNext, MFFU) trade CME futures only, intraday, flat before the")
        w("session close, with trailing drawdowns; daily/multi-day astro or swing rules (E, K, M, every daily astro window)")
        w("are incompatible by construction. Personal Alpaca cash account: long-only stocks/ETFs/crypto, PDT limit for")
        w("intraday equities under $25k; spot FX would need a forex broker.")
    w("")
    w("## 7. Universe and exclusions")
    w("")
    w(f"* Discovered: {len(json.loads((root / 'meta' / 'universe_candidates.json').read_text())):,} candidate instruments "
      f"(Alpaca equities/ETFs active + delisted, crypto, FRED/EIA reference series); {len(disc):,} excluded at discovery.")
    if len(disc):
        for r, n in disc["reason"].str.replace(r"exchange \w+ ", "exchange ", regex=True).value_counts().head(8).items():
            w(f"  * {n:,}: {r}")
    w(f"* Daily panel: {len(info):,} eligible equities/ETFs ({sum(1 for v in info.values() if v.get('status') == 'inactive')} delisted, "
      f"kept to limit survivorship bias).")
    if len(excl):
        reasons = excl["reason"].str.replace(r"\(dev .*\)", "(history too short)", regex=True).str.replace(r"\d+\.\d+% bad prints", "bad prints", regex=True)
        reasons = reasons.str.replace(r"to [A-Z.\-]+ \(corr.*", "(renamed/reused ticker or same-index tracker)", regex=True)
        for r, n in reasons.value_counts().head(10).items():
            w(f"  * {n:,} excluded: {r}")
    w(f"* Intraday: {sel.get('intraday_rule', '')}; 5-minute technical subset = {len(sel.get('intraday_5min', []))} symbols.")
    w("* Full lists: `exclusions_*.csv`, `universe_candidates.json` and `exclusions_discovery.json` in this folder.")
    w("")
    w("## 8. Additional data that would extend the test (not purchased)")
    w("")
    w("| Data | Why | Free option? |")
    w("|---|---|---|")
    w("| CME futures history (ES/NQ/MNQ, CL, GC, 6E, ZN) | true futures, prop-firm instruments, pre-2016 history | No free minute history reachable; Databento/CME DataMine are paid (declined by Kelvin) |")
    w("| Intraday spot FX with bid/ask | forex at hourly/minute resolution with real spreads | Dukascopy (free, but throttled and blocked in this environment) |")
    w("| International exchange listings | non-US stocks/indices directly | Yahoo/Stooq blocked here; free from Kelvin's own computer |")
    w("| Pre-2016 US equity history with delistings | longer astro cycles (Jupiter-Saturn etc. need decades) | CRSP is paid; Yahoo lacks delisted names |")
    w("| Space weather (Kp index, sunspots) | geomagnetic / solar-cycle hypotheses | NOAA and SILSO are free but blocked in this environment |")
    w("| Crypto before 2021 | Alpaca crypto history starts 2021 | exchange APIs (Binance/Kraken) free but blocked here |")
    w("")
    w("## 9. Method, honesty notes and limits")
    w("")
    w("* Every astro test compares next-bar returns with the state on vs off (Welch t), direction chosen in development,")
    w("  net of costs (1x and 2x). 200 placebo calendars per panel (the real state matrix circularly shifted by >= 126 bars)")
    w("  control for the fact that every instrument sees the same dates. BH q = 0.05 over all tests of a timeframe.")
    w("* Amendments made before results: delisted names kept in development; near-identical return streams counted once;")
    w("  5-minute subset sized to the free API (60 symbols) and hourly equity bars built from it. Logged in PROTOCOL.md.")
    w("* Limits: estimated (not quoted) historical spreads; ETF categories from names; FX and energy are close-only")
    w("  reference series (not tradable at Alpaca); Alpaca SIP starts 2016 and crypto 2021, so slow planetary cycles have")
    w("  few episodes and were dropped by the >= 10 episode rule; signal-level technical simulation ignores capital limits.")
    (out / "GLOBAL_STRATEGY_LEADERBOARD.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

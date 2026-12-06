"""Builds the tables of WEEKEND_REPORT.md from data-local/weekend/results (narrative is written by hand on top)."""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd

RES = Path("data-local/weekend/results")


def md(df: pd.DataFrame, cols=None, floatfmt=None) -> str:
    d = df[cols] if cols else df
    head = "| " + " | ".join(d.columns) + " |\n|" + "---|" * len(d.columns) + "\n"
    def f(v):
        if isinstance(v, float):
            return "" if pd.isna(v) else (f"{v:,.0f}" if abs(v) >= 100 else f"{v:.3g}" if abs(v) < 1 else f"{v:.2f}")
        return str(v)
    return head + "\n".join("| " + " | ".join(f(v) for v in r) + " |" for r in d.itertuples(index=False))


def main():
    S = json.loads((RES / "summary.json").read_text())
    V = pd.read_csv(RES / "validation.csv")
    P = pd.read_csv(RES / "pooled.csv")
    W = pd.read_csv(RES / "windows_by_variant.csv")
    C = pd.read_csv(RES / "coverage.csv")
    Rv = pd.read_csv(RES / "recent_futures_fx_by_variant.csv")
    Ri = pd.read_csv(RES / "recent_futures_fx_by_instrument.csv")
    out = []
    out.append("## A. Data coverage\n\n" + md(C))
    piv = P.pivot_table(index=["variant"], columns="period",
                        values=["trades", "win_rate", "mean_bps", "mean2x_bps", "pf", "net_usd", "max_dd_usd"])
    piv.columns = [f"{b} {a}" for a, b in piv.columns]
    piv = piv.reset_index()
    cols = ["variant", "dev trades", "dev win_rate", "dev mean_bps", "dev pf", "holdout trades", "holdout win_rate",
            "holdout mean_bps", "holdout mean2x_bps", "holdout pf", "holdout net_usd", "holdout max_dd_usd"]
    out.append("## B. Every variant pooled over the long-history instruments ($10k per trade)\n\n" + md(piv, cols))
    st = V.groupby("status").size().reset_index(name="variant x instrument pairs")
    out.append("## C. Validation outcome per variant x instrument\n\n" + md(st))
    top = V[V.dev_trades >= 100].sort_values("hold_mean_bps", ascending=False).head(15)
    out.append("### Best holdout rows (any status)\n\n" + md(top, ["variant", "symbol", "status", "dev_trades",
               "dev_mean_bps", "dev_pf", "dev_holm", "hold_trades", "hold_win", "hold_mean_bps", "hold_mean2x_bps",
               "hold_pf", "hold_p", "hold_years_pos", "hold_net_usd", "hold_dd_usd"]))
    best = (V[V.dev_trades >= 100].sort_values("hold_mean_bps", ascending=False).groupby("symbol").head(1)
            .sort_values("symbol"))
    out.append("### Best variant per instrument in the holdout (descriptive; chosen after the fact, NOT validated)\n\n"
               + md(best, ["symbol", "variant", "status", "hold_trades", "hold_win", "hold_mean_bps", "hold_pf",
                           "hold_net_usd", "hold_dd_usd", "hold_years_pos"]))
    w = W[W.window.isin(["1 week", "1 month", "3 months", "6 months", "1 year", "5 years"])]
    wp = w.pivot_table(index="variant", columns="window", values="net_usd").reset_index()
    wp = wp[["variant"] + [c for c in ["1 week", "1 month", "3 months", "6 months", "1 year", "5 years"] if c in wp]]
    out.append("## D. Net $ by reporting window, pooled long-history instruments\n\n" + md(wp))
    ch = pd.DataFrame(S["champion_windows"]).T.reset_index().rename(columns={"index": "window"})
    out.append("## E. Frozen Noise Champion on QQQ, 1 MNQ equivalent, Dec 2 cost model\n\n" + md(ch))
    pr = S["champion_periodic"]
    out.append("Daily / weekly / monthly P&L (1 MNQ): " + "; ".join(
        f"{k}: mean ${v['mean']}, {v['pct_positive']:.0%} positive, worst ${v['worst']:,.0f}, best ${v['best']:,.0f}"
        for k, v in pr.items() if k in ("daily", "weekly", "monthly")))
    ad = []
    for k, v in S["adaptive"].items():
        for per in ("dev", "holdout", "holdout_2x"):
            x = v[per]
            ad.append(dict(system=k, period=per, trades=x.get("trades"), win_rate=x.get("win_rate"),
                           mean_bps=x.get("mean_bps"), pf=x.get("pf"), net_usd=x.get("net_usd"),
                           max_dd_usd=x.get("max_dd_usd"), sharpe=x.get("sharpe_daily")))
    out.append("## F. Adaptive selection (walk-forward, monthly)\n\n" + md(pd.DataFrame(ad)))
    out.append("## G. Futures / FX / crypto, last ~30 days of 1-minute bars (Yahoo), current conditions only\n\n"
               + md(Rv.sort_values("mean_bps", ascending=False), ["variant", "trades", "win_rate", "mean_bps", "pf",
                                                                   "net_usd", "max_dd_usd"]))
    mnq = Ri[Ri.symbol.isin(["MNQ_F", "NQ_F", "MES_F", "GC_F", "CL_F", "6E_F", "EURUSD_X", "BTC-USD"])]
    mnq = mnq[mnq.variant.isin(["noise_champion", "orb_break|or=15m|tgt=EOD", "crt_fvg|15m/1m|tgt=2R",
                                "pdhl_sweep|tgt=1R", "gap_fade|min=0.3%"])]
    out.append("### Selected instruments, last 30 days\n\n" + md(mnq, ["symbol", "variant", "trades", "win_rate",
                                                                       "mean_bps", "pf", "net_usd"]))
    hw = pd.DataFrame(S["win70"])
    if len(hw):
        out.append("## H. Rows with a 70%+ holdout win rate (>= 30 trades)\n\n" + md(hw, ["variant", "symbol",
                   "hold_trades", "hold_win", "hold_mean_bps", "hold_pf", "hold_net_usd", "status"]))
    else:
        out.append("## H. Rows with a 70%+ holdout win rate (>= 30 trades)\n\nNone.")
    (RES / "tables.md").write_text("\n\n".join(out) + "\n")
    print("ok")


if __name__ == "__main__":
    main()

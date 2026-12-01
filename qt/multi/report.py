"""Turn the study output into (1) a ranking by market, (2) the scanner configuration. No re-fitting here."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(os.environ.get("QT_MULTI_ROOT", "data/multi"))
CFG = Path(__file__).resolve().parent / "scanner_config.json"
MARKET = {"GLD": "Gold", "IAU": "Gold", "SLV": "Silver", "GDX": "Gold miners", "GDXJ": "Gold miners",
          "USO": "Oil", "UNG": "Nat gas", "DBA": "Agriculture", "DBC": "Commodities", "CPER": "Copper",
          "PPLT": "Platinum", "PALL": "Palladium", "UUP": "FX (USD)", "FXE": "FX (EUR)", "FXY": "FX (JPY)",
          "FXB": "FX (GBP)", "FXA": "FX (AUD)", "FXC": "FX (CAD)", "SPY": "S&P 500", "QQQ": "Nasdaq 100",
          "IWM": "Russell 2000", "TLT": "Treasuries", "BTCUSD": "Crypto", "ETHUSD": "Crypto", "SOLUSD": "Crypto"}
DESCRIBE = {
    "orb": "price closed outside the opening range; enter on the next bar",
    "vwap_pullback": "trend up/down, price pulled back to session VWAP and turned",
    "ema_pullback": "fast EMA above/below slow EMA, pullback to the fast EMA held",
    "bb_rsi": "close outside the Bollinger band with RSI extreme; target the middle band",
    "liquidity_sweep": "wick swept the prior range extreme and closed back inside",
    "fair_value_gap": "price retraced into a fresh fair value gap in the trend direction",
    "bos_retest": "break of structure, retest of the broken level held",
    "volume_breakout": "close beyond the recent range on 2-3x average volume",
    "asia_range_break": "London-session breakout of the Asian (00-08 UTC) range",
    "trend_sma": "close above the moving average (trend following)",
    "donchian": "close beyond the Donchian channel (Turtle-style breakout)",
    "rsi2": "RSI(2) deeply oversold (Connors pullback)",
    "ibs": "close near the day's low (internal bar strength), next-day reversion",
}


def main(outdir: str):
    judged = json.load(open(ROOT / "results" / "judged.json"))
    allr = pd.read_parquet(ROOT / "results" / "all.parquet")
    rows = []
    for j in judged:
        d, t = j["dev"], j["test"]
        rows.append(dict(market=MARKET.get(j["sym"], j["sym"]), sym=j["sym"], kind=j["kind"], tf=j["tf"],
                         strat=j["strat"], params=j["params"], dev_n=d["n"], dev_bps=d["mean_bps"], dev_pf=d["pf"],
                         test_n=t["n"], test_bps=t["mean_bps"], test_pf=t["pf"], test_win=t["win"], test_p=t["p"],
                         test_total=t["total"], test_maxdd=t["maxdd"], test_per_day=t["per_day"],
                         stress_bps=j["stress_bps"], buyhold=j["test_buyhold"], buyhold_dd=j["test_buyhold_dd"],
                         passed=j["passed"], N=j["bonferroni_N"]))
    R = pd.DataFrame(rows).sort_values("test_bps", ascending=False)
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    R.to_csv(out / "ranking.csv", index=False)
    # scanner config: every passed candidate + the best 'watch' candidate per instrument (DEV and TEST both > 0)
    cfg = []
    keep = R[R.passed | ((R.dev_bps > 0) & (R.test_bps > 0) & (R.test_n >= 15))]
    keep = pd.concat([keep[keep.passed], keep[~keep.passed].groupby(["sym", "kind"]).head(1)]).drop_duplicates(
        ["sym", "tf", "strat"])
    for _, r in keep.iterrows():
        cfg.append(dict(sym=r.sym, strat=r.strat, tf=r.tf, params=json.loads(r.params),
                        status="validated" if r.passed else "watch", describe=DESCRIBE[r.strat],
                        record=dict(window="TEST " + ("2023-01..2026-11" if r.kind == "daily" else "2025-10..2026-11"),
                                    test_n=int(r.test_n), test_pf=float(r.test_pf), test_win=float(r.test_win),
                                    test_mean_bps=float(r.test_bps), test_maxdd=float(r.test_maxdd),
                                    dev_mean_bps=float(r.dev_bps), passed=bool(r.passed))))
    CFG.write_text(json.dumps(cfg, indent=1))
    # summary counts
    summ = dict(variants_tested=int(len(allr)), candidates=int(len(R)), passed=int(R.passed.sum()),
                intraday_candidates=int((R.kind == "intraday").sum()),
                intraday_test_positive=int(((R.kind == "intraday") & (R.test_bps > 0)).sum()),
                daily_candidates=int((R.kind == "daily").sum()),
                daily_test_positive=int(((R.kind == "daily") & (R.test_bps > 0)).sum()),
                scanner_entries=len(cfg))
    json.dump(summ, open(out / "summary.json", "w"), indent=1)
    print(json.dumps(summ, indent=1))
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30); pd.set_option("display.max_rows", 200)
    cols = ["sym", "kind", "tf", "strat", "dev_n", "dev_bps", "test_n", "test_bps", "test_pf", "test_win", "test_p",
            "test_total", "test_maxdd", "stress_bps", "buyhold", "passed"]
    print(R[cols].round(3).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/multi/results")

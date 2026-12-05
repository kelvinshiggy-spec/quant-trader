"""Eligible daily universe + point-in-time intraday subset (top 2017 dollar volume) -> meta/selection.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from . import panel as pn


def main(root: Path, n_stocks: int = 100, n_etfs: int = 40):
    eq = pn.equity_daily(root)
    info = eq["info"]
    (root / "meta" / "daily_info.json").write_text(json.dumps(info, default=float))
    pd.DataFrame(eq["excl"]).to_csv(root / "meta" / "exclusions_daily_equity.csv", index=False)
    raw = pd.concat([pd.read_parquet(p, columns=["symbol", "t", "close", "volume"])
                     for p in sorted((root / "daily_raw").glob("batch_*.parquet"))])
    y = raw[(raw["t"] >= "2017-01-01") & (raw["t"] < "2018-01-01")]
    dv = (y["close"] * y["volume"]).groupby(y["symbol"]).median()
    days = y.groupby("symbol").size()
    dv = dv[days >= 240]
    dv = dv[dv.index.isin(list(info))]          # eligible, de-duplicated instruments only
    cands = {c["symbol"]: c for c in json.loads((root / "meta" / "universe_candidates.json").read_text())}
    typ = pd.Series({s: cands.get(s, {}).get("asset_type", "stock") for s in dv.index})
    stocks = dv[typ == "stock"].sort_values(ascending=False).head(n_stocks).index.tolist()
    etfs = dv[typ == "etf"].sort_values(ascending=False).head(n_etfs).index.tolist()
    crypto = [c["symbol"] for c in cands.values() if c.get("asset_class") == "crypto"]
    sel = {"daily_eligible": sorted(info), "intraday": stocks + etfs, "crypto": crypto,
           "intraday_rule": f"top {n_stocks} stocks + top {n_etfs} ETFs by median 2017 dollar volume (>= 240 sessions in 2017)"}
    (root / "meta" / "selection.json").write_text(json.dumps(sel, indent=0))
    (root / "meta" / "intraday_symbols.txt").write_text("\n".join(sel["intraday"]))
    # 5-minute technical subset (feasibility amendment): top 40 stocks + top 20 ETFs of the same 2017 ranking
    sel["intraday_5min"] = stocks[:40] + etfs[:20]
    (root / "meta" / "intraday_5min_symbols.txt").write_text("\n".join(sel["intraday_5min"]))
    (root / "meta" / "selection.json").write_text(json.dumps(sel, indent=0))
    print(len(info), "eligible daily;", len(eq["excl"]), "excluded;", "intraday:", sel["intraday"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))

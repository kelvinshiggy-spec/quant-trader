"""Command line for the chart-intelligence engine.

  python -m qt.chartintel analyze SPY                      # snapshot from free Alpaca bars (needs ALPACA_* keys)
  python -m qt.chartintel analyze MNQ --source ibkr        # raw OHLCV from IBKR (IB Gateway paper, port 4002)
  python -m qt.chartintel analyze SPY --image chart.png    # + optional local vision model (config vision.backend)
  python -m qt.chartintel evaluate SPY --side buy --stop 590.5 [--strategy B_orb]
  python -m qt.chartintel validate --cache data/cache      # full validation (see PROTOCOL.md)
  python -m qt.chartintel report                           # rebuild REPORT.md / report.html from results/
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

import pandas as pd


def _bars(symbol: str, source: str, days: int):
    from .data import AlpacaSource, IBKRSource, rth
    if source == "ibkr":
        from ..ibkr.adapter import IBKRAdapter
        ad = IBKRAdapter(host=os.environ.get("IBKR_HOST", "127.0.0.1"), port=int(os.environ.get("IBKR_PORT", "4002")),
                         client_id=int(os.environ.get("IBKR_DATA_CLIENT_ID", "27")), account=os.environ.get("IBKR_ACCOUNT", ""))
        src = IBKRSource(ad)
        b = src.bars(symbol, "5m", days)
        d = src.bars(symbol, "1d", 400)
        ad.close()
    else:
        from ..data.historical import HistoricalData
        hd = HistoricalData(os.environ["ALPACA_PAPER_API_KEY"], os.environ["ALPACA_PAPER_API_SECRET"],
                            cache_dir=os.environ.get("QT_CACHE", "data/cache"), feed=os.environ.get("QT_FEED", "iex"))
        src = AlpacaSource(hd)
        end = dt.date.today()
        b = src.bars(symbol, "5m", end - dt.timedelta(days=days), end)
        d = src.bars(symbol, "1d", end - dt.timedelta(days=600), end)
    if b.empty:
        sys.exit(f"no bars returned for {symbol} from {source} (nothing is guessed)")
    r = rth(b, 5)
    now = pd.Timestamp.now(tz="UTC")
    r = r[r.index + pd.Timedelta(minutes=5) <= now]          # closed bars only
    return r, d


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m qt.chartintel")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("analyze")
    a1.add_argument("symbol")
    a1.add_argument("--source", choices=["alpaca", "ibkr"], default="alpaca")
    a1.add_argument("--days", type=int, default=30)
    a1.add_argument("--image")
    a2 = sub.add_parser("evaluate")
    a2.add_argument("symbol")
    a2.add_argument("--source", choices=["alpaca", "ibkr"], default="alpaca")
    a2.add_argument("--side", choices=["buy", "sell"], required=True)
    a2.add_argument("--stop", type=float, required=True)
    a2.add_argument("--target", type=float)
    a2.add_argument("--strategy", default="manual")
    a2.add_argument("--days", type=int, default=30)
    sub.add_parser("validate", add_help=False)
    sub.add_parser("report")
    args, rest = ap.parse_known_args(argv)
    if args.cmd == "validate":
        from .validate import main as vmain
        return vmain(rest)
    if args.cmd == "report":
        from .report import build
        print(build())
        return
    from .analyzer import ChartAnalyzer
    from .master import load_config
    cfg = load_config()
    bars, daily = _bars(args.symbol, args.source, args.days)
    an = ChartAnalyzer()
    if args.cmd == "analyze":
        snap = an.snapshot(args.symbol, bars, daily)
        if args.image:
            from .vision import VisionAnalyzer
            f = an.frame(args.symbol, bars, daily)
            v = VisionAnalyzer(cfg.vision).read(open(args.image, "rb").read(), f.iloc[-1] if len(f) else None)
            snap["vision"] = v.__dict__
        print(json.dumps(snap, indent=1, default=str))
    else:
        from .calibration import Calibrator
        from .evaluator import Candidate
        from .live import ChartIntelHook
        cal = ChartIntelHook(cfg=cfg).cal if cfg.calibration_file else Calibrator()
        side = 1 if args.side == "buy" else -1
        cand = Candidate(args.symbol, args.strategy, side, float(bars["close"].iloc[-1]), args.stop, args.target,
                         str(bars.index[-1]))
        rec = an.evaluate(args.symbol, bars, cand, daily, cfg.threshold, cal)
        print(json.dumps(rec.to_dict() if rec else {"action": "NO_TRADE", "reason": "insufficient data"}, indent=1))


if __name__ == "__main__":
    main()

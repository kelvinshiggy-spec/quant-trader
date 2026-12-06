"""Run every frozen variant on every downloaded instrument (resumable: one trade file per instrument).

  python -m qt.weekend.run [--workers 3]
"""
from __future__ import annotations
import glob, os, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd

from qt.weekend.replay import run_instrument

BARS = Path("data-local/weekend/bars")
OUT = Path("data-local/weekend/trades")
IDX = {"QQQ", "SPY", "IWM", "DIA"}
ETF = {"GLD", "SLV", "TLT", "USO", "XLK", "XLF", "XLE", "SMH", "UUP", "FXE", "FXY", "UNG", "DBA", "GDX", "EEM", "EFA",
       "FXI", "EWJ", "EWZ", "XLV", "XLY", "XLP", "XLU", "XLI", "KRE", "XBI"}
FUT_IDX = {"MNQ", "NQ", "MES", "ES", "RTY", "YM"}
METAL = {"GC", "MGC", "SI"}
ENERGY = {"CL", "MCL", "NG"}


def classify(source, sym):
    s = sym.replace("_F", "")
    if source == "alpaca":
        return ("us", "etf_index") if s in IDX else (("us", "etf") if s in ETF else ("us", "stock"))
    if source == "crypto":
        return "crypto", "crypto"
    # yahoo
    if sym.endswith("_F"):
        if s in FUT_IDX:
            return "us", "fut_index"
        if s in METAL:
            return "metal", "fut_other"
        if s in ENERGY:
            return "energy", "fut_other"
        if s in ("ZN", "ZB"):
            return "us", "fut_other"
        return "fx", "fut_other"
    if sym.endswith("_X"):
        return "fx", "fx"
    if "-USD" in sym:
        return "crypto", "crypto"
    return "us", "etf_index"     # indices (reference, not tradable)


def jobs():
    J = []
    for src in ("alpaca", "crypto"):
        for d in sorted((BARS / src).glob("*")):
            if (d / "1m_2026.parquet").exists():      # download of this symbol finished
                J.append((src, d.name, sorted(d.glob("1m_*.parquet"))))
    for d in sorted((BARS / "yahoo").glob("*")):
        f = d / "1m_all.parquet"
        if f.exists():
            J.append(("yahoo", d.name, [f]))
    return J


def one(job):
    src, sym, files = job
    out = OUT / f"{src}__{sym}.parquet"
    if out.exists():
        return out, "cached"
    if not files:
        return None, "nofiles"
    t0 = time.time()
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).dropna(subset=["o", "h", "l", "c"])
    df["v"] = df["v"].fillna(0)
    df = df.drop_duplicates("t").sort_values("t").reset_index(drop=True)
    sess, cost = classify(src, sym)
    T = run_instrument(sym, df, sess, cost)
    if len(T):
        T["source"], T["cost_key"], T["session"] = src, cost, sess
    OUT.mkdir(parents=True, exist_ok=True)
    T.to_parquet(out)
    return out, f"{len(T)} trades in {time.time() - t0:.0f}s"


if __name__ == "__main__":
    w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 3
    J = jobs()
    with ProcessPoolExecutor(w) as ex:
        for j, (o, msg) in zip(J, ex.map(one, J)):
            print(j[0], j[1], msg, flush=True)

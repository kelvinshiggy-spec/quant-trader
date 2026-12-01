"""Universal real-time signal scanner (gold/silver/oil/miners/currency ETFs, crypto) for manual or automated use.

Every cycle it pulls fresh Alpaca bars, runs each configured strategy on the last COMPLETED bar and emits:
instrument, action (BUY / SHORT / EXIT / HOLD / WAIT), entry, stop, take-profit levels, risk:reward, strategy,
timeframe, the strategy's historical out-of-sample record, timestamp, expiry and the reason.

Strategies and their records come from qt/multi/scanner_config.json, written by `python -m qt.multi.report`
from the pre-registered study (qt/multi/study.py). Each entry is 'validated' (passed out-of-sample) or
'watch' (did not pass). Only 'validated' signals are pushed to the phone unless SCANNER_NOTIFY_ALL=true.

Phone notifications: ntfy (free, no account; set NTFY_TOPIC to a long random name and subscribe to it in the
ntfy iPhone app) and/or the existing Telegram settings (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID).
The scanner never places orders. Output: data/multi/signals.json (served at /api/signals).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from qt.multi import study as S

log = logging.getLogger("multi.scanner")
ROOT = Path(os.environ.get("QT_MULTI_ROOT", "data/multi"))
CONFIG = Path(__file__).resolve().parent / "scanner_config.json"  # shipped with the code
OUT = ROOT / "signals.json"
CRYPTO_SYM = {"BTCUSD": "BTC/USD", "ETHUSD": "ETH/USD", "SOLUSD": "SOL/USD"}


def _fetch(sym: str, tf: str, days: int) -> pd.DataFrame:
    from qt.multi import fetch as F
    end = dt.datetime.now(dt.timezone.utc)
    start = (end - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end_s = end.strftime("%Y-%m-%dT%H:%M:%SZ")
    if sym in CRYPTO_SYM:
        df = F.crypto(CRYPTO_SYM[sym], tf, start, end_s)
    else:
        # free plan: SIP is delayed 15 min, so live stock/ETF bars come from IEX (prices match; volume is IEX-only)
        df = F.stock(sym, tf, start, end_s, "all" if tf == "1Day" else "split", feed="iex")
    return df.drop(columns="symbol").set_index("t").sort_index()


def _frame(sym: str, tfmin: int | None, cache: dict) -> pd.DataFrame:
    """Build the same frame the study used, from live bars; drops the still-forming bar."""
    if tfmin is None:
        key = (sym, "1Day")
        if key not in cache:
            cache[key] = _fetch(sym, "1Day", 420)
        df = cache[key].copy()
        if sym not in CRYPTO_SYM:  # today's daily bar is incomplete until the close
            et_now = pd.Timestamp.now(tz="America/New_York")
            last = df.index[-1].tz_convert("America/New_York").normalize() if len(df) else None
            if last is not None and last == et_now.normalize() and et_now.hour < 16:
                df = df.iloc[:-1]
        else:
            df = df[df.index < pd.Timestamp.now(tz="UTC").normalize()]
        df["day"] = df.index.normalize(); df["flat"] = 0
        return df
    key = (sym, "1Min")
    if key not in cache:
        cache[key] = _fetch(sym, "1Min", 4 if sym in CRYPTO_SYM else 6)
    raw = cache[key]
    df = S.resample_frame(raw, sym, tfmin)
    now = pd.Timestamp.now(tz="UTC")
    return df[df.index + pd.Timedelta(minutes=tfmin) <= now]


def _signal(entry: dict, df: pd.DataFrame, now: pd.Timestamp) -> dict | None:
    sym, strat = entry["sym"], entry["strat"]
    p = entry["params"]
    fn = S.ALL_FUNCS[strat]
    res = fn(df, p, sym in S.CRYPTO)
    d, st, tg = (np.asarray(x) for x in res[:3])
    keep = np.asarray(res[3]) if len(res) > 3 else None
    if len(d) < 2:
        return None
    i = len(d) - 1
    last_close = float(df.c.iloc[-1])
    bar_t = df.index[-1]
    tfmin = p.get("tf")
    expiry = bar_t + (pd.Timedelta(minutes=2 * tfmin) if tfmin else pd.Timedelta(days=1, hours=16))  # daily: through the next session close
    action, reason = "WAIT", "no setup on the last completed bar"
    stop = target = None
    if keep is not None and d[i] != 0 and d[i - 1] == d[i]:
        action = "HOLD"
        reason = "already in this trend since an earlier bar: hold existing position, no new entry"
    elif d[i] != 0 and np.isfinite(st[i]):
        action = "BUY" if d[i] == 1 else "SHORT"
        stop = float(st[i]); target = float(tg[i]) if tg[i] and np.isfinite(tg[i]) and tg[i] > 0 else None
        reason = entry["describe"]
    elif keep is not None and d[i - 1] == 1 and keep[i] not in (1, 2):
        action, reason = "EXIT", "trend condition ended on the last completed bar (exit longs)"
    elif keep is not None and d[i - 1] == -1 and keep[i] not in (-1, 2):
        action, reason = "EXIT", "trend condition ended on the last completed bar (cover shorts)"
    risk = abs(last_close - stop) if stop else None
    rr = (abs(target - last_close) / risk) if (target and risk) else None
    tps = []
    if risk and action in ("BUY", "SHORT"):
        sgn = 1 if action == "BUY" else -1
        tps = [round(last_close + sgn * k * risk, 4) for k in (1, 2)]
        if target:
            tps = sorted({*tps, round(target, 4)}, reverse=(sgn == -1))
    rec = entry["record"]
    exp_bps = rec["test_mean_bps"] if action in ("BUY", "SHORT") else 0.0
    return dict(instrument=CRYPTO_SYM.get(sym, sym), action=action, entry=round(last_close, 4),
                stop_loss=round(stop, 4) if stop else None, take_profit=tps, risk_reward=round(rr, 2) if rr else None,
                strategy=strat, timeframe=entry["tf"], status=entry["status"], params=p,
                historical=rec, expected_net_bps=round(exp_bps, 1),
                risk_pct=round(100 * risk / last_close, 3) if risk else None,
                signal_time=bar_t.isoformat(), expires=expiry.isoformat(), generated=now.isoformat(),
                reason=reason, cost_assumed_bps_per_side=S.cost_bps(sym))


def scan(cfg: list[dict]) -> list[dict]:
    cache: dict = {}
    now = pd.Timestamp.now(tz="UTC")
    out = []
    for e in cfg:
        try:
            tfmin = e["params"].get("tf")
            df = _frame(e["sym"], tfmin, cache)
            if len(df) < 60:
                continue
            sig = _signal(e, df, now)
            if sig:
                out.append(sig)
        except Exception as ex:  # one bad instrument must not stop the scan
            log.warning("scan %s %s failed: %s", e.get("sym"), e.get("strat"), ex)
    rank = {"BUY": 0, "SHORT": 0, "SELL": 0, "EXIT": 1, "HOLD": 2, "WAIT": 3}
    out.sort(key=lambda s: (rank[s["action"]], s["status"] != "validated", -s["expected_net_bps"],
                            s["risk_pct"] or 99))
    return out


def notify(sig: dict) -> None:
    text = (f"{sig['action']} {sig['instrument']} @ {sig['entry']} | SL {sig['stop_loss']} | TP {sig['take_profit']}"
            f" | R:R {sig['risk_reward']} | {sig['strategy']} {sig['timeframe']} | {sig['status']}"
            f" | OOS {sig['historical']['test_n']} trades PF {sig['historical']['test_pf']:.2f}"
            f" | expires {sig['expires'][:16]}Z | {sig['reason']}")
    title = f"{sig['action']} {sig['instrument']}" + ("" if sig["status"] == "validated" else " (UNVALIDATED)")
    _push(title, text, "high" if sig["status"] == "validated" else "default")


def _push(title: str, text: str, priority: str = "default") -> None:
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    try:
        import httpx
        if topic:
            httpx.post(f"https://ntfy.sh/{topic}", content=text.encode(),
                       headers={"Title": title, "Priority": priority, "Tags": "chart_with_upwards_trend"}, timeout=10)
        tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
        if tok and chat:
            httpx.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": f"{title}: {text}"},
                       timeout=10)
    except Exception as ex:
        log.warning("notify failed: %s", ex)


def main():  # pragma: no cover - service entry point
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    every = int(os.environ.get("SCANNER_INTERVAL_S", "60"))
    notify_all = os.environ.get("SCANNER_NOTIFY_ALL", "false").lower() == "true"
    sent: dict[str, float] = {}
    ROOT.mkdir(parents=True, exist_ok=True)
    try:  # one hello per (re)start so the owner can confirm the phone pipe works
        cfg0 = json.loads(CONFIG.read_text()) if CONFIG.exists() else []
        nval = sum(e["status"] == "validated" for e in cfg0)
        _push("Scanner online", f"Watching {len(cfg0)} strategy/instrument pairs, {nval} validated. "
              + ("Only validated signals are pushed." if not notify_all else "ALL signals are pushed (unvalidated ones are labelled)."))
    except Exception as ex:
        log.warning("hello failed: %s", ex)
    while True:
        t0 = time.time()
        try:
            cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else []
            sigs = scan(cfg)
            tmp = OUT.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(generated=pd.Timestamp.now(tz="UTC").isoformat(), signals=sigs),
                                      default=float))
            tmp.replace(OUT)
            for s in sigs:
                if s["action"] not in ("BUY", "SHORT", "SELL", "EXIT"):
                    continue
                if s["status"] != "validated" and not notify_all:
                    continue
                key = f"{s['instrument']}|{s['strategy']}|{s['timeframe']}|{s['action']}|{s['signal_time']}"
                if key in sent:
                    continue
                sent[key] = time.time()
                notify(s)
            (ROOT / "scanner_heartbeat").write_text(str(time.time()))
        except Exception as ex:
            log.exception("scan cycle failed: %s", ex)
        for k in [k for k, v in sent.items() if time.time() - v > 3 * 86400]:
            sent.pop(k)
        time.sleep(max(5, every - (time.time() - t0)))


if __name__ == "__main__":
    main()

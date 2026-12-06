"""Real-MNQ data and backtest (Kelvin's item 2: "backtest using actual MNQ data instead of QQQ proxies").

Two steps, because free MNQ minute history is only reachable from Kelvin's Mac (the cloud has no route to Yahoo or
TopstepX and Databento/paid data are out of budget):

  1. python -m qt.topstep mnq-history      (on the Mac)  -> data-local/topstep/mnq_1m_<source>.csv.gz + report json
     sources, each tried and reported, none required:
       topstep  TopstepX History/retrieveBars per quarterly MNQ contract (Topstep-authorized; how far back the API
                serves expired contracts is unknown until tried: the report records it)
       yahoo    MNQ=F continuous: 1-minute for the last ~30 days, 5-minute for the last ~60 days (Yahoo's limits)
       ibkr     IB Gateway paper (port 4002), MNQ 1-minute per quarterly contract incl. expired ones, if the paper
                account's data permissions allow it
  2. python -m qt.topstep real-backtest [file]   (Mac or cloud) -> data-local/topstep/realmnq_*.json/csv
     The FROZEN champion (qt/master/champion.trade_log, unchanged) run on MNQ's OWN 1-minute bars: signals, stops,
     targets and fills all from MNQ, $2 per point, $1.24 round-trip fees, half a tick of spread per side, a full tick
     on stop fills (same cost model as the proxy). Then the Topstep 50K evaluation + funded simulators on those trades,
     for the pre-registered configurations in qt/topstep/config/preregistration.json, compared with the QQQ-proxy
     trades on the same sessions. Nothing here selects or tunes anything.

Bars from different sources are never mixed in one run; contract rolls are handled by using, for each session, the
contract with the most volume that day (TopstepX/IBKR) or Yahoo's continuous series."""
from __future__ import annotations

import datetime as dt
import gzip
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("data-local/topstep")
ET = "America/New_York"
PT_USD, COMM, HS_PT, TICK_PT = 2.0, 1.24, 0.125, 0.25
MONTHS = "HMUZ"
PREREG = Path(__file__).resolve().parent / "config" / "preregistration.json"


# --------------------------------------------------------------------------------------------- 1. download (Mac)
def _third_friday(y, m):
    d = dt.date(y, m, 15)
    return d + dt.timedelta(days=(4 - d.weekday()) % 7)


def quarters_back(n, today=None):
    """[(code like 'Z26', first_day, last_day)] of the front quarterly MNQ contract, newest first (roll 8 days before
    expiry, as the IBKR/Topstep adapters do)."""
    today = today or dt.date.today()
    out = []
    y, q = today.year, (today.month - 1) // 3
    exp = [(yy, mm) for yy in range(y - 12, y + 2) for mm in (3, 6, 9, 12)]
    rolls = [(yy, mm, _third_friday(yy, mm) - dt.timedelta(days=8)) for yy, mm in exp]
    for i in range(1, len(rolls)):
        yy, mm, r = rolls[i]
        prev = rolls[i - 1][2]
        if prev <= today:
            out.append((f"{MONTHS[mm // 3 - 1]}{yy % 100:02d}", prev, min(r, today)))
    return list(reversed(out))[:n]


def fetch_topstep(max_quarters=40, log=print):
    from .__main__ import broker
    b = broker()
    b.connect()
    frames, rep, empty = [], [], 0
    for code, lo, hi in quarters_back(max_quarters):
        cid = f"CON.F.US.MNQ.{code}"
        got = []
        t = dt.datetime.combine(lo, dt.time(), dt.timezone.utc)
        end = dt.datetime.combine(hi + dt.timedelta(days=1), dt.time(), dt.timezone.utc)
        err = None
        while t < end:
            h = min(t + dt.timedelta(days=12), end)
            try:
                j = b._post("History/retrieveBars", {"contractId": cid, "live": False,
                                                     "startTime": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                     "endTime": h.strftime("%Y-%m-%dT%H:%M:%SZ"), "unit": 2,
                                                     "unitNumber": 1, "limit": 20000, "includePartialBar": False})
                got += j.get("bars") or []
            except Exception as ex:          # noqa: BLE001 - recorded, next window
                err = str(ex)[:200]
            t = h
        rep.append(dict(contract=cid, window=[str(lo), str(hi)], bars=len(got), error=err))
        log(f"topstep {cid} {lo}..{hi}: {len(got)} bars {err or ''}")
        if got:
            B = pd.DataFrame(got)[["t", "o", "h", "l", "c", "v"]]
            B["contract"] = code
            frames.append(B)
            empty = 0
        else:
            empty += 1
            if empty >= 2:
                break
    return (pd.concat(frames) if frames else pd.DataFrame()), rep


def _yahoo(symbol, interval, start, end):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}"
           f"&period1={int(start.timestamp())}&period2={int(end.timestamp())}&includePrePost=true")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.loads(r.read())
    res = j["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    return pd.DataFrame(dict(t=pd.to_datetime(res["timestamp"], unit="s", utc=True), o=q["open"], h=q["high"],
                             l=q["low"], c=q["close"], v=q["volume"])).dropna(subset=["o", "h", "l", "c"])


def fetch_yahoo(log=print):
    now = dt.datetime.now(dt.timezone.utc)
    out, rep = {}, []
    for interval, days, step in (("1m", 29, 7), ("5m", 59, 59)):
        fr = []
        t = now - dt.timedelta(days=days)
        while t < now:
            h = min(t + dt.timedelta(days=step), now)
            try:
                fr.append(_yahoo("MNQ=F", interval, t, h))
            except Exception as ex:          # noqa: BLE001
                rep.append(dict(interval=interval, window=[t.isoformat(), h.isoformat()], error=str(ex)[:200]))
            t = h
        B = pd.concat(fr).drop_duplicates("t").sort_values("t") if fr else pd.DataFrame()
        B["contract"] = "MNQ=F"
        out[interval] = B
        rep.append(dict(interval=interval, bars=len(B), first=str(B["t"].min()) if len(B) else None))
        log(f"yahoo MNQ=F {interval}: {len(B)} bars")
    return out, rep


def fetch_ibkr(max_quarters=12, log=print):
    from ib_async import IB, Future, util
    ib = IB()
    ib.connect("127.0.0.1", 4002, clientId=53, readonly=True)
    frames, rep = [], []
    try:
        for code, lo, hi in quarters_back(max_quarters):
            yy = 2000 + int(code[1:])
            mm = (MONTHS.index(code[0]) + 1) * 3
            c = Future("MNQ", f"{yy}{mm:02d}", "CME", includeExpired=True)
            try:
                c = ib.qualifyContracts(c)[0]
            except Exception as ex:          # noqa: BLE001
                rep.append(dict(contract=code, error=f"qualify: {ex}"[:200])); continue
            got, end = [], dt.datetime.combine(hi + dt.timedelta(days=1), dt.time(), dt.timezone.utc)
            while end.date() > lo:
                b = ib.reqHistoricalData(c, endDateTime=end.strftime("%Y%m%d-%H:%M:%S"), durationStr="5 D",
                                         barSizeSetting="1 min", whatToShow="TRADES", useRTH=False, formatDate=2)
                if not b:
                    break
                df = util.df(b)
                got.append(df)
                end = pd.Timestamp(df["date"].min()).to_pydatetime() - dt.timedelta(seconds=1)
            n = sum(len(g) for g in got)
            rep.append(dict(contract=code, bars=n))
            log(f"ibkr MNQ {code}: {n} bars")
            if got:
                D = pd.concat(got)
                frames.append(pd.DataFrame(dict(t=pd.to_datetime(D["date"], utc=True), o=D["open"], h=D["high"],
                                                l=D["low"], c=D["close"], v=D["volume"], contract=code)))
            elif len(rep) >= 2 and all(not r.get("bars") for r in rep[-2:]):
                break
    finally:
        ib.disconnect()
    return (pd.concat(frames) if frames else pd.DataFrame()), rep


def history(argv=None):
    a = argv or []
    srcs = a or ["topstep", "yahoo", "ibkr"]
    ROOT.mkdir(parents=True, exist_ok=True)
    report = dict(at=dt.datetime.now(dt.timezone.utc).isoformat(), sources={})
    for s in srcs:
        try:
            if s == "topstep":
                B, rep = fetch_topstep()
                files = {"1m": B}
            elif s == "yahoo":
                files, rep = fetch_yahoo()
            elif s == "ibkr":
                B, rep = fetch_ibkr()
                files = {"1m": B}
            else:
                continue
            saved = {}
            for k, B in files.items():
                if len(B):
                    p = ROOT / f"mnq_{k}_{s}.csv.gz"
                    B.to_csv(p, index=False, compression="gzip")
                    t = pd.to_datetime(B["t"], utc=True)
                    saved[k] = dict(file=str(p), bars=len(B), first=str(t.min()), last=str(t.max()))
            report["sources"][s] = dict(ok=bool(saved), saved=saved, detail=rep)
        except Exception as ex:          # noqa: BLE001 - one source failing must not stop the others
            report["sources"][s] = dict(ok=False, error=f"{type(ex).__name__}: {ex}"[:300])
        print(s, json.dumps(report["sources"][s].get("saved") or report["sources"][s].get("error"), default=str))
    (ROOT / "mnq_history_report.json").write_text(json.dumps(report, indent=1, default=str))
    print(f"report: {ROOT / 'mnq_history_report.json'}")


# --------------------------------------------------------------------------------------------- 2. backtest
def load_bars(path) -> pd.DataFrame:
    B = pd.read_csv(path)
    B["t"] = pd.to_datetime(B["t"], utc=True)
    if "contract" in B and B["contract"].nunique() > 1:
        et = B["t"].dt.tz_convert(ET).dt.date
        vol = B.assign(d=et).groupby(["d", "contract"])["v"].sum().reset_index()
        best = vol.sort_values("v").groupby("d").tail(1).set_index("d")["contract"]
        B = B[B["contract"].to_numpy() == best.reindex(et).to_numpy()]
    return B.drop_duplicates("t").sort_values("t").reset_index(drop=True)


def session_matrix(B: pd.DataFrame, bar_min: int = 1) -> dict:
    """RTH 09:30-16:00 ET minute matrix in the layout qt.master.champion.trade_log expects. 5-minute bars are
    repeated over their 5 minutes: checks read bar closes (HH:29/HH:59) and fills take the next bar's open, so the
    30-minute decisions match a 1-minute replay; stops/targets and VWAP are resolved at 5-minute granularity."""
    et = B["t"].dt.tz_convert(ET)
    b = B.assign(date=et.dt.date, m=et.dt.hour * 60 + et.dt.minute - 570)
    b = b[(b["m"] >= 0) & (b["m"] < 390)]
    days = sorted(b["date"].unique())
    n = len(days)
    pos = {d: i for i, d in enumerate(days)}
    M = {k: np.full((n, 390), np.nan) for k in ("o", "h", "l", "c", "v")}
    have = np.zeros((n, 390), bool)
    di = b["date"].map(pos).to_numpy()
    for j in range(bar_min):            # a 5-minute bar is spread over its minutes (o, h, l, c repeated)
        mm = b["m"].to_numpy() + j
        ok = mm < 390
        r, cc = di[ok], mm[ok]
        for k in ("o", "h", "l", "c"):
            M[k][r, cc] = b[k].to_numpy()[ok]
        M["v"][r, cc] = b["v"].to_numpy()[ok] / bar_min
        have[r, cc] = True
    full = have.sum(1) >= 385
    c = pd.DataFrame(M["c"]).ffill(axis=1).bfill(axis=1).to_numpy()
    o = np.where(np.isnan(M["o"]), c, M["o"])
    h = np.where(np.isnan(M["h"]), np.maximum(o, c), M["h"])
    l = np.where(np.isnan(M["l"]), np.minimum(o, c), M["l"])
    v = np.nan_to_num(M["v"])
    tp = (h + l + c) / 3
    L = 14
    sig = np.full((n, 390), np.nan)
    mv = np.abs(c / o[:, :1] - 1)
    for i in range(L, n):
        sig[i] = mv[i - L:i].mean(0)
    prev = np.r_[np.nan, c[:-1, 389]]
    ok = full & (np.arange(n) >= L) & np.r_[False, full[:-1]]
    return dict(days=days, o=o, h=h, l=l, c=c, v=v, tp=tp, sig=sig, prev_close=prev, ok=ok)


def champion_trades(D) -> pd.DataFrame:
    from ..master.champion import CHAMPION, trade_log      # FROZEN code, unchanged
    T = trade_log(D, CHAMPION, hs=HS_PT, tick=TICK_PT)
    if T.empty:
        return T
    T["usd"] = T["pnl"] * PT_USD - COMM
    T["mae_usd"] = np.minimum(T["mae"], 0) * PT_USD - COMM
    T["risk_usd"] = CHAMPION["stop_k"] * T["sigma"] * T["entry"] * PT_USD + COMM
    return T


def topstep_sims(T: pd.DataFrame, days) -> dict:
    """Evaluation + funded results for the pre-registered configurations on the real-MNQ trades."""
    from . import sim
    from .adaptive import BASE_FUND, FUND_CAP, FUND_CUSHION
    from .study import PLAN
    pre = json.loads(PREREG.read_text())
    X = pd.DataFrame(dict(date=T["date"], pnl=T["usd"], mae=T["mae_usd"], risk=T["risk_usd"], entry_min=T["entry_m"]))
    H = sim.prepare(X, list(days))
    N = len(H["dates"])
    out = {}
    for name, cfg in pre["configurations"].items():
        pe = sim.policy(**cfg["eval"])
        pf = sim.policy(**BASE_FUND)
        R, Fr = [], []
        pay = np.zeros(260)
        for s in range(N):
            st, u, _, _ = sim.eval_run(pe, s, 260, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["target"], PLAN["mdd"],
                                       PLAN["cons"], PLAN["min_days"], H["ncap"])
            if st == 2:
                continue                       # not resolved within the data: not counted
            R.append((st, u))
        for s in range(N):
            pay[:] = 0
            b, _ = sim.funded_run(pf, s, 260, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["mdd"], 0, FUND_CAP,
                                  FUND_CUSHION, pay, H["ncap"])
            if b == -2 and s + 60 >= N:
                continue
            Fr.append((b, float(pay.sum())))
        R = np.array(R) if R else np.zeros((0, 2))
        o = dict(resolved_attempts=len(R), pass_rate=round(float((R[:, 0] == 1).mean()), 3) if len(R) else None,
                 median_days_pass=float(np.median(R[R[:, 0] == 1, 1])) if len(R) and (R[:, 0] == 1).any() else None)
        if Fr:
            b = np.array([x[0] for x in Fr])
            o["funded_starts"] = len(Fr)
            o["funded_breached_within_data"] = round(float((b >= 0).mean()), 3)
        out[name] = o
    return out


def backtest(argv=None):
    a = argv or []
    path = Path(a[0]) if a else None
    if path is None:
        for cand in ("mnq_1m_topstep.csv.gz", "mnq_1m_ibkr.csv.gz", "mnq_1m_yahoo.csv.gz", "mnq_5m_yahoo.csv.gz"):
            if (ROOT / cand).exists():
                path = ROOT / cand
                break
    if path is None or not Path(path).exists():
        print("no MNQ bars: run  python -m qt.topstep mnq-history  first"); return
    bar_min = 5 if "_5m_" in Path(path).name else 1
    B = load_bars(path)
    D = session_matrix(B, bar_min)
    T = champion_trades(D)
    tag = Path(path).name.replace(".csv.gz", "")
    res = dict(source=str(path), bar_min=bar_min, sessions=int(D["ok"].sum()), first=str(D["days"][0]),
               last=str(D["days"][-1]), trades=len(T))
    if len(T):
        d = T.groupby("date")["usd"].sum()
        res.update(total_usd=round(float(T["usd"].sum()), 0), per_trade=round(float(T["usd"].mean()), 1),
                   win_rate=round(float((T["usd"] > 0).mean()), 3),
                   profit_factor=round(float(T.loc[T.usd > 0, "usd"].sum() / -T.loc[T.usd < 0, "usd"].sum()), 2)
                   if (T.usd < 0).any() else None,
                   per_session=round(float(d.sum() / max(int(D["ok"].sum()), 1)), 1),
                   worst_day=round(float(d.min()), 0), best_day=round(float(d.max()), 0))
        # same sessions, QQQ-proxy champion priced at today's value
        P = pd.read_csv(Path(__file__).resolve().parents[2] / "data" / "mb" / "trades_A_noise.csv")
        P["date"] = pd.to_datetime(P["date"]).dt.date
        sess = set(np.array(D["days"])[D["ok"]])
        Pq = P[P["date"].isin(sess)]
        res["proxy_same_sessions"] = dict(trades=len(Pq), total_usd_now=round(float(Pq["usd_now"].sum()), 0),
                                          total_usd_of_day=round(float(Pq["usd"].sum()), 0))
        a1 = T.groupby("date")["side"].first()
        a2 = Pq.groupby("date")["side"].first()
        both = a1.index.intersection(a2.index)
        res["same_first_direction_share"] = round(float((a1[both] == a2[both]).mean()), 3) if len(both) else None
        res["days_traded_real_vs_proxy"] = [int(a1.size), int(a2.size), int(len(both))]
        if res["sessions"] >= 60:
            res["topstep"] = topstep_sims(T, np.array(D["days"])[D["ok"]])
        else:
            res["topstep"] = "too few sessions for evaluation statistics (< 60)"
    ROOT.mkdir(parents=True, exist_ok=True)
    T.to_csv(ROOT / f"realmnq_trades_{tag}.csv", index=False)
    (ROOT / f"realmnq_{tag}.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "backtest"
    (history if cmd == "history" else backtest)(sys.argv[2:])

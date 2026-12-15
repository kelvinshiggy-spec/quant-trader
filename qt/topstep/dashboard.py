"""Local live status page for the Topstep bot (read-only; it never sends orders).

    python -m qt.topstep dashboard          -> http://127.0.0.1:8765  (refreshes every 15 s; Ctrl+C stops the page only)
    python -m qt.topstep dashboard --once   -> writes data-local/topstep/dashboard.html and prints a text summary

It reads only the files the bot writes in data-local/topstep: state_<id>.json (risk state), status_<id>.json (written
by `run` every 15 s: connection, price, position, balance), events.log, topstep/trades.csv, selftest_report.json,
KILL files. Three kinds of numbers are kept apart on the page:
  * REAL-TIME PAPER  = TopstepX Practice fills (simulated money at Topstep, real market data);
  * VIRTUAL COMBINE  = the same Practice trades re-sized by the Combine plan (3 MNQ, taper, day stop) and run through
                       the 50K Combine rules - a shadow, not an account;
  * HISTORICAL       = backtest figures, labelled as such.
Funded-account (XFA) payout status is shown only for accounts whose kind is xfa.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import sys
import time
from pathlib import Path

from .compliance import ComplianceEngine, load_json
from .state import ROOT, AccountState


def bot_config() -> dict:
    from .__main__ import bot_config as bc          # same config (incl. bot_local.json overrides) the bot uses
    return bc()

STALE_STATUS_S = 60          # status file older than this -> bot treated as NOT running
STALE_PRICE_S = 120


def _read(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return None


def _age(ts: str | None, now: dt.datetime) -> float | None:
    if not ts:
        return None
    try:
        t = dt.datetime.fromisoformat(ts)
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
        return (now - t).total_seconds()
    except ValueError:
        return None


def trades(root: Path) -> list[dict]:
    import csv
    f = root / "topstep" / "trades.csv"
    if not f.exists():
        return []
    with open(f) as fh:
        return list(csv.DictReader(fh))


def virtual_combine(T: list[dict], plan: dict, bot: dict) -> dict:
    """Replay forward Practice trades (per-MNQ P&L) through the 50K Combine at the Combine plan's sizing."""
    c = plan["combine"]
    n0 = int(bot.get("contracts", {}).get("combine", 3))
    ds = bot.get("daily_profit_stop_usd")
    dps = float((ds.get("combine") if isinstance(ds, dict) else ds) or 1350)
    taper = (bot.get("near_target_taper") or {}).get("combine") or {"within_usd": 1000, "contracts": 1}
    cut = bot.get("loss_days_size_cut") or {"after_losing_days": 2, "multiplier": 0.5}
    dl = bot.get("daily_loss_cap_usd")
    dll = float((dl.get("combine") if isinstance(dl, dict) else dl) or 950)
    bal, peak = 50000.0, 50000.0
    best, days, consec, status, when = 0.0, 0, 0, "in progress", None
    by_day: dict[str, list] = {}
    for t in T:
        if str(t.get("dry_run")).lower() == "true":
            continue
        q = max(int(float(t.get("qty") or 1)), 1)
        by_day.setdefault(t["day"], []).append((float(t["pnl_usd"]) / q, t.get("exit_time")))
    rows = []
    for d in sorted(by_day):
        if status != "in progress":
            break
        day = 0.0
        for pnl1, when_t in by_day[d]:
            if day >= dps or day <= -dll:
                break
            target = max(c["profit_target"], best / c["consistency_max_best_day_share"])
            n = n0
            if cut.get("after_losing_days") and consec >= int(cut["after_losing_days"]):
                n = max(1, int(n0 * float(cut.get("multiplier", 0.5))))
            if target - (bal + day - 50000) <= float(taper["within_usd"]):
                n = min(n, int(taper["contracts"]))
            day += n * pnl1
            mll = min(peak - c["mll"], 50000.0)
            if bal + day <= mll:
                status, when = "FAILED (MLL)", when_t
                break
        bal += day
        days += 1
        best = max(best, day)
        consec = consec + 1 if day < 0 else 0
        peak = max(peak, bal)
        target = max(c["profit_target"], best / c["consistency_max_best_day_share"])
        rows.append(dict(day=d, pnl=round(day, 2), balance=round(bal, 2)))
        if status == "in progress" and bal - 50000 >= target and days >= c["min_trading_days"]:
            status, when = "PASSED", d
    profit = bal - 50000
    target = max(c["profit_target"], best / c["consistency_max_best_day_share"])
    return dict(status=status, when=when, balance=round(bal, 2), profit=round(profit, 2), target=round(target, 2),
                remaining_to_target=round(target - profit, 2), mll=round(min(peak - c["mll"], 50000.0), 2),
                room_to_mll=round(bal - min(peak - c["mll"], 50000.0), 2), days=days,
                consistency=round(best / profit, 3) if profit > 0 else None, rows=rows[-10:])


def gather(root: Path = ROOT) -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    bot = bot_config()
    e = ComplianceEngine(bot=bot)
    plan = e.plan
    rules = load_json("topstep_rules.json")
    out = dict(now=now.isoformat(timespec="seconds"), accounts=[], alerts=[],
               rules_verified_on=rules.get("verified_on"), kill_all=(root / "KILL").exists())
    active = str(bot.get("active_account") or "")
    for f in sorted(root.glob("state_*.json")):
        aid = f.stem.split("_", 1)[1]
        standby = bool(active) and aid != active        # e.g. Practice, used only for the self-test
        st = AccountState.load(aid, root)
        S = _read(root / f"status_{aid}.json") or {}
        sa = _age(S.get("at"), now)
        running = sa is not None and sa <= STALE_STATUS_S
        pa = _age(S.get("last_at"), now)
        bal = S.get("balance")
        mll = e.mll_level(st.kind, st)
        a = dict(id=aid, kind=st.kind, running=running, status_age_s=sa, connected=S.get("connected"),
                 contract=S.get("contract"), last=S.get("last"), price_age_s=pa, position=S.get("position"),
                 balance=bal, orders=S.get("orders"), strategy=S.get("strategy", "Noise champion (frozen)"),
                 contracts=S.get("contracts"), step=S.get("step"), day=st.day, day_pnl=st.day_pnl,
                 best_day=st.best_day, trading_days=st.trading_days, mll=mll,
                 room=(bal - mll) if (bal is not None and mll is not None) else None,
                 max_micros=e.max_micros(st.kind, bal) if bal is not None and st.kind in ("combine", "xfa", "practice")
                 else None, open_risk=st.open_risk_usd, kill=st.kill_switch or (root / f"KILL_{aid}").exists(),
                 suspended=st.suspended, suspend_reason=st.suspend_reason, consec_loss_days=st.consec_loss_days,
                 log=st.log[-8:])
        if st.kind == "combine" and st.start_balance and bal is not None:
            c = plan["combine"]
            target = max(c["profit_target"], st.best_day / c["consistency_max_best_day_share"])
            prof = bal - st.start_balance
            a.update(target=target, remaining_to_target=target - prof,
                     consistency=(st.best_day / prof) if prof > 0 else None,
                     passed=prof >= target and st.trading_days >= c["min_trading_days"])
        if st.kind == "xfa" and bal is not None:
            from .payouts import standard_eligibility
            try:
                a["payout"] = standard_eligibility(st, bal)
            except Exception as ex:  # noqa: BLE001
                a["payout"] = {"error": str(ex)}
        a["standby"] = standby
        if not running and not standby:
            out["alerts"].append(f"{aid}: bot NOT running (no status for {int(sa) if sa else '?'} s)")
        elif pa is None or pa > STALE_PRICE_S:
            out["alerts"].append(f"{aid}: market data stale or missing ({int(pa) if pa else '?'} s)")
        if a["kill"]:
            out["alerts"].append(f"{aid}: KILL switch ON")
        if st.suspended:
            out["alerts"].append(f"{aid}: suspended: {st.suspend_reason}")
        out["accounts"].append(a)
    ev = root / "events.log"
    lines = ev.read_text().splitlines()[-400:] if ev.exists() else []
    out["events"] = lines[-25:]
    out["critical"] = [x for x in lines if " CRITICAL " in x or " ERROR " in x][-8:]
    out["rejections"] = [x for x in lines if "refused" in x or "blocked" in x or "skipped" in x][-8:]
    T = trades(root)
    out["trades"] = T[-10:]
    live = [t for t in T if str(t.get("dry_run")).lower() != "true"]
    out["paper_total"] = round(sum(float(t["pnl_usd"]) for t in live), 2)
    out["paper_trades"] = len(live)
    out["virtual_combine"] = virtual_combine(T, plan, bot)
    rep = _read(root / "selftest_report.json") or {}
    out["selftest"] = dict(passed=rep.get("all_critical_passed"), at=rep.get("at"))
    return out


def _fmt(x, money=False):
    if x is None:
        return "-"
    if money:
        return f"${x:,.2f}"
    if isinstance(x, float):
        return f"{x:,.2f}"
    return html.escape(str(x))


def render(g: dict) -> str:
    def kv(rows):
        return "".join(f"<tr><th>{html.escape(k)}</th><td>{v}</td></tr>" for k, v in rows)
    parts = [f"""<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="15">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Topstep bot status</title>
<style>body{{font:14px -apple-system,Helvetica,sans-serif;margin:16px;background:#f6f6f4;color:#222}}
h1{{font-size:20px}} h2{{font-size:16px;margin-top:22px}} table{{border-collapse:collapse;background:#fff;margin:6px 0;width:100%;max-width:720px}}
th,td{{padding:4px 8px;border-bottom:1px solid #eee;text-align:left;vertical-align:top}} th{{width:42%;color:#555;font-weight:500}}
.tag{{display:inline-block;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:600}}
.paper{{background:#dbeafe}} .virt{{background:#fef3c7}} .hist{{background:#e5e7eb}} .bad{{background:#fee2e2;color:#991b1b}} .ok{{background:#dcfce7}}
pre{{background:#fff;padding:8px;font-size:12px;white-space:pre-wrap;max-width:960px}}</style></head><body>
<h1>Topstep bot status</h1><p>Updated {html.escape(g['now'])} UTC. Rules verified {html.escape(str(g['rules_verified_on']))}.
Self-test passed: {_fmt(g['selftest']['passed'])} ({_fmt(g['selftest']['at'])}).
Live (real-money) trading: <span class="tag bad">DISABLED</span></p>"""]
    if g["kill_all"] or g["alerts"]:
        parts.append("<h2>Critical alerts</h2><table>" + "".join(
            f"<tr><td class='bad'>{html.escape(a)}</td></tr>" for a in (["KILL ALL switch ON"] if g["kill_all"] else []) + g["alerts"])
            + "</table>")
    for a in g["accounts"]:
        tag = {"practice": "paper", "combine": "virt", "xfa": "virt"}.get(a["kind"], "bad")
        label = {"practice": "REAL-TIME PAPER (TopstepX Practice)", "combine": "TRADING COMBINE (paid evaluation)",
                 "xfa": "EXPRESS FUNDED (simulated funded)"}.get(a["kind"], a["kind"])
        st = "running" if a["running"] else ("standby (self-test only)" if a.get("standby") else "NOT RUNNING")
        rows = [("Bot status", f"<span class='tag {'ok' if a['running'] else ('virt' if a.get('standby') else 'bad')}'>{st}</span> (last report "
                 f"{_fmt(int(a['status_age_s'])) if a['status_age_s'] is not None else '-'} s ago; step {_fmt(a['step'])})"),
                ("Connection", _fmt(a["connected"])), ("Orders", f"ON ({a['kind'].capitalize()})" if a["orders"] else "OFF (dry run)"),
                ("Active strategy", _fmt(a["strategy"])), ("Contract / size", f"{_fmt(a['contract'])} / {_fmt(a['contracts'])} MNQ"),
                ("Last price", f"{_fmt(a['last'])} ({_fmt(int(a['price_age_s'])) if a['price_age_s'] is not None else '-'} s old)"),
                ("Balance", _fmt(a["balance"], True)), ("Today's P&L", _fmt(a["day_pnl"], True)),
                ("Open position", _fmt(a["position"])), ("Open risk", _fmt(a["open_risk"], True)),
                ("Loss limit level (MLL)", _fmt(a["mll"], True)), ("Room to loss limit", _fmt(a["room"], True)),
                ("Max contracts allowed now", f"{_fmt(a['max_micros'])} micros"),
                ("Trading days / best day", f"{a['trading_days']} / {_fmt(a['best_day'], True)}"),
                ("Losing days in a row", _fmt(a["consec_loss_days"])),
                ("Kill switch / suspended", f"{a['kill']} / {a['suspended']} {html.escape(a['suspend_reason'] or '')}")]
        if "target" in a:
            rows += [("Remaining profit target", _fmt(a["remaining_to_target"], True)),
                     ("Consistency (best day / profit)", _fmt(a["consistency"])), ("Evaluation passed", _fmt(a["passed"]))]
        if "payout" in a:
            rows += [("Payout status", f"<pre>{html.escape(json.dumps(a['payout'], default=str, indent=1))}</pre>")]
        parts.append(f"<h2><span class='tag {tag}'>{label}</span> account {html.escape(a['id'])}</h2><table>{kv(rows)}</table>")
    v = g["virtual_combine"]
    parts.append(f"""<h2><span class='tag virt'>VIRTUAL 50K COMBINE</span> shadow of the Practice trades at the Combine plan
(3 MNQ, taper, day stop)</h2><table>{kv([("Status", _fmt(v['status']) + (f" ({_fmt(v['when'])})" if v['when'] else '')),
    ("Balance / profit", f"{_fmt(v['balance'], True)} / {_fmt(v['profit'], True)}"), ("Profit target now", _fmt(v['target'], True)),
    ("Remaining to target", _fmt(v['remaining_to_target'], True)), ("Room to loss limit", _fmt(v['room_to_mll'], True)),
    ("Trading days", _fmt(v['days'])), ("Consistency", _fmt(v['consistency']))])}</table>""")
    parts.append(f"<h2><span class='tag paper'>REAL-TIME PAPER</span> trades: {g['paper_trades']}, total "
                 f"{_fmt(g['paper_total'], True)}</h2><pre>" + html.escape("\n".join(
                     f"{t.get('day')} {t.get('side')} {t.get('qty')} in {t.get('entry_px')} out {t.get('exit_px')} "
                     f"({t.get('why')}) ${t.get('pnl_usd')}" for t in g["trades"]) or "no trades yet") + "</pre>")
    parts.append("<h2>Latest rejected or skipped</h2><pre>" + html.escape("\n".join(g["rejections"]) or "none") + "</pre>")
    parts.append("<h2>Errors</h2><pre>" + html.escape("\n".join(g["critical"]) or "none") + "</pre>")
    parts.append("<h2>Recent events</h2><pre>" + html.escape("\n".join(g["events"]) or "none") + "</pre>")
    parts.append("<p><span class='tag hist'>HISTORICAL (backtest, not live)</span> real TopstepX MNQ 7 Oct-4 Dec 2026, 1 MNQ: "
                 "31 trades, +$2,027, PF 1.47, worst day -$704.</p></body></html>")
    return "".join(parts)


def text(g: dict) -> str:
    L = [f"status at {g['now']} UTC; self-test passed: {g['selftest']['passed']}"]
    for a in g["accounts"]:
        L.append(f"{a['id']} {a['kind']}: {'RUNNING' if a['running'] else 'NOT RUNNING'}, price {a['last']} "
                 f"({a['price_age_s'] and int(a['price_age_s'])} s old), balance {a['balance']}, position {a['position']}, "
                 f"day P&L {a['day_pnl']:+.2f}, room to MLL {a['room']}")
    v = g["virtual_combine"]
    L.append(f"virtual Combine: {v['status']}, profit {v['profit']:+.2f}, {v['days']} days")
    L += [f"ALERT: {x}" for x in g["alerts"]]
    return "\n".join(L)


def main(argv=None):
    a = argv or []
    root = ROOT
    if "--once" in a:
        g = gather(root)
        (root / "dashboard.html").write_text(render(g))
        print(text(g))
        print(f"page: {(root / 'dashboard.html').resolve()}")
        return
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            try:
                body = render(gather(root)).encode()
                code = 200
            except Exception as ex:  # noqa: BLE001
                body, code = f"dashboard error: {html.escape(repr(ex))}".encode(), 500
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *x):
            pass
    port = 8765
    print(f"status page: http://127.0.0.1:{port}  (Ctrl+C closes the page; the bot keeps running)")
    HTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    main(sys.argv[1:])

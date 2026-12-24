"""Builds REPORT.md (and a phone-friendly report.html) from results/validation.json. Numbers are copied from the
validation output only; nothing is recomputed or rounded into a nicer story."""
from __future__ import annotations

import html
import json
from pathlib import Path

RES = Path(__file__).resolve().parent / "results"
LABEL = {"strategy_only": "Original 16 strategies", "confirm": "16 + AI confirmation", "ai_only": "AI only (AI_chart)",
         "combined": "16 + AI_chart", "combined_confirm": "AI-confirmed 16 + AI_chart"}
COLS = [("trades", "Trades", 0), ("net_pnl", "Net $", 0), ("expectancy_usd", "$/trade", 2), ("mean_r", "Mean R", 3),
        ("t_stat_r", "t", 2), ("profit_factor", "PF", 2), ("sharpe_daily_ann", "Sharpe", 2),
        ("max_drawdown_usd", "Max DD $", 0), ("win_rate", "Win rate", 3), ("trades_per_day", "Trades/day", 2)]


def _n(x, k):
    if x is None:
        return "n/a"
    try:
        return f"{float(x):,.{k}f}"
    except (TypeError, ValueError):
        return str(x)


def _md_table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def build(res_dir: Path = RES) -> str:
    v = json.loads((res_dir / "validation.json").read_text())
    vd, S = v["verdict"], v["summary"]
    lines = [f"# Chart intelligence validation: {vd['status']}", "",
             f"Generated {vd['generated']} from real Alpaca SIP bars ({v['data']['period']}); protocol `{vd['protocol']}` "
             f"(written and committed before the first run). Out of sample: {vd['oos']} (walk-forward, expanding window).", "",
             f"* Confirmation layer: **{vd['confirm_layer']}**", f"* AI-only strategy (AI_chart): **{vd['ai_only_strategy']}**",
             f"* Probabilities: **{vd['probabilities']}**", f"* Mode the system keeps: **{vd['recommended_mode']}**", ""]
    for cost in ("1x", "2x"):
        lines += [f"## Systems, out of sample, {cost} costs ($10,000 per trade, one position per symbol)", ""]
        rows = [[LABEL[k]] + [_n(S[cost][k].get(c), d) for c, _, d in COLS] for k in LABEL if k in S[cost]]
        lines += [_md_table(["System"] + [h for _, h, _ in COLS], rows), ""]
    lines += ["## Acceptance criteria", "", "Confirmation layer vs original 16:", ""]
    lines += [f"* {k}: {val}" for k, val in v["criteria_confirm"].items()]
    lines += ["", "AI-only strategy:", ""] + [f"* {k}: {val}" for k, val in v["criteria_ai_only"].items()]
    mr = v["matched_random"]
    lines += ["", f"Matched-random filter (same acceptance per strategy and year, {mr.get('draws')} draws): observed mean R "
              f"{mr.get('observed_mean_r')} vs random {mr.get('random_mean_r')} (95th pct {mr.get('random_p95')}), "
              f"one-sided p = {mr.get('p_value')}.", ""]
    yrs = sorted({y for k in v["yearly"].values() for y in k})
    lines += ["## Mean R by year", "", _md_table(["Year"] + [LABEL[k] for k in ("strategy_only", "confirm", "ai_only")],
                                                  [[y] + [_n((v["yearly"].get(k, {}).get(y) or v["yearly"].get(k, {}).get(str(y)) or {}).get("mean_r"), 3)
                                                          for k in ("strategy_only", "confirm", "ai_only")] for y in yrs]), ""]
    lines += ["## Walk-forward folds (threshold picked on earlier years only)", "",
              _md_table(["Test year", "Threshold", "Train trades", "Train mean R", "Calibrator ready"],
                        [[y, f["threshold"], f["train_trades"], f["train_mean_r"], f["calibrator_ready"]] for y, f in v["folds"].items()]), ""]
    ps = v["per_strategy"]
    names = sorted(set(ps.get("strategy_only", {})) | set(ps.get("confirm", {})))
    lines += ["## Per strategy, out of sample (1x costs, after the one-position-per-symbol rule)", "",
              _md_table(["Strategy", "Trades", "Mean R", "Net $", "Trades with AI", "Mean R with AI", "Net $ with AI"],
                        [[n, (ps["strategy_only"].get(n) or {}).get("trades", 0), _n((ps["strategy_only"].get(n) or {}).get("mean_r"), 3),
                          _n((ps["strategy_only"].get(n) or {}).get("net_pnl"), 0), (ps["confirm"].get(n) or {}).get("trades", 0),
                          _n((ps["confirm"].get(n) or {}).get("mean_r"), 3), _n((ps["confirm"].get(n) or {}).get("net_pnl"), 0)]
                         for n in names]), ""]
    cal = v["calibration"]
    lines += ["## Confidence calibration (out of sample)", "",
              f"The score is a setup-quality index, not a probability. Isotonic calibration fitted on earlier years: OOS Brier "
              f"{cal['oos_brier']} vs base-rate Brier {cal['oos_brier_base_rate']} (lower is better).", "",
              _md_table(["Predicted bin", "Trades", "Predicted", "Observed"],
                        [[r["bin"], r["n"], r["predicted"], r["observed"]] for r in cal["reliability"]]), ""]
    ch = v.get("champion_noise_area") or {}
    if ch.get("status") == "ok":
        b, c = ch["baseline_2018_2026"], ch["confirm_2018_2026"]
        lines += ["## Frozen MNQ champion (Improved Noise Area) with AI confirmation, 2018-2026", "",
                  f"{ch['trades_matched']} of {ch['trades_in_log']} logged trades matched to QQQ 1-minute bars; "
                  f"multi-timeframe 1m/5m/15m/1h/daily features.", "",
                  _md_table(["Set", "Trades", "Mean R", "Net $ (1 MNQ eq.)", "PF", "Sharpe", "Max DD $", "Win rate"],
                            [[name, x["trades"], x["mean_r"], _n(x["net_usd"], 0), x["profit_factor"], x["sharpe_daily_ann"],
                              _n(x["max_drawdown_usd"], 0), x["win_rate"]] for name, x in (("As is", b), ("With AI confirmation", c))]),
                  "", f"Years improved: {ch['years_improved']}. Matched random: {ch['matched_random']}.", "", ch["note"], ""]
    lines += ["## Limitations", "",
              "* Universe fixed in 2026 (survivorship bias); spreads estimated from liquidity tiers; bar-level stop fills.",
              "* The 16 strategies run with production defaults in signal-level mode; capital constraints and the live "
              "guardian are not simulated here (the same rule set applies to every system compared).",
              "* The confirm-mode reruns mask signals before the backtest, so freed symbols can take later signals, as live.",
              "* Chart screenshots (vision) were not part of the validation: it is optional, local-only and has zero weight.",
              "* Long-only stock book: the SELL side of the evaluator is exercised only in the MNQ champion test.", ""]
    md = "\n".join(lines)
    (res_dir / "REPORT.md").write_text(md)
    (res_dir / "report.html").write_text(_html(md))
    return str(res_dir / "REPORT.md")


def _html(md: str) -> str:
    body = []
    in_table = False
    for ln in md.splitlines():
        if ln.startswith("|"):
            cells = [html.escape(c.strip()) for c in ln.strip("|").split("|")]
            if set("".join(cells)) <= set("-"):
                continue
            if not in_table:
                body.append('<div class="tw"><table>')
                in_table = True
                body.append("<tr>" + "".join(f"<th>{c}</th>" for c in cells) + "</tr>")
            else:
                body.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            body.append("</table></div>")
            in_table = False
        e = html.escape(ln).replace("**", "")
        if ln.startswith("# "):
            body.append(f"<h1>{e[2:]}</h1>")
        elif ln.startswith("## "):
            body.append(f"<h2>{e[3:]}</h2>")
        elif ln.startswith("* "):
            body.append(f"<p>• {e[2:]}</p>")
        elif ln.strip():
            body.append(f"<p>{e}</p>")
    if in_table:
        body.append("</table></div>")
    css = ("body{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0;padding:16px;max-width:960px;color:#1d1d1f;background:#fff}"
           "h1{font-size:22px}h2{font-size:17px;margin-top:28px}.tw{overflow-x:auto;-webkit-overflow-scrolling:touch}"
           "table{border-collapse:collapse;font-size:13px;white-space:nowrap}th,td{border-bottom:1px solid #e5e5ea;padding:6px 8px;text-align:right}"
           "th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:#fff}"
           "@media (prefers-color-scheme:dark){body,th:first-child,td:first-child{background:#111;color:#eee}th,td{border-color:#333}}")
    return ("<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Chart intelligence validation</title><style>{css}</style></head><body>{''.join(body)}</body></html>")

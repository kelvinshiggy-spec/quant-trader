"use strict";
const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = (v, d = 2) => (v === null || v === undefined || isNaN(v)) ? "-" : Number(v).toFixed(d);
const money = (v) => (v === null || v === undefined || isNaN(v)) ? "-" : (v < 0 ? "-$" : "$") + Math.abs(v).toFixed(2);
const sgn = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "");
const pct = (v) => (v === null || v === undefined || isNaN(v)) ? "-" : (v > 0 ? "+" : "") + Number(v).toFixed(2) + "%";
let current = "bot";

async function api(path, opts = {}) {
  const r = await fetch(path, {credentials: "same-origin", ...opts,
    headers: {"Content-Type": "application/json", "X-Requested-With": "quant-trader", ...(opts.headers || {})}});
  if (r.status === 401) { showLogin(); throw new Error("auth"); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`${body.detail || r.statusText || "request failed"} (HTTP ${r.status} on ${path})`);
  return body;
}
function showLogin() { $("#login").classList.remove("hidden"); $("#app").classList.add("hidden"); }
function showApp() {
  $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
  if (document.activeElement && document.activeElement.blur) document.activeElement.blur();  // closes the phone keyboard
  window.scrollTo(0, 0);  // the login form may have left the page scrolled past the top
}

$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/login", {method: "POST", body: JSON.stringify({username: $("#u").value, password: $("#p").value})});
    $("#p").value = ""; showApp(); refresh();
  } catch (err) {
    $("#loginErr").textContent = err.message === "auth" ? "Wrong username or password (after 8 tries, wait 15 minutes)" : err.message;
  }
});

document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#tabs button").forEach((x) => x.classList.remove("active"));
  document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
  b.classList.add("active"); current = b.dataset.tab; $("#" + current).classList.add("active"); refresh();
}));

function kpi(label, value, cls = "") { return `<div class="kpi"><div class="l">${esc(label)}</div><div class="v ${cls}">${value}</div></div>`; }
function table(cols, rows, onclick) {
  const h = cols.map((c) => `<th>${esc(c[0])}</th>`).join("");
  const b = rows.map((r, i) => `<tr ${onclick ? `class="click" data-i="${i}"` : ""}>${cols.map((c) => `<td data-label="${esc(c[0])}">${c[1](r)}</td>`).join("")}</tr>`).join("");
  return `<div class="tw"><table><thead><tr>${h}</tr></thead><tbody>${b || `<tr><td colspan="${cols.length}" class="muted">No data yet</td></tr>`}</tbody></table></div>`;
}
function bindRows(el, rows, fn) { el.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", () => fn(rows[+tr.dataset.i]))); }
function modal(html) { $("#modalBody").innerHTML = html + `<div class="row" style="margin-top:12px"><button class="btn" id="mclose">Close</button></div>`;
  $("#modal").classList.remove("hidden"); $("#mclose").onclick = () => $("#modal").classList.add("hidden"); }

function chart(points) {
  if (!points || points.length < 2) return `<p class="muted">Equity curve appears after the engine records snapshots.</p>`;
  const W = 800, H = 220, P = 30, ys = points.map((p) => p.equity);
  const mn = Math.min(...ys), mx = Math.max(...ys), rng = (mx - mn) || 1;
  const xy = points.map((p, i) => [P + (i / (points.length - 1)) * (W - 2 * P), H - P - ((p.equity - mn) / rng) * (H - 2 * P)]);
  const d = xy.map((q, i) => (i ? "L" : "M") + q[0].toFixed(1) + "," + q[1].toFixed(1)).join(" ");
  const col = ys[ys.length - 1] >= ys[0] ? "var(--pos)" : "var(--neg)";
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
    <text x="4" y="${P}" fill="#8b98a8" font-size="11">${money(mx)}</text><text x="4" y="${H - P + 12}" fill="#8b98a8" font-size="11">${money(mn)}</text>
    <path d="${d}" fill="none" stroke="${col}" stroke-width="2"/></svg>`;
}

async function renderOverview() {
  const o = await api("/api/overview");
  $("#mode").textContent = o.mode.toUpperCase(); $("#dataLabel").textContent = o.data_label; $("#now").textContent = o.now_pt;
  const s = o.schedule_pt || {};
  $("#overview").innerHTML = `<div class="grid">
    ${kpi("Starting capital", money(o.starting_capital))}${kpi("Current equity", money(o.equity), sgn(o.equity - o.starting_capital))}
    ${kpi("Available cash", money(o.cash))}${kpi("Settled funds", money(o.settled))}${kpi("Unsettled (T+1)", money(o.unsettled))}
    ${kpi("Buying power", money(o.buying_power))}${kpi("Realized P&L", money(o.realized), sgn(o.realized))}
    ${kpi("Unrealized P&L", money(o.unrealized), sgn(o.unrealized))}${kpi("Today", money(o.today), sgn(o.today))}
    ${kpi("This week", money(o.week), sgn(o.week))}${kpi("This month", money(o.month), sgn(o.month))}
    ${kpi("Total return", pct(o.total_return_pct), sgn(o.total_return_pct))}${kpi("Drawdown", pct(-(o.drawdown_pct || 0)), (o.drawdown_pct > 0 ? "neg" : ""))}
    ${kpi("Peak equity", money(o.peak_equity))}${kpi("Fees paid", money(o.fees))}</div>
    <div class="card"><h2>Account equity</h2>${chart(o.equity_curve)}</div>
    <div class="card"><h2>Today's schedule (Pacific Time)</h2>${s.trading_day === false ? `<p class="muted">Market closed today.</p>` :
      `<div class="kv"><div>Premarket scan</div><div>${esc(s.premarket_research)}</div><div>Open</div><div>${esc(s.open)}</div>
       <div>Entry cutoff</div><div>${esc(s.entry_cutoff)}</div><div>Flatten intraday</div><div>${esc(s.flatten)}</div>
       <div>Close</div><div>${esc(s.close)}${s.early_close ? " (early close)" : ""}</div><div>Daily report</div><div>${esc(s.daily_report)}</div>
       <div>Research</div><div>${esc(s.research)}</div></div>`}</div>`;
}

async function renderScanner() {
  const d = await api("/api/scanner");
  const st = d.stage1 || {}, sm = d.summary || {};
  const rows = d.opportunities;
  const mk = d.market || {}, up = d.upcoming || {}, cr = d.crypto || {};
  $("#scanner").innerHTML = `<div class="grid">${kpi("US stocks", esc(mk.us_stocks || "-"), mk.us_stocks === "open" ? "pos" : "")}
    ${kpi(mk.us_stocks === "open" ? "Closes" : "Next open", esc((mk.us_stocks === "open" ? mk.closes_pt : mk.next_open_pt) || "-"))}
    ${kpi("Crypto", esc(mk.crypto || "-"), "pos")}${kpi("Crypto pairs evaluated", cr.evaluated ?? "-")}</div>
    <div class="grid">${kpi("Assets scanned (stage 1)", st.scanned ?? "-")}${kpi("Evaluated (stage 2)", sm.evaluated ?? "-")}
    ${kpi("Signals", sm.signals ?? "-")}${kpi("Executed", sm.executed ?? "-")}</div>
    <div class="card"><h2>Why setups were not traded (last analysis)</h2>${table([["Reason", (r) => esc(r[0])], ["Count", (r) => r[1]]],
      d.rejection_reasons || [])}</div>
    <div class="card"><h2>Upcoming swing opportunities${up.next_session ? " for " + esc(up.next_session) : ""}</h2>
      <p class="muted small">Daily signals on the latest closed bar; they are entered at the next open if they still qualify then. As of ${esc(up.as_of || "-")}.</p>
      ${table([["Symbol", (r) => esc(r.symbol)], ["Strategy", (r) => esc(r.strategy)], ["Status", (r) => esc(r.status)],
      ["Close", (r) => num(r.close)], ["Stop", (r) => num(r.stop)], ["Real paper order", (r) => r.real_paper_order ? "yes" : "book only"]],
      up.signals || [])}</div>
    <div class="card"><h2>Crypto (24/7, hourly bars)</h2><p class="muted small">${esc(cr.pairs ?? "-")} pairs listed, ${esc(cr.scanned ?? "-")} with data,
      ${esc(cr.evaluated ?? "-")} liquid enough to evaluate. Last bar ${esc(cr.bar || "-")}. Crypto runs in its strategies' simulated books only.</p>
      ${table([["Symbol", (r) => esc(r.symbol)], ["Strategy", (r) => esc(r.strategy)], ["Price", (r) => num(r.price)],
      ["Stop", (r) => num(r.stop)], ["Spread", (r) => num(r.spread_bps, 1) + "bps"], ["Taken", (r) => r.taken ? "yes" : "no (cost/spread)"]],
      cr.signals || [])}</div>
    <div class="card"><h2>Watchlist</h2><p>${(sm.watchlist || []).map(esc).join(", ") || "-"}</p><p class="muted small">${esc(d.note)} Last analysis: ${esc(sm.ts || "-")}</p></div>
    <div class="card"><h2>Opportunities</h2>${table([
      ["Status", (r) => `<span class="tag ${esc(r.status)}">${esc(r.status)}</span>`], ["Symbol", (r) => esc(r.symbol)],
      ["Strategy", (r) => esc(r.strategy)], ["Price", (r) => num(r.price)], ["Chg", (r) => `<span class="${sgn(r.change_pct)}">${pct(r.change_pct)}</span>`],
      ["RelVol", (r) => num(r.relvol)], ["Mom 30m", (r) => pct(r.momentum)], ["Regime", (r) => esc(r.regime)], ["Score", (r) => num(r.score, 1)],
      ["Est. cost", (r) => num(r.est_cost_bps, 1) + "bps"], ["Reason", (r) => `<span class="small">${esc(r.reason).slice(0, 120)}</span>`]], rows, true)}</div>
    <div class="card"><h2>Stage 1 top movers</h2>${table([["#", (r) => r.rank], ["Symbol", (r) => esc(r.symbol)], ["Price", (r) => num(r.price)],
      ["Chg", (r) => pct(r.change_pct)], ["Gap", (r) => pct(r.gap_pct)], ["RelVol (IEX)", (r) => num(r.relvol_iex)],
      ["IEX spread", (r) => num(r.spread_bps_iex, 1) + "bps"], ["Score", (r) => num(r.stage1_score)]], st.top || [])}</div>`;
  bindRows($("#scanner"), rows, (r) => modal(`<h2>${esc(r.symbol)} / ${esc(r.strategy)}</h2><pre>${esc(JSON.stringify(r.detail, null, 1))}</pre>`));
}

async function renderBooks() {
  const d = await api("/api/books");
  const rows = (d.strategies || []).slice().sort((a, b) => (b.return_pct - a.return_pct) || (b.closed_trades - a.closed_trades));
  const eng = (e) => ({day: "Day trading", swing: "Swing", crypto: "Crypto 24/7", options: "Options (simulated)"}[e] || e);
  const sum = (e) => rows.filter((r) => r.engine === e);
  const tot = (e) => sum(e).reduce((a, r) => a + (r.equity - d.capital), 0);
  const pr = d.promote_rule || {}, dr = d.demote_rule || {};
  $("#books").innerHTML = `<div class="grid">${["day", "swing", "crypto", "options"].map((e) => kpi(eng(e) + " books P&L", money(tot(e)), sgn(tot(e)))).join("")}
    ${kpi("Open simulated trades", (d.open || []).length)}</div>
    <div class="card"><h2>Strategy portfolios ($${num(d.capital, 0)} each)</h2><p class="muted small">${esc(d.note)} Updated ${esc(d.as_of || "-")}.</p>
    ${table([["Strategy", (r) => esc(r.strategy)], ["Engine", (r) => esc(eng(r.engine))],
      ["Equity", (r) => `${money(r.equity)} <span class="${sgn(r.return_pct)}">(${pct(r.return_pct)})</span>`],
      ["Trades", (r) => r.closed_trades + (r.open_trades ? ` (+${r.open_trades} open)` : "") + (r.mean_r === null ? "" : `, avg ${num(r.mean_r)}R`)],
      ["Enough data?", (r) => esc(r.verdict || "-")],
      ["Status", (r) => `<span class="tag">${esc(r.forward)}</span> ${r.real_paper_orders ? "real paper orders" : "book only"}`]], rows, true)}
    <p class="muted small">"Enough data?" needs ${esc(pr.min_trades)} closed trades before judging. "Likely edge" means average R above 0 with
      p at most ${esc(pr.max_holm_p)} (bootstrap test) and profit factor at least ${esc(pr.min_pf)}. Results on paper are not a promise for real money.</p>
    <p class="muted small">Tap a strategy for win rate, profit factor, drawdown and research results.</p>
    <p class="muted small">Promotion needs at least ${esc(pr.min_trades)} forward trades, Holm-adjusted p at most ${esc(pr.max_holm_p)}, profit factor at least
      ${esc(pr.min_pf)}, average R at least ${esc(pr.min_mean_r)} and a positive return. Demotion after ${esc(dr.min_trades)} trades if average R is at or below
      ${esc(dr.max_mean_r)} or drawdown reaches ${esc(dr.max_drawdown_pct)}%.</p></div>
    <div class="card"><h2>Open simulated trades</h2>${table([["Strategy", (r) => esc(r.strategy)], ["Symbol", (r) => esc(r.symbol)],
      ["Entry", (r) => num(r.entry_price)], ["Now", (r) => num(r.current_price)], ["Stop", (r) => num(r.stop)],
      ["P&L", (r) => `<span class="${sgn(r.pnl_now)}">${money(r.pnl_now)}</span>`], ["Since", (r) => esc((r.entry_time || "").slice(0, 16))]], d.open || [])}</div>
    <div class="card"><h2>Options book (own ${money(d.capital)})</h2><p class="muted small">Buys one call on each swing signal the bot trades,
      if a contract with 21-60 days and delta 0.3-0.7 fits half the book. Buys at the ask, sells at the bid; stop at half the premium.
      ${d.options && d.options.live ? "Places REAL PAPER orders on Alpaca (experimental)." : "Simulated only."} Last check: ${esc((d.options && d.options.last && d.options.last.at) || "-")}
      ${((d.options && d.options.last && d.options.last.log) || []).map((x) => esc(x.symbol + ": " + x.result)).join("; ")}</p>
      ${table([["Contract", (r) => esc(r.contract)], ["Signal", (r) => esc(r.signal_strategy)], ["Status", (r) => esc(r.status)],
      ["Paid", (r) => money(r.entry_premium * 100)], ["Bid now / exit", (r) => money((r.status === "open" ? r.last_bid : r.exit_premium) * 100)],
      ["Stop", (r) => money(r.stop_premium * 100)], ["P&L", (r) => `<span class="${sgn(r.pnl)}">${money(r.pnl)}</span>`],
      ["Exit", (r) => esc(r.exit_reason || "-")]], (d.options && d.options.trades) || [])}</div>
    <div class="card"><h2>Recent closed simulated trades</h2>${table([["Strategy", (r) => esc(r.strategy)], ["Symbol", (r) => esc(r.symbol)],
      ["P&L", (r) => `<span class="${sgn(r.pnl)}">${money(r.pnl)}</span>`], ["R", (r) => num(r.r)], ["Exit", (r) => esc(r.exit_reason)],
      ["Closed", (r) => esc((r.exit_time || "").slice(0, 16))]], d.closed || [])}</div>`;
  bindRows($("#books"), rows, (r) => modal(`<h2>${esc(r.strategy)}</h2><p>${esc(r.description)}</p><p class="small">${esc(r.forward_why || "")}</p>
    <div class="kv"><div>Engine</div><div>${esc(eng(r.engine))}</div><div>Equity</div><div>${money(r.equity)} (${pct(r.return_pct)})</div>
    <div>Win rate</div><div>${r.win_rate === null ? "-" : num(r.win_rate, 0) + "%"}</div><div>Average R</div><div>${num(r.mean_r)}</div>
    <div>Profit factor</div><div>${r.profit_factor === 99 ? "no losses yet" : num(r.profit_factor)}</div><div>Max drawdown</div><div>${pct(-r.max_dd_pct)}</div>
    <div>Forward test</div><div>${esc(r.forward)}</div><div>Research status</div><div>${esc(r.research_status)}</div>
    <div>Research holdout avg R</div><div>${num(r.holdout_mean_r)}</div><div>Holdout trades</div><div>${esc(r.holdout_trades ?? "-")}</div>
    <div>Fees paid</div><div>${money(r.fees)}</div><div>p-value (unadjusted)</div><div>${num(r.p_value, 3)}</div><div>Book started</div><div>${esc(r.since || "-")}</div></div>`));
}

async function renderPositions() {
  const d = await api("/api/positions");
  $("#positions").innerHTML = `<div class="card"><h2>Live positions</h2><p class="muted small">Prices: ${esc(d.price_source)} as of ${esc(d.as_of || "-")}</p>
  ${table([["Asset", (r) => esc(r.symbol)], ["Status", (r) => esc(r.status)], ["Entry", (r) => num(r.entry_price)], ["Current", (r) => num(r.current_price)],
    ["Size", (r) => num(r.qty, 6) + ` (${money(r.notional)})`], ["P&L", (r) => `<span class="${sgn(r.pnl_now)}">${money(r.pnl_now)}</span>`],
    ["Stop", (r) => num(r.stop_price)], ["Trail", (r) => num(r.trail_stop)], ["Target", (r) => num(r.target)],
    ["Held", (r) => num(r.holding_minutes, 0) + "m"], ["Strategy", (r) => esc(r.strategy)]], d.positions, true)}</div>`;
  bindRows($("#positions"), d.positions, (r) => modal(`<h2>${esc(r.symbol)}</h2><div class="kv"><div>Thesis</div><div>${esc(r.thesis)}</div>
    <div>Exit conditions</div><div>${esc(r.exit_plan)}</div></div><h3>Recorded decision data</h3><pre>${esc(JSON.stringify(r.explanation, null, 1))}</pre>`));
}

async function renderGuardian() {
  const d = await api("/api/guardian"), g = d.status || {}, L = d.limits || {};
  $("#guardian").innerHTML = `<div class="grid">${kpi("Status", g.can_open_new ? "Trading allowed" : "Entries blocked", g.can_open_new ? "pos" : "neg")}
    ${kpi("Starting capital", money(g.starting_capital))}${kpi("Current equity", money(g.equity))}${kpi("Peak equity", money(g.peak_equity))}
    ${kpi("Protected floor", g.principal_protection ? money(g.protected_floor) : "off")}${kpi("Risk per trade now", money(g.risk_capacity_per_trade))}
    ${kpi("Daily budget left", money(g.daily_budget_left))}${kpi("Weekly budget left", money(g.weekly_budget_left))}
    ${kpi("Drawdown", pct(-(g.drawdown_pct || 0)))}${kpi("Drawdown budget left", money(g.drawdown_budget_left))}
    ${kpi("Profit preservation", esc(g.profit_preservation || "-"))}</div>
    <div class="card"><h2>Blocking reasons</h2>${(g.blocking_reasons || []).length ? "<ul>" + g.blocking_reasons.map((x) => `<li>${esc(x)}</li>`).join("") + "</ul>" : `<p class="pos">None</p>`}</div>
    <div class="card"><h2>Active limits</h2><div class="kv">${Object.entries(L).map(([k, v]) => `<div>${esc(k)}</div><div>${esc(v)} <span class="muted small">(ceiling ${esc(d.ceiling[k])})</span></div>`).join("")}</div>
    <p class="muted small">${esc(d.principal_note)}</p></div>`;
}

async function renderTournament() {
  const d = await api("/api/tournament");
  const rows = d.strategies;
  $("#tournament").innerHTML = `<div class="card"><h2>Strategy Tournament</h2><p class="muted small">Champion = best validated strategy by out-of-sample expectancy. Last research: ${esc(d.last_run?.at || "-")}</p>
  ${table([["", (r) => r.champion ? "🏆" : ""], ["Strategy", (r) => esc(r.strategy)], ["Status", (r) => `<span class="tag ${esc(r.status)}">${esc(r.status)}</span>`],
    ["Approved", (r) => r.approved ? "yes" : "no"], ["OOS trades", (r) => r.oos_metrics?.trades ?? "-"], ["OOS exp (R)", (r) => num(r.oos_metrics?.expectancy_r, 3)],
    ["OOS PF", (r) => num(r.oos_metrics?.profit_factor)], ["Win rate", (r) => pct((r.oos_metrics?.win_rate || 0) * 100)],
    ["Holdout PF", (r) => num(r.holdout_metrics?.profit_factor)], ["Holdout exp (R)", (r) => num(r.holdout_metrics?.expectancy_r, 3)],
    ["Reason", (r) => `<span class="small">${esc(r.reason).slice(0, 140)}</span>`]], rows, true)}</div>
  <div class="card"><h2>Forward results</h2><h3>Paper (executed)</h3>${table([["Strategy", (r) => esc(r.strategy)], ["Trades", (r) => r.n], ["P&L", (r) => money(r.pnl)], ["Avg R", (r) => num(r.avg_r, 3)]], d.paper_forward)}
  <h3>Shadow (signals tracked, no orders)</h3>${table([["Strategy", (r) => esc(r.strategy)], ["Trades", (r) => r.n], ["Avg R", (r) => num(r.avg_r, 3)]], d.shadow_forward)}</div>`;
  bindRows($("#tournament"), rows, (r) => modal(`<h2>${esc(r.strategy)}</h2>${r.status === "validated" && !r.approved ?
    `<div class="row"><button class="btn primary" id="appr">Approve for paper trading</button></div>` : ""}
    <h3>Out-of-sample</h3><pre>${esc(JSON.stringify(r.oos_metrics, null, 1))}</pre><h3>Holdout</h3><pre>${esc(JSON.stringify(r.holdout_metrics, null, 1))}</pre>
    <h3>Version history</h3><pre>${esc(JSON.stringify(r.history, null, 1))}</pre>`) || bindApprove(r));
}
function bindApprove(r) { const b = $("#appr"); if (b) b.onclick = () => sendCmd("approve_strategy", {strategy: r.strategy}, `APPROVE ${r.strategy}`); }

async function renderResearch() {
  const d = await api("/api/research");
  $("#research").innerHTML = `<div class="grid">${kpi("Experiments", d.experiments.length)}${kpi("Validated", d.experiments.filter((e) => e.status === "validated").length)}
    ${kpi("Shadow", d.experiments.filter((e) => e.status === "shadow").length)}${kpi("Failed", d.experiments.filter((e) => e.status === "rejected").length)}
    ${kpi("Pending approvals", d.pending_approvals.length)}</div>
    <div class="card"><h2>Experiment registry (every experiment, including failures)</h2>${table([["Run", (r) => esc(r.run_id)], ["Strategy", (r) => esc(r.strategy)],
      ["Version", (r) => esc(r.version)], ["Test period", (r) => esc(r.test_period)], ["Status", (r) => `<span class="tag ${esc(r.status)}">${esc(r.status)}</span>`],
      ["Decision", (r) => `<span class="small">${esc(r.decision).slice(0, 160)}</span>`]], d.experiments, true)}</div>
    <div class="card"><h2>Research runs</h2>${table([["When", (r) => esc(r.created_at)], ["Holdout", (r) => esc(r.period)],
      ["Download", (r) => `<a href="/api/download/report/${r.id}" class="small">JSON</a>`]], d.runs)}</div>`;
  bindRows($("#research"), d.experiments, async (r) => { const x = await api("/api/experiment/" + r.id); modal(`<h2>${esc(x.strategy)}</h2><pre>${esc(JSON.stringify(x.results, null, 1))}</pre>`); });
}

async function renderTrades() {
  const d = await api("/api/trades");
  $("#trades").innerHTML = `<div class="card"><div class="row" style="justify-content:space-between"><h2>Trade history</h2><a class="btn" href="/api/download/trades.csv">Download CSV</a></div>
  ${table([["Entry", (r) => esc(r.entry_time || "-").slice(0, 19)], ["Exit", (r) => esc(r.exit_time || "-").slice(0, 19)], ["Asset", (r) => esc(r.symbol)],
    ["Strategy", (r) => esc(r.strategy)], ["Entry px", (r) => num(r.entry_price)], ["Exit px", (r) => num(r.exit_price)], ["Size", (r) => money(r.notional)],
    ["Costs", (r) => money(r.fees)], ["Net P&L", (r) => `<span class="${sgn(r.pnl)}">${money(r.pnl)}</span>`], ["R", (r) => num(r.r_multiple)],
    ["Exit reason", (r) => esc(r.exit_reason)]], d.trades, true)}</div>`;
  bindRows($("#trades"), d.trades, (r) => modal(`<h2>${esc(r.symbol)} ${esc(r.strategy)}</h2><div class="kv"><div>Entry reason</div><div>${esc(r.entry_reason)}</div>
    <div>Exit reason</div><div>${esc(r.exit_reason)}</div><div>MFE / MAE (R)</div><div>${num(r.mfe)} / ${num(r.mae)}</div></div><pre>${esc(JSON.stringify(r.explanation, null, 1))}</pre>`));
}

async function renderReports() {
  const d = await api("/api/reports");
  $("#reports").innerHTML = `<div class="card"><h2>Reports</h2>${table([["Kind", (r) => esc(r.kind)], ["Period", (r) => esc(r.period)], ["Created", (r) => esc(r.created_at).slice(0, 19)],
    ["Download", (r) => `<a href="/api/download/report/${r.id}?fmt=csv">CSV</a> · <a href="/api/download/report/${r.id}">JSON</a>`]], d.reports, true)}</div>`;
  bindRows($("#reports"), d.reports, async (r) => { const x = await api("/api/report/" + r.id); modal(`<h2>${esc(x.kind)} ${esc(x.period)}</h2><pre>${esc(JSON.stringify(x.body, null, 1))}</pre>`); });
}

async function renderSystem() {
  const d = await api("/api/system");
  const eng = (d.heartbeats || []).find((h) => h.component === "engine");
  const age = eng ? (Date.now() - Date.parse(eng.ts)) / 1000 : null;
  const ok = eng && age < 120 && eng.status === "ok";
  $("#botStatus").className = "dot " + (ok ? "ok" : "bad");
  const integ = (d.live && d.live.integrity) || {};
  $("#system").innerHTML = `<div class="grid">${kpi("Bot", ok ? "Online" : "Offline", ok ? "pos" : "neg")}${kpi("Last heartbeat", age === null ? "-" : num(age, 0) + "s ago")}
    ${kpi("Trading mode", esc(d.mode.toUpperCase()))}${kpi("Broker failures", d.live?.broker_failures ?? "-")}${kpi("Errors (24h)", d.errors_24h, d.errors_24h ? "neg" : "")}
    ${kpi("Pending orders", d.pending_orders.length)}${kpi("Avg ack latency", num(d.latency?.ack, 0) + "ms")}${kpi("Avg slippage", num(d.latency?.slip, 1) + "bps")}</div>
    <div class="card"><h2>Integrity</h2>${Object.keys(integ).length ? "<ul>" + Object.values(integ).map((x) => `<li class="neg">${esc(x)}</li>`).join("") + "</ul>" : `<p class="pos">All checks passing</p>`}
    <div class="kv"><div>Live data</div><div>${esc(d.data_feeds.live)}</div><div>Research data</div><div>${esc(d.data_feeds.research)}</div></div></div>
    <div class="card"><h2>Execution audit</h2><p class="muted small">Read-only checks every 30 minutes: duplicate orders, ledger vs Alpaca,
      protective stops, fill slippage, live data vs consolidated prices, loss limits. Last run ${esc((d.audit && d.audit.at || "-").slice(0, 16))}.</p>
      ${table([["Check", (r) => esc(r.name.replace(/_/g, " "))], ["Result", (r) => `<span class="${r.status === "ok" ? "pos" : r.status === "fail" ? "neg" : ""}">${esc(r.status.toUpperCase())}</span>`],
        ["Detail", (r) => esc(r.detail)]], (d.audit && d.audit.checks) || [])}</div>
    <div class="card"><h2>Events</h2>${table([["Time", (r) => esc(r.ts).slice(0, 19)], ["Level", (r) => esc(r.level)], ["Kind", (r) => esc(r.kind)], ["Message", (r) => esc(r.message)]], d.events)}</div>`;
}

function renderControl() {
  $("#control").innerHTML = `<div class="card"><h2>Trading</h2><div class="row">
    <button class="btn primary" data-c="start_paper">Start paper trading</button><button class="btn" data-c="pause">Pause new entries</button>
    <button class="btn" data-c="resume">Resume trading</button><button class="btn" data-c="cancel_pending">Cancel pending orders</button>
    <button class="btn" data-c="run_backtest">Run research / backtests</button></div></div>
  <div class="card"><h2>Risk settings</h2><p class="muted small">You can tighten limits here. Loosening beyond the approved ceiling needs a server config change.</p>
    <div class="row"><label>Risk per trade %<input id="rpt" type="number" step="0.05" min="0.05" max="0.5" value="0.5"></label>
    <label>Max positions<input id="mp" type="number" min="1" max="2" value="2"></label>
    <label>Principal floor $<input id="pf" type="number" step="1" value="95"></label>
    <label><input id="ppm" type="checkbox"> Principal protection</label>
    <label><input id="pgb" type="checkbox" checked> Profit giveback guard</label>
    <button class="btn" id="saveRisk">Save (type CHANGE RISK)</button></div></div>
  <div class="card"><h2>Emergency</h2><p class="muted small">Emergency shutdown stops new entries; open positions stay managed with their stops. Closing all positions is a separate action.</p>
    <div class="row"><button class="btn danger" data-c="emergency_shutdown" data-k="EMERGENCY">Emergency shutdown</button>
    <button class="btn" data-c="clear_emergency">Clear emergency</button><button class="btn danger" data-c="close_all" data-k="CLOSE ALL">Close all positions</button>
    <button class="btn" data-c="reset_drawdown_halt" data-k="RESET">Reset drawdown halt</button></div>
    <p class="muted small">Live (real-money) trading cannot be enabled from this dashboard.</p></div><p id="cmdMsg"></p>`;
  document.querySelectorAll("#control [data-c]").forEach((b) => b.addEventListener("click", () => sendCmd(b.dataset.c, {}, b.dataset.k)));
  $("#saveRisk").onclick = () => sendCmd("set_risk_limits", {risk_per_trade_pct: +$("#rpt").value, max_positions: +$("#mp").value,
    principal_floor: +$("#pf").value, principal_protection_enabled: $("#ppm").checked, profit_giveback_enabled: $("#pgb").checked}, "CHANGE RISK");
}

async function sendCmd(command, args, phrase) {
  let confirm = null;
  if (phrase) { confirm = window.prompt(`Type "${phrase}" to confirm ${command}`); if (confirm === null) return; }
  try { const r = await api("/api/command", {method: "POST", body: JSON.stringify({command, args, confirm})});
    const m = $("#cmdMsg"); if (m) { m.className = "pos"; m.textContent = `${command}: ${r.note || r.queued || "ok"}`; }
  } catch (e) { const m = $("#cmdMsg"); if (m) { m.className = "neg"; m.textContent = e.message; } else alert(e.message); }
}

async function renderDaytrade() {
  const d = await api("/api/daytrade");
  const R = d.research || {}, F = d.forward || {}, G = d.goal || {daily: 100, weekly: 500};
  const size = String(R.reference_account || 25000);
  const fv = Object.entries(F.variants || {}).map(([k, v]) => ({name: k, ...v, acc: (v.accounts || {})[size] || {}}));
  fv.sort((a, b) => (b.acc.avg_day || 0) - (a.acc.avg_day || 0));
  const best = fv[0];
  const prog = (v, goal) => v === undefined || v === null ? "-" : `${money(v)} of ${money(goal)} (${Math.round(100 * v / goal)}%)`;
  const verdictCls = /NOT PROFITABLE/.test(R.verdict || "") ? "neg" : /READY/.test(R.verdict || "") ? "pos" : "";
  const bt = R.variants || [];
  $("#daytrade").innerHTML = `
    <div class="card"><h2>Verdict</h2><p class="${verdictCls}"><b>${esc(R.verdict || "No verdict yet")}</b></p>
      <p class="muted small">${esc(R.verdict_date || "")} · ${esc(R.summary || "")}</p></div>
    <div class="grid">
      ${kpi("Goal", `${money(G.daily)}/day · ${money(G.weekly)}/week`)}
      ${kpi("Forward days scored", best ? best.days : 0)}
      ${kpi("Best forward avg/day", best ? money(best.acc.avg_day) : "-", best ? sgn(best.acc.avg_day) : "")}
      ${kpi("Best forward avg/week", best ? money(best.acc.avg_week) : "-", best ? sgn(best.acc.avg_week) : "")}
      ${kpi("Capital for $100/day", esc(R.capital_needed || "-"))}
      ${kpi("Trading mode", "PAPER / simulated")}
    </div>
    <div class="card"><h2>Forward test: unseen days, simulated $${Number(size).toLocaleString()} account, no orders</h2>
      <p class="muted small">Frozen rules scored after each close since ${esc(R.forward_start || "2026-12-01")} on that day's data. Last day: ${esc(F.last_day || "none yet")}.
      Progress toward goal (best variant): day ${best ? prog(best.acc.avg_day, G.daily) : "-"}, week ${best ? prog(best.acc.avg_week, G.weekly) : "-"}.</p>
      ${table([["Strategy", (r) => esc(r.name)], ["Trades", (r) => r.trades], ["Win", (r) => pct(100 * r.win_rate)],
        ["PF", (r) => num(r.pf)], ["Avg/trade", (r) => num(r.mean_bps, 1) + " bps"], ["Avg/day", (r) => `<span class="${sgn(r.acc.avg_day)}">${money(r.acc.avg_day)}</span>`],
        ["Profitable days", (r) => r.acc.pct_profit_days === undefined ? "-" : pct(100 * r.acc.pct_profit_days)], ["Max DD", (r) => money(r.acc.max_dd)]], fv.slice(0, 6))}
      ${fv.length > 6 ? `<p class="muted small">Top 6 of ${fv.length} by average day shown.</p>` : ""}</div>
    <div class="card"><h2>Backtest: ${esc(R.window || "")} (after costs, ${esc(R.account_label || "$25k account")})</h2>
      ${table([["Strategy", (r) => esc(r.name)], ["Trades", (r) => r.trades], ["Win", (r) => pct(100 * r.win_rate)], ["PF", (r) => num(r.pf)],
        ["Avg/day", (r) => `<span class="${sgn(r.avg_day)}">${money(r.avg_day)}</span>`], ["Avg/week", (r) => money(r.avg_week)],
        ["Profitable days", (r) => pct(100 * r.pct_profit_days)], ["Max DD", (r) => money(r.max_dd)], ["Status", (r) => esc(r.status || "")]], bt.slice(0, 8))}
      </div>
    <div class="card"><h2>Hours and liquidity (backtest, per trade)</h2>
      ${table([["Bucket", (r) => esc(r.bucket)], ["Trades", (r) => r.n], ["Avg/trade", (r) => `<span class="${sgn(r.bps)}">${num(r.bps, 1)} bps</span>`]], (R.hours || []).concat(R.liquidity || []))}</div>
    <div class="card"><h2>Paper orders: big-gap breakout + index IBS</h2>
      <p class="muted small">Open: ${esc(Object.entries((d.paper || {}).pos || {}).map(([s, p]) => `${p.sleeve} ${p.side > 0 ? "long" : "short"} ${p.qty} ${s} (${p.status})`).join(", ") || "none")}${(d.paper || {}).halted ? " · halted for today" : ""}</p>
      ${table([["Day", (r) => esc(r.exit_day)], ["Strategy", (r) => esc(r.sleeve)], ["Symbol", (r) => esc(r.symbol)], ["Side", (r) => (r.side > 0 ? "long" : "short")],
        ["P&L", (r) => `<span class="${sgn(r.pnl)}">${money(r.pnl)}</span>`], ["Exit", (r) => esc(r.why)]], (((d.paper || {}).trades) || []).slice(-15).reverse())}</div>
    <div class="card"><h2>Latest scanner picks (stocks in play)</h2><p class="muted small">${esc((F.picks || []).map((p) => p.symbol).join(", ") || "Appears after the first forward run.")}</p></div>
    <div class="card"><h2>Still required before live trading</h2><p class="small">${esc(R.requirements || "")}</p></div>`;
}

function bar(pct, cls = "") { const p = Math.max(0, Math.min(100, pct || 0)); return `<div class="bar"><div class="${cls}" style="width:${p}%"></div></div>`; }
function lineChart(rows, key, label) {
  if (!rows || rows.length < 2) return `<p class="muted small">${esc(label)} appears after two sessions.</p>`;
  const W = 800, H = 180, P = 26, ys = rows.map((r) => r[key]), mn = Math.min(0, ...ys), mx = Math.max(0, ...ys), rng = (mx - mn) || 1;
  const X = (i) => P + (i / (rows.length - 1)) * (W - 2 * P), Y = (v) => H - P - ((v - mn) / rng) * (H - 2 * P);
  const d = ys.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1)).join(" ");
  return `<p class="muted small">High ${money(mx)} · low ${money(mn)} · latest ${money(ys[ys.length - 1])}</p>
    <svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(label)}">
    <line x1="${P}" x2="${W - P}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--line)"/>
    <path d="${d}" fill="none" stroke="${ys[ys.length - 1] >= 0 ? "var(--pos)" : "var(--neg)"}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}
const stTag = (s) => `<span class="tag ${({pass: "validated", ok: "validated", warning: "shadow", fail: "rejected", pending: ""})[s] || ""}">${esc((s || "").toUpperCase())}</span>`;
async function renderBot() {
  const d = await api("/api/noise");
  const S = d.summary || {}, q = S.mnq || {}, p = S.proxy || {}, G = d.guard || {}, T = d.today || {}, hb = d.heartbeat || {}, ctl = d.control || {};
  const age = hb.ts ? Math.round((Date.now() - new Date(hb.ts).getTime()) / 1000) : null;
  const alive = age !== null && age < 120 && hb.status === "ok";
  const susp = ctl.suspended, halted = d.halt_today, flags = d.flags || {};
  const state = susp ? `<span class="neg">SUSPENDED</span> · ${esc(ctl.reason || "")}` : flags.emergency ? `<span class="neg">EMERGENCY STOP</span>` :
    flags.paused ? `<span class="warn">PAUSED</span>` : halted ? `<span class="warn">Stopped for today</span> · ${esc(halted)}` : `<span class="pos">Trading (paper)</span>`;
  const tgt = G.target_now || G.target || 9000, floor = G.floor ?? -4500, bal = G.bal || 0;
  const prog = 100 * Math.max(0, bal) / tgt, room = bal - floor;
  const open = Object.entries(d.open || {}).map(([s, o]) => `${o.side > 0 ? "Long" : "Short"} ${o.qty} ${s} @ ${num(o.entry_px ?? o.entry)} · stop ${num(o.stop_px)} · target ${num(o.tgt_px)} (${esc(o.status)})`).join("<br>") || "Flat";
  const checks = (T.checks || []).slice().reverse();
  const tm = (t) => { const m = 570 + t + 1; return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`; };
  const mc = d.mnq_check || {};
  $("#bot").innerHTML = `
    <div class="card"><h2>Improved Noise Area bot · frozen</h2>
      <div class="kv"><div>Status</div><div>${state}</div>
      <div>Running</div><div>${alive ? `<span class="pos">Yes</span>, heartbeat ${age}s ago` : `<span class="neg">No recent heartbeat</span>${age !== null ? ` (${age}s ago)` : ""}`}</div>
      <div>Latest market data</div><div>${esc(((hb.detail || {}).last_data) || "none yet today")}</div>
      <div>Market</div><div>${esc((d.market || {}).us_stocks || "")}${(d.market || {}).next_open_pt ? " · next open " + esc(d.market.next_open_pt) : ""}</div>
      <div>Instrument</div><div>MNQ intended · trading <b>QQQ shares on Alpaca paper as a proxy</b> (${esc(T.qty ?? "-")} shares ≈ ${esc(T.mnq_contracts ?? 1)} MNQ)</div>
      <div>Position</div><div>${open}</div>
      <div>Live trading</div><div><span class="neg">Disabled</span> until every live gate below is met</div></div></div>
    <div class="grid">
      ${kpi("Today (MNQ-eq)", money(q.today), sgn(q.today))}${kpi("This week (MNQ-eq)", money(q.this_week), sgn(q.this_week))}
      ${kpi("Cumulative (MNQ-eq)", money(q.net), sgn(q.net))}${kpi("Cumulative (paper QQQ)", money(p.net), sgn(p.net))}
      ${kpi("Trades", S.trades ?? 0)}${kpi("Win rate", q.win_rate == null ? "-" : pct(100 * q.win_rate).replace("+", ""))}
      ${kpi("Profit factor", q.profit_factor == null ? "-" : num(q.profit_factor))}${kpi("Max drawdown", money(q.max_dd_days), q.max_dd_days < 0 ? "neg" : "")}
      ${kpi("Avg win", money(q.avg_win), "pos")}${kpi("Avg loss", money(q.avg_loss), "neg")}
      ${kpi("Slippage vs model", S.slippage && S.slippage.ratio != null ? num(S.slippage.ratio) + "x" : "-")}${kpi("Est. fees", money(S.fees_est))}
    </div>
    <div class="card"><h2>Simulated Topstep 150K challenge</h2>
      <p class="small">Balance ${money(bal)} of ${money(tgt)} target · ${num(prog, 0)}%</p>${bar(prog, "pos")}
      <p class="small">Room above the max-loss floor (${money(floor)}): ${money(room)}</p>${bar(100 * room / 4500, room < 1500 ? "neg" : "")}
      <p class="muted small">Day ${esc(G.days ?? 0)} of this attempt · best day ${money(G.best_day)} (≤55% of target rule) · status ${esc(G.status || "active")}
      · earlier attempts: ${esc((G.history || []).map((h) => `${h.result} after ${h.days}d`).join(", ") || "none")}.
      Rules modelled from Topstep's help centre; uses MNQ-equivalent P&L from QQQ fills, not real futures fills.</p></div>
    <div class="card"><h2>Cumulative P&L by session (MNQ-equivalent)</h2>${lineChart(q.daily || [], "cum", "Cumulative P&L")}</div>
    <div class="card"><h2>Today's half-hour checks</h2>
      ${table([["Time ET", (r) => tm(r.t)], ["Price", (r) => num(r.price)], ["Upper", (r) => num(r.ub)], ["Lower", (r) => num(r.lb)], ["VWAP", (r) => num(r.vwap)],
        ["Result", (r) => r.skip ? `<span class="warn">skipped: ${esc(r.skip)}</span>` : (r.new > 0 ? "long" : r.new < 0 ? "short" : "flat")]], checks)}
      <p class="muted small">${T.skip ? "Today skipped: " + esc(T.skip) : `${esc(T.entries ?? 0)} entries today · 12 checks per full session, 10:00–15:30 ET`}</p></div>
    <div class="card"><h2>Latest trades (entries and exits)</h2>
      ${table([["Day", (r) => `${esc(r.exit_day)} ${r.side > 0 ? "long" : "short"}`],
        ["In → out", (r) => `${esc((r.entry_time || "").slice(11, 16))} ${num(r.entry_px)} → ${esc((r.exit_time || "").slice(11, 16))} ${num(r.exit_px)}`],
        ["Exit", (r) => esc(r.why)], ["MNQ-eq", (r) => `<span class="${sgn(r.mnq_pnl)}">${money(r.mnq_pnl)}</span>`],
        ["Paper", (r) => `<span class="${sgn(r.pnl)}">${money(r.pnl)}</span>`]], (d.trades || []).slice(0, 10))}
      <div class="row" style="margin-top:8px"><a class="btn" href="/api/download/noise_trades.csv">Download full trade history (CSV)</a></div></div>
    <div class="card"><h2>Daily P&L</h2>
      ${table([["Session", (r) => esc(r.date)], ["MNQ-eq", (r) => `<span class="${sgn(r.pnl)}">${money(r.pnl)}</span>`], ["Cumulative", (r) => money(r.cum)]], (q.daily || []).slice().reverse().slice(0, 10))}</div>
    <div class="card"><h2>Forward-test milestones (fixed before the first trade)</h2>
      ${table([["Milestone", (r) => esc(r.name)], ["Progress", (r) => esc(r.progress)], ["Status", (r) => stTag(r.status)]], S.milestones || [])}
      <p class="muted small">Each is compared with what the backtest produces for the same number of trades. Below its 5th percentile = warning; below the 1st = fail, which suspends the bot. Passing shows the bot behaves like the backtest; it can't prove the edge (that takes ~2 years of trades).</p></div>
    <div class="card"><h2>Reliability</h2>
      <div class="kv"><div>Checks run / expected</div><div>${esc((S.checks || {}).run ?? 0)} / ${esc((S.checks || {}).expected ?? 0)} (missed ${esc((S.checks || {}).missed ?? 0)})</div>
      <div>Warnings and errors</div><div>${esc(S.errors ?? 0)}</div>
      <div>Critical incidents</div><div>${esc((S.incidents || []).filter((i) => i.level === "critical").length)}</div></div>
      ${(S.incidents || []).length ? table([["When", (r) => esc(r.at)], ["Level", (r) => esc(r.level)], ["What", (r) => esc(r.msg)]], (S.incidents || []).slice(-10).reverse()) : ""}</div>
    <div class="card"><h2>Actual MNQ data check (free, Yahoo MNQ=F)</h2>
      ${mc.sessions ? `<div class="kv"><div>Sessions compared</div><div>${esc(mc.sessions)} (${esc(mc.first)} to ${esc(mc.last)})</div>
        <div>Check agreement QQQ vs MNQ</div><div>${pct(100 * mc.check_agreement).replace("+", "")} (gate: ≥ 90%)</div>
        <div>Signal P&L, QQQ proxy vs real MNQ</div><div>${money(mc.qqq_proxy_usd)} vs ${money(mc.actual_mnq_usd)}</div></div>` :
        `<p class="muted small">${esc(mc.last_error ? "Last attempt failed: " + mc.last_error : (mc.note || "First collection runs 25 minutes after today's close."))}</p>`}</div>
    <div class="card"><h2>Live trading gates (all required; none met yet)</h2>
      ${table([["Gate", (r) => esc(r.rule)], ["Met", (r) => (r.met ? `<span class="pos">yes</span>` : `<span class="neg">no</span>`)]], S.live_gates || [])}</div>
    <div class="card"><h2>Reports</h2>${table([["Report", (r) => esc(r.kind === "noise_weekly" ? "Weekly" : "Daily")], ["Period", (r) => esc(r.period)]], d.reports || [], true)}</div>
    <div class="card"><h2>Kill switch</h2><p class="muted small">Suspend stops new entries at once; an open trade keeps its broker stop and still closes by the session end. Flatten closes the bot's position at market now and suspends it.</p>
      <div class="row">${susp ? `<button class="btn primary" id="noiseResume">Resume bot</button>` : `<button class="btn" id="noiseSuspend">Suspend bot</button>`}<button class="btn danger" id="noiseFlatten">Flatten and suspend</button></div></div>`;
  bindRows($("#bot"), d.reports || [], async (r) => { const x = await api(`/api/report/${r.id}`); let b = x.body; if (typeof b === "string") { try { b = JSON.parse(b); } catch (e) {} } b = (b && b.text) || (typeof b === "string" ? b : JSON.stringify(b, null, 1)); modal(`<h2>${esc(r.period)}</h2><pre>${esc(b)}</pre>`); });
  const go = async (action) => {
    const word = action.toUpperCase();
    const c = prompt(`Type ${word} to confirm`); if (c !== word) return;
    try { await api("/api/noise/control", {method: "POST", body: JSON.stringify({action, confirm: c})}); refresh(); } catch (e) { alert(e.message); }
  };
  const bs = $("#noiseSuspend"), br = $("#noiseResume"); if (bs) bs.onclick = () => go("suspend"); if (br) br.onclick = () => go("resume");
  const bf = $("#noiseFlatten"); if (bf) bf.onclick = () => go("flatten");
}


async function renderChartAI() {
  const d = await api("/api/chartintel");
  const V = d.validation || {}, vd = V.verdict || {}, L = d.live || {}, S = (V.summary || {})["1x"] || {}, S2 = (V.summary || {})["2x"] || {};
  const n = (x, k = 2) => (x === null || x === undefined) ? "—" : (typeof x === "number" ? x.toFixed(k) : esc(String(x)));
  const verdict = vd.status ? `<span class="${vd.status === "validated" ? "pos" : "neg"}">${esc(vd.status)}</span>` : `<span class="muted">not validated yet</span>`;
  const sys = ["strategy_only", "confirm", "ai_only", "combined", "combined_confirm"].map((k) => ({k, ...(S[k] || {}), r2: (S2[k] || {}).mean_r}));
  const label = {strategy_only: "16 strategies (original)", confirm: "16 + AI confirmation", ai_only: "AI only (AI_chart)", combined: "16 + AI_chart", combined_confirm: "AI-confirmed 16 + AI_chart"};
  const recs = (L.recommendations || []).slice().reverse();
  const snaps = Object.values(L.snapshots || {});
  const cal = V.calibration || {}, mr = V.matched_random || {}, ch = V.champion_noise_area || {};
  const yrs = V.yearly || {}, years = Object.keys(yrs.strategy_only || {});
  $("#chartai").innerHTML = `
  <div class="card"><h2>Chart intelligence</h2>
    <p>Mode: <b>${esc(d.mode || "shadow")}</b> · Validation: ${verdict} · confirm layer <b>${esc(vd.confirm_layer || "—")}</b> · AI-only strategy <b>${esc(vd.ai_only_strategy || "—")}</b></p>
    <p class="muted">Deterministic rules on real bars (no paid AI, no LLM decisions). Shadow = recommendations are logged and never change an order. The AI can only veto; it can never raise size or bypass the guardian. Probabilities: ${esc(vd.probabilities || "uncalibrated")}.</p></div>
  <div class="card"><h2>Out-of-sample comparison ${esc(vd.oos || "")}</h2>
    ${table([["System", (r) => esc(label[r.k])], ["Trades", (r) => n(r.trades, 0)], ["Net $", (r) => n(r.net_pnl, 0)], ["Mean R", (r) => n(r.mean_r, 3)],
      ["PF", (r) => n(r.profit_factor)], ["Sharpe", (r) => n(r.sharpe_daily_ann)], ["Max DD $", (r) => n(r.max_drawdown_usd, 0)],
      ["Win %", (r) => r.win_rate == null ? "—" : (r.win_rate * 100).toFixed(1)], ["Trades/day", (r) => n(r.trades_per_day)], ["Mean R 2x costs", (r) => n(r.r2, 3)]], sys.filter((r) => r.trades !== undefined))}
    <p class="muted">$10,000 per trade, costs included. Matched-random filter: observed mean R ${n(mr.observed_mean_r, 3)} vs random ${n(mr.random_mean_r, 3)} (p = ${n(mr.p_value, 3)}).</p></div>
  <div class="card"><h2>By year (mean R)</h2>${table([["Year", (y) => esc(y)], ...["strategy_only", "confirm", "ai_only"].map((k) => [label[k], (y) => n(((yrs[k] || {})[y] || {}).mean_r, 3)])], years)}</div>
  <div class="card"><h2>Confidence calibration (out of sample)</h2>
    <p class="muted">Score = setup quality (0-100), NOT a probability. Brier ${n(cal.oos_brier, 4)} vs base rate ${n(cal.oos_brier_base_rate, 4)} (lower is better).</p>
    ${table([["Predicted win %", (r) => esc(r.bin)], ["Trades", (r) => n(r.n, 0)], ["Predicted", (r) => n(r.predicted * 100, 1)], ["Observed", (r) => n(r.observed * 100, 1)]], cal.reliability || [])}</div>
  <div class="card"><h2>Frozen MNQ champion as a filter test</h2>
    <p class="muted">${esc(ch.note || "")}</p>
    ${table([["Set", (r) => esc(r[0])], ["Trades", (r) => n(r[1].trades, 0)], ["Mean R", (r) => n(r[1].mean_r, 3)], ["Net $", (r) => n(r[1].net_usd, 0)], ["Sharpe", (r) => n(r[1].sharpe_daily_ann)], ["Max DD $", (r) => n(r[1].max_drawdown_usd, 0)]],
      ch.baseline_2018_2026 ? [["Champion as is", ch.baseline_2018_2026], ["With AI confirmation", ch.confirm_2018_2026]] : [])}</div>
  <div class="card"><h2>Live recommendations (latest first)</h2>
    ${table([["Time", (r) => esc((r.ts || "").slice(5, 16))], ["Symbol", (r) => esc(r.symbol)], ["Strategy", (r) => esc(r.strategy)], ["AI", (r) => `<span class="${r.ai_action === "NO_TRADE" ? "neg" : "pos"}">${esc(r.ai_action)}</span>`],
      ["Score", (r) => n(r.score, 1)], ["Win prob", (r) => r.probability == null ? "uncalibrated" : (r.probability * 100).toFixed(0) + "%"], ["Entry/Stop/Target", (r) => `${n(r.entry)} / ${n(r.stop)} / ${n(r.target)}`], ["R:R", (r) => n(r.rr)],
      ["Engine", (r) => esc(r.engine_status)], ["Why", (r) => esc((r.reasons || []).slice(0, 2).join("; "))]], recs.slice(0, 60))}</div>
  <div class="card"><h2>Daily activity</h2>${table([["Day", (r) => esc(r.day)], ["Signals", (r) => n(r.signals, 0)], ["AI buy", (r) => n(r.ai_buy, 0)], ["AI no-trade", (r) => n(r.ai_no_trade, 0)], ["Executed", (r) => n(r.executed, 0)]], d.daily || [])}</div>
  <div class="card"><h2>Market regime and patterns</h2>${table([["Symbol", (s) => esc(s.symbol)], ["Regime", (s) => esc(s.regime)], ["5m", (s) => esc(((s.timeframes || {})["5m"] || {}).trend || "—")],
      ["1h", (s) => esc(((s.timeframes || {})["1h"] || {}).trend || "—")], ["Daily", (s) => esc(((s.timeframes || {})["1d"] || {}).trend || "—")],
      ["Events", (s) => esc([...(((s.timeframes || {})["5m"] || {}).events || []), ...(s.candles || []), ...(s.chart_patterns || []), ...(s.volume_anomalies || [])].join(", ") || "—")]], snaps)}</div>`;
}

const renderers = {bot: renderBot, chartai: renderChartAI, overview: renderOverview, daytrade: renderDaytrade, books: renderBooks, scanner: renderScanner, positions: renderPositions, guardian: renderGuardian,
  tournament: renderTournament, research: renderResearch, trades: renderTrades, reports: renderReports, system: renderSystem, control: renderControl};
// A tab that fails to load shows the reason instead of a blank page, and keeps retrying every 15 seconds.
const reported = new Set();
function reportProblem(tab, message) {  // tell the server, so a broken dashboard shows up in the health report
  const key = tab + ":" + message; if (reported.has(key)) return; reported.add(key);
  fetch("/api/client_error", {method: "POST", credentials: "same-origin",
    headers: {"Content-Type": "application/json", "X-Requested-With": "quant-trader"},
    body: JSON.stringify({tab, message: String(message).slice(0, 400)})}).catch(() => {});
}
function showTabError(tab, e) {
  const el = $("#" + tab); if (!el) return;
  reportProblem(tab, e && e.message ? e.message : e);
  el.innerHTML = `<div class="card"><h2>This section could not load</h2><p class="neg">${esc(e && e.message ? e.message : e)}</p>
    <p class="muted small">Retrying automatically every 15 seconds. Other tabs may still work.</p>
    <div class="row"><button class="btn" id="retryTab">Retry now</button></div></div>`;
  const b = $("#retryTab"); if (b) b.onclick = () => refresh();
}
async function refresh() {
  const tab = current;
  try {
    await renderers[tab](); if (tab !== "system") renderSystemDot();
    const el = $("#" + tab);  // rendered but nothing visible = the "blank screen" case: report it
    if (tab === current && el && !$("#app").classList.contains("hidden") && el.getBoundingClientRect().height < 40) reportProblem(tab, "tab rendered blank");
  }
  catch (e) { if (e.message !== "auth") { console.warn(e); showTabError(tab, e); } }
}
window.addEventListener("error", (ev) => { if (!$("#app").classList.contains("hidden")) showTabError(current, ev.error || ev.message); });
window.addEventListener("unhandledrejection", (ev) => { if (!$("#app").classList.contains("hidden") && ev.reason?.message !== "auth") showTabError(current, ev.reason); });
async function renderSystemDot() { try { const h = await fetch("/api/health"); $("#botStatus").className = "dot " + (h.ok ? "ok" : "bad"); } catch (e) {} }
setInterval(() => { if (!$("#app").classList.contains("hidden") && current !== "control" && $("#modal").classList.contains("hidden")) refresh(); }, 15000);
// signed in already -> open the app; a server error (not a sign-in problem) opens the app with the error shown
api("/api/overview").then(() => { showApp(); refresh(); })
  .catch((e) => { if (e.message === "auth") return; showApp(); showTabError(current, e); });

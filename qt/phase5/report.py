"""Phase 5 report (Markdown + PDF).  python -m qt.phase5.report OUT_DIR"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from qt.complement.report import md_to_pdf
from qt.phase4.report import m, p, table

D = Path('data/phase5')


def J(name):
    return json.loads((D / name).read_text())


def build():
    pr = J('proxy_results.json')['QQQ']; sm = J('proxy_QQQ_sims.json'); rc = J('real_check.json')
    cr = {s: J(f'criteria_proxy_QQQ_{s}.json') for s in ('optimistic', 'baseline', 'conservative')}
    na = json.loads(Path('data/phase4/noise_audit.json').read_text())
    g = rc['gap']; rb = rc['real_bars']; wf = pr['walk_forward']; rn = pr['random']; bd = pr['breakdowns']
    cb = {s: sm[s]['combine'] for s in sm}
    L = []
    A = L.append
    A('# Topstep 50K Phase 5: independent validation of Noise')
    A('Research only, Dec 20 2026. Every $ figure is per 1 MNQ at today\'s contract value unless stated. Scenarios: '
      '**optimistic** = modelled spread and commission only; **baseline** = +1 tick slippage and -$6 per trade (half the '
      'measured real-MNQ gap); **conservative** = +2 ticks, +2 ticks on stops and -$15 per trade (the measured gap '
      'plus slippage).')

    A('## 1. Executive summary')
    A('* **Real-futures history could not be tested.** QuantConnect, the only free source of long NQ/MNQ history, '
      'would not run in your browser, so this phase is built on the QQQ proxy (2016-2026), 39 trades on real TopstepX '
      'MNQ bars (Oct 27-Dec 18) and 5 live Combine trades. Sections 2-3 say exactly what that leaves unproven.')
    A(f"* **Noise still has an edge on the proxy after realistic costs:** {m(pr['optimistic']['all']['mean'], 2)} per "
      f"trade optimistic, {m(pr['baseline']['all']['mean'], 2)} baseline, {m(pr['conservative']['all']['mean'], 2)} "
      f"conservative (2016-26, {pr['baseline']['all']['n']} trades). It beats random direction in "
      f"{rn['beats']} of {rn['runs']} runs and all {wf['cells']} nearby settings are profitable.")
    A(f"* **On real MNQ bars the last two months were strongly positive** ({rb['trades']} trades, "
      f"{m(rb['net'])}, {m(rb['mean'])}/trade, 90% range {m(rb['mean_ci90'][0])} to {m(rb['mean_ci90'][1])}), and live "
      f"Combine fills matched the real-bar replay ({m(rc['live_per_mnq_total'])} live vs {m(rc['replay_per_mnq_total'])} "
      f"replay per MNQ over {rc['live_trades']} trades). Two months is far too short to prove an edge.")
    b, c = cb['baseline']['all'], cb['conservative']['all']; o = cb['optimistic']['all']
    A(f"* **Combine (fresh, 1 MNQ):** pass {p(o['pass_'])} / {p(b['pass_'])} / {p(c['pass_'])} "
      f"(optimistic / baseline / conservative), fail {p(o['fail'])} / {p(b['fail'])} / {p(c['fail'])}, median "
      f"{o['median_days']:.0f}-{c['median_days']:.0f} sessions; passing within 10 sessions is under 1%.")
    a5 = {s: sm[s]['accounts_keep2500']['5'] for s in sm}
    A(f"* **Five copied funded accounts:** median net {m(a5['optimistic']['net_per_month_p50'])} / "
      f"{m(a5['baseline']['net_per_month_p50'])} / {m(a5['conservative']['net_per_month_p50'])} per month over two years; "
      f"$5,000/month in 0% of histories. The whole income case depends on the real-vs-proxy gap, which is still unmeasured.")
    A('* **Recommendation: continue Noise unchanged at 1 MNQ; no production change.** Judge at 20, 40 and 100 live trades '
      'with the thresholds in section 10. **Production was not modified** (section 11).')

    A('## 2. Actual MNQ futures validation')
    A(f"Real TopstepX MNQ 1-minute bars exist only from about Oct 20 2026 (TopstepX keeps ~2 months). On "
      f"{rb['first']} to {rb['last']}: {rb['trades']} trades, net {m(rb['net'])}, {m(rb['mean'])}/trade, win "
      f"{p(rb['win'])}, PF {rb['pf']}. Bootstrap 90% range of the mean {m(rb['mean_ci90'][0])} to "
      f"{m(rb['mean_ci90'][1])}; chance the true mean is <= 0 about {p(rb['p_mean_le_0'])}. This is a hot stretch for "
      'Nasdaq trends; the proxy on the same sessions was also far above its long-run average, so this sample says '
      'the code and data agree, not that the long-run edge is proven.')
    A('**What is still missing:** multi-year MNQ (2019+) and NQ (2009+) futures results, real roll behaviour over many '
      'quarters, and futures-specific VWAP/volume effects across regimes. Free routes tried: QuantConnect (browser '
      'failure, not pursued further), TopstepX (2 months only), Yahoo (60 days of 5-minute bars), IBKR paper (expired '
      'contracts need a data subscription: not bought), Dukascopy CFDs (blocked from the cloud; also not futures).')

    A('## 3. Historical NQ validation')
    A('Not done: no free source of NQ minute history could be run. The algorithm is written and tested '
      '(qt/phase5/qc_noise.py: real contracts, raw prices, same-contract bands, volume-based roll, matches our engine '
      'trade-for-trade on QQQ) and can be run later on any machine where QuantConnect works. Until then, every '
      'pre-2026 number in this report is the QQQ proxy.')

    A('## 4. QQQ proxy versus actual futures')
    A(f"Matched comparison, Oct 27-Dec 18 ({g['n_real']} real vs {g['n_proxy']} proxy trades, {g['matched']} same signal):")
    A(table(['Cause', '$ over 39 trades', 'Per trade', 'Kind'], [
        ['Contract valuation (proxy at today\'s value)', m(g['component_notional_convention']), m(g['component_notional_convention'] / 39, 2), 'accounting, not real'],
        ['Same trade, same exit, different price path (QQQ vs MNQ, VWAP/band)', m(g['component_same_trade_price_path']), m(g['component_same_trade_price_path'] / 27, 2) + ' (27 trades)', 'proxy'],
        ['Different exit minute (band/VWAP crossing differs)', m(g['component_exit_timing']), m(g['component_exit_timing'] / 9, 2) + ' (9 trades)', 'proxy'],
        ['Signal in one feed only (missed / extra trades)', m(g['component_unmatched']), '-', 'proxy'],
        ['Total', m(g['gap_total']), m(g['gap_total'] / 39, 2), '']]))
    A(f"Execution (live vs real-bar replay, {rc['live_trades']} Combine trades): live {m(rc['live_per_mnq_total'])} vs "
      f"replay {m(rc['replay_per_mnq_total'])} per MNQ. Entries matched the signal minute; Thursday's entry was 13 points "
      'better than the signal price. Monday\'s second trade differs because Topstep\'s $1,000 daily-loss liquidation '
      'closed it (3 MNQ at the time). So: **the gap is a proxy-data effect, not an execution effect.** Commissions are '
      'the same in both ($1.22 MNQ round turn, TopstepX). Filling one minute late costs about $2 per trade over 2016-26 '
      'and about $8 per trade in 2024-26 on the proxy (Phase 4), so fill speed matters more than commission.')
    A('Over many trades the signal differences should average out, but that cannot be shown without long futures '
      'history; hence the baseline and conservative haircuts.')

    A('## 5. Existing Combine forward testing')
    A(table(['Date', 'Size', 'Live (booked)', 'Live per MNQ', 'Real-bar replay per MNQ', 'Note'],
            [[r['date'], r['n'], m(r['live'], 2), m(r['live_per_mnq'], 2), m(r['replay_per_mnq'], 2), r['note']] for r in rc['live']]))
    A('Balance $50,018.02 after Dec 18 (4 trading days, best day $829.76, MLL $48,018.02 trailing). 5 trades so far: '
      'the 20-trade review is preliminary by design. Reconcile each Friday with '
      '`python -m qt.phase4.forward_log` and the thresholds in section 10.')

    A('## 6. Updated Combine pass probabilities (fresh $50K, 1 MNQ, every start date 2016-2025, 250-session limit)')
    rows = []
    for s in ('optimistic', 'baseline', 'conservative'):
        for per in ('all', '2016-2018', '2019-2022', '2023-2025'):
            x = cb[s].get(per)
            if not x:
                continue
            rows.append([s if per == 'all' else '', per, p(x['pass_']), p(x['fail']), f"{x['median_days']:.0f}",
                         f"{x['mean_days_pass']:.0f}", p(x['pass_10']), p(x['pass_20']), p(x['pass_30']), p(x['pass_60']),
                         p(x['pass_90']), m(x['cost_per_pass'])])
    A(table(['Scenario', 'Starts', 'Pass', 'Fail', 'Median', 'Mean', '<=10', '<=20', '<=30', '<=60', '<=90', 'Fees per pass'], rows))
    A('Fees: $85 + $14.50 API per month, $95 per reset (your path). Max loss limit: every failure in the table is a '
      'breach of the $2,000 trailing MLL (the $1,000 daily limit only ends the day). Consistency: the simulator raises '
      'the target to best day / 0.55 when one day is too large, as Topstep does, so it delays a pass but never fails one.')

    A('## 7. Funded survival and payouts (one XFA, $2,000 cap scenario, after API fee)')
    rows = []
    for s in ('optimistic', 'baseline', 'conservative'):
        for pol, key in (('withdraw immediately', 'xfa_immediate'), ('keep $2,500 first', 'xfa_keep2500')):
            x = sm[s][key]
            rows.append([s, pol] + [f"{p(x[k]['alive'])} / {m(x[k]['net_p50'])}" for k in ('3m', '6m', '12m', '24m')])
    A(table(['Scenario', 'Payout policy', '3 months alive / median net', '6 months', '12 months', '24 months'], rows))
    A('After the first payout the MLL is $0, so whatever is withdrawn is no longer a cushion. Withdrawing immediately '
      'pays sooner but the account rarely lives past six months; keeping $2,500 first earns more over 12-24 months in '
      'every scenario. Payout caps ($2,000 / $4,000 / $5,000 on different Topstep pages) do not bind at 1 MNQ.')

    A('## 8. One to five account income (two years, accounts copy the same trades, keep $2,500 policy)')
    rows = []
    for s in ('optimistic', 'baseline', 'conservative'):
        for n in ('1', '2', '3', '4', '5'):
            x = sm[s]['accounts_keep2500'][n]
            rows.append([s if n == '1' else '', n, m(x['cost_mean']), m(x['net_p50']), m(x['net_per_month_p50']),
                         f"{m(x['net_p5'])} / {m(x['net_p95'])}", p(x['p_net_loss']), p(x['p_net_month_ge_1000']),
                         p(x['p_net_month_ge_2500']), p(x['p_net_month_ge_5000']), f"{x['multi_fail_days_mean']:.1f}"])
    A(table(['Scenario', 'Accounts', 'Fees 2 yr', 'Net 2 yr median', '$/month median', 'p5 / p95', 'P(loss)',
             '>= $1k/mo', '>= $2.5k/mo', '>= $5k/mo', 'Days with 2+ breaches'], rows))
    A('Copied accounts are one bet repeated: they pass together and break together, so more accounts scale both the '
      'income and the loss. With immediate withdrawals (baseline) the 5-account median falls to '
      f"{m(sm['baseline']['accounts_immediate']['5']['net_per_month_p50'])}/month with a "
      f"{p(sm['baseline']['accounts_immediate']['5']['p_net_loss'])} chance of a two-year loss. Pre-tax; Back2Funded not "
      'used; a Live Funded call-up would end the bot (no API on Live) and is not modelled.')

    A('## 9. Remaining weaknesses and uncertainties')
    A('* No multi-year real futures test (sections 2-3). The proxy-vs-futures gap over years is the largest unknown.')
    A(f"* Statistical strength is moderate: proxy day t {pr['baseline']['all']['day_t']} baseline; deflated Sharpe "
      f"~{na['deflated_sharpe']['all']['N50_conservative_var']['dsr']:.2f} counting ~50 Noise variants, much lower if every "
      'project-wide test is counted (Phase 4).')
    A(f"* Weak years exist: proxy 2016 {m(bd['year']['2016']['mean'])}, 2019 {m(bd['year']['2019']['mean'])}, 2025 "
      f"{m(bd['year']['2025']['mean'])} per trade (baseline). Low-volatility periods earn little "
      f"({m(bd['vol']['low']['mean'])} vs {m(bd['vol']['high']['mean'])} in high volatility).")
    A('* Midday checks (12:00, 13:00, 14:00) lose on the proxy, but removing them failed Phase 4\'s validation.')
    A('* One-minute execution lateness matters; the bot must keep filling within the minute.')
    A(f"* Early live results are noisy: even with the baseline edge, a 20-trade stretch ends negative "
      f"{p(cr['baseline']['20_trades']['p_sum_negative'])} of the time, 40 trades {p(cr['baseline']['40_trades']['p_sum_negative'])}, "
      f"100 trades {p(cr['baseline']['100_trades']['p_sum_negative'])}.")
    A('* Topstep rule pages conflict on payout caps and reserve unlocks; LFA call-up timing is Topstep\'s choice.')

    A('## 10. Recommended next steps and decision criteria')
    bl = cr['baseline']; cs = cr['conservative']
    A(table(['Decision', 'Objective trigger (1 MNQ, live trades)'], [
        ['Continue unchanged', f"No reconciliation fault and the running total stays above the baseline 10th percentile "
                               f"({m(bl['20_trades']['sum_p10'])} at 20 trades, {m(bl['40_trades']['sum_p10'])} at 40, "
                               f"{m(bl['100_trades']['sum_p10'])} at 100)."],
        ['Investigate', f"Any SIDE / MISSED / EXTRA flag, live minus replay worse than -$25/trade on average over 10 trades, "
                        f"total below the baseline 5th percentile ({m(bl['20_trades']['sum_p5'])} / {m(bl['40_trades']['sum_p5'])} / "
                        f"{m(bl['100_trades']['sum_p5'])}), or drawdown above its 95th percentile "
                        f"({m(bl['20_trades']['maxdd_p95'])} / {m(bl['40_trades']['maxdd_p95'])} / {m(bl['100_trades']['maxdd_p95'])})."],
        ['Recommend a pause (you decide)', f"Execution fault (unprotected or duplicate position, wrong contract), a Topstep rule/API "
                                           f"change, drawdown above the 99th percentile ({m(bl['40_trades']['maxdd_p99'])} at 40 trades), "
                                           f"{cr['baseline']['consec_losses_100_trades_p99']}+ losses in a row, or a 100-trade total below "
                                           f"the conservative 5th percentile ({m(cs['100_trades']['sum_p5'])}). The automatic $48,400 "
                                           'checkpoint stays as it is.'],
        ['Production improvement', 'Only a change that passes the Phase 4 promotion rule AND 20+ forward shadow trades, '
                                   'then your explicit approval.'],
        ['Add funded accounts', 'Combine passed; 40+ live trades with live-vs-replay gap no worse than -$5/trade; the first '
                                'XFA has paid out once with $2,500 kept; add one copy at a time.']]))
    A('Next: keep the bot as it is; Friday reconciliation each week; if QuantConnect works later on another browser or '
      'computer, run qt/phase5/qc_noise.py once and this report re-runs on real futures (`python -m qt.phase5.analyze '
      'RESULTS.json`).')

    A('## 11. Production confirmation')
    A('The Topstep bot, its Noise configuration (frozen 2026-12-02), 1 MNQ size, execution logic, risk controls, '
      'account connection and the Combine were **not modified, stopped or restarted**, and nothing on your Mac was accessed in Phase 5. All '
      'work ran in the cloud research environment (branch claude/project-thread-1u7ac0, qt/phase5/). Nothing was '
      'purchased.')
    return '\n\n'.join(L)


def main(out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    md = build()
    (out / 'PHASE5_REPORT.md').write_text(md)
    Path('docs/phase5').mkdir(parents=True, exist_ok=True)
    Path('docs/phase5/PHASE5_REPORT.md').write_text(md)
    md_to_pdf(md, out / 'Phase5_Noise_Validation_2026-12-20.pdf', title='Topstep 50K Phase 5')
    print(out)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '/mnt/project-files/quant-trader/phase5-2026-12-20/')

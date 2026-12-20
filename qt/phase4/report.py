"""Phase 4 report (Markdown + PDF) from the JSON/CSV results in data/phase4.

python -m qt.phase4.report OUT_DIR
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from qt.complement.report import md_to_pdf

D = Path('data/phase4')


def J(name):
    return json.loads((D / name).read_text())


def m(x, d=0):
    if x is None or x != x:
        return '-'
    x = round(float(x), d) + 0.0
    return f'-${abs(x):,.{d}f}' if x < 0 else f'${x:,.{d}f}'


def p(x):
    return '-' if x is None or x != x else f'{100 * float(x):.0f}%'


def table(head, rows):
    out = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    out += ['| ' + ' | '.join(str(c) for c in r) + ' |' for r in rows]
    return '\n'.join(out)


def build():
    g = J('gap_decomposition.json'); na = J('noise_audit.json'); tt = J('timetopass.json'); tt12 = J('timetopass_h12.json')
    fu = J('funded.json'); fu12 = J('funded_h12.json'); k6 = J('k6_newsplit.json'); d5 = J('davey5_newsplit.json')
    cdev = pd.read_csv(D / 'complements_dev.csv')
    per = na['periods']; st = na['stress']; wf = na['walk_forward']; bs = na['bootstrap']; ds = na['deflated_sharpe']
    rd = na['random_direction']; bd = na['breakdowns']; la = na['lookahead']
    L = []
    A = L.append
    A('# Topstep 50K Phase 4: Noise validated again, no complement found')
    A('Research only, Dec 20 2026. Production (Noise, 1 MNQ, frozen config) was not touched. $ are per 1 MNQ, net of '
      'modelled costs, unless stated. Topstep only (no Lucid, scalping or Kalshi).')

    A('## 1. Executive summary')
    A(f"* **Keep Noise unchanged at 1 MNQ.** Nothing tested in Phase 4 met the pre-registered promotion rule: 0 of 67 new "
      f"complement rules, 0 of {k6['cells']} Davey K6 cells, 0 of {d5['cells']} Davey 'five entries' cells and 0 of 6 "
      f"time-to-pass changes.")
    A(f"* **Noise itself holds up.** It has no look-ahead (two perturbation tests), beats a coin-flip-direction version "
      f"of itself in 300 of 300 runs, survives tripled costs ({m(st['cost_x3']['all']['mean'])}/trade), and every one of "
      f"the {wf['cells']} nearby stop/target/VWAP settings is profitable overall and in 2024-26. Bootstrap 90% range for "
      f"2024-26: {m(bs['test']['block10']['ci90'][0])} to {m(bs['test']['block10']['ci90'][1])} per day.")
    A(f"* **The biggest open risk is the real-vs-simulated gap, not the strategy.** Live/real-bar results run about "
      f"$12-19 per trade below the QQQ simulation (not statistically significant yet). At a $12 haircut the Combine "
      f"pass rate drops from {p(tt['states']['fresh']['dev']['B0 baseline 1 MNQ']['pass_'])} to "
      f"{p(tt12['states']['fresh']['dev']['B0 baseline 1 MNQ']['pass_'])} (2016-21 starts) and from "
      f"{p(tt['states']['fresh']['test']['B0 baseline 1 MNQ']['pass_'])} to "
      f"{p(tt12['states']['fresh']['test']['B0 baseline 1 MNQ']['pass_'])} (2024-25 starts).")
    f5 = fu['five']['5 parallel, keep $2,500, cap $2,000']; f512 = fu12['five']['5 parallel, keep $2,500, cap $2,000']
    A(f"* **Five accounts copy the same trades, so they pass and fail together.** Median net income over two years "
      f"(after all fees) is {m(f5['net_per_month_p50'])}/month on 2016-24 history, {m(f5['since_2022']['net_per_month_p50'])}/month "
      f"for starts since 2022, and {m(f512['since_2022']['net_per_month_p50'])}/month with the $12 haircut "
      f"(chance of a net loss {p(f512['since_2022']['p_net_loss'])}). $5,000/month was reached in 0% of histories.")
    A('* **Next action:** no production change. Keep 1 MNQ, keep logging every live fill, and judge at 20 and then 40 '
      'live trades whether the real-vs-sim gap is closer to $0 or to $15 per trade. That number decides whether the '
      'funded plan pays.')

    A('## 2. Data quality and execution audit')
    A('**Free data available (nothing bought):**')
    A(table(['Source', 'What', 'Limit / cost'], [
        ['QQQ / SPY 1-min (Alpaca SIP)', '2016-2026, all tests', 'proxy, not futures; used x41 for MNQ'],
        ['TopstepX MNQ 1-min (bot login)', 'real MNQ bars', 'only ~2 months kept (Oct 20 on); weekly pull grows it'],
        ['Yahoo MNQ/MES/NQ/ES', '5-min 60 days, 60-min 2 yr', 'on the Mac; continuous contract'],
        ['IBKR paper (TWS API)', 'expired futures up to 2 yr', 'may need a data subscription (not bought)'],
        ['QuantConnect free tier (AlgoSeek)', 'NQ/MNQ tick-minute from 2009', 'needs your free sign-up; runs in their cloud'],
        ['Dukascopy CFD', 'USA100 bid/ask', 'cloud blocked (HTTP 429); Mac fetch slow'],
        ['HistData NSXUSD', '24h index CFD', 'clock bug: NY time 2017-18, London-5h from 2019'],
        ['Bid/ask volume (order flow)', '-', 'not available free: order-flow ideas untestable']]))
    A(f"**Real MNQ vs simulation (Oct 27-Dec 18, {g['n_real']} real-bar trades vs {g['n_proxy']} simulated, "
      f"{g['matched']} same signal):** real {m(g['real_total'])} vs simulated {m(g['proxy_total'])}, gap "
      f"{m(g['gap_total'])}. Split: the simulation values every trade at today's contract value "
      f"({m(g['component_notional_convention'])}); same trade, same exit, price path "
      f"({m(g['component_same_trade_price_path'])}, median {m(g['same_exit_median_diff'], 2)} per trade); different exit "
      f"minute ({m(g['component_exit_timing'])}); signals that fired in one feed but not the other "
      f"({m(g['component_unmatched'] if 'component_unmatched' in g else g['gap_total'] - g['component_notional_convention'] - g['component_same_trade_price_path'] - g['component_exit_timing'])}). "
      'So fills and slippage are not the problem; QQQ and MNQ sometimes cross the band threshold on different sides, '
      'which is noise that averages out over many trades but is large over 39.')
    A('Live Combine fills (Dec 14-18) matched the simulated entries; Thursday real $829.76 vs simulated $846. A one-minute '
      f"execution delay costs {m(st['base']['test']['mean'] - st['delay_1min']['test']['mean'])}/trade in 2024-26 "
      f"({m(st['delay_1min']['test']['mean'])} vs {m(st['base']['test']['mean'])}), so the bot must keep filling within the minute.")
    A(table(['Cost scenario', '2016-26 $/trade', '2024-26 $/trade', '2024-26 t'], [
        ['Modelled costs'] + [m(st['base']['all']['mean'], 2), m(st['base']['test']['mean'], 2), st['base']['test']['t']],
        ['Costs x2'] + [m(st['cost_x2']['all']['mean'], 2), m(st['cost_x2']['test']['mean'], 2), st['cost_x2']['test']['t']],
        ['Costs x3'] + [m(st['cost_x3']['all']['mean'], 2), m(st['cost_x3']['test']['mean'], 2), st['cost_x3']['test']['t']],
        ['Fill 1 min late'] + [m(st['delay_1min']['all']['mean'], 2), m(st['delay_1min']['test']['mean'], 2), st['delay_1min']['test']['t']],
        ['Fill 2 min late'] + [m(st['delay_2min']['all']['mean'], 2), m(st['delay_2min']['test']['mean'], 2), st['delay_2min']['test']['t']]]
        + [[f'Haircut ${h}/trade', m(st[f'haircut_{h}']['all']['mean'], 2), m(st[f'haircut_{h}']['test']['mean'], 2),
            st[f'haircut_{h}']['test']['t']] for h in (5, 10, 15, 20)]))

    A('## 3. Updated Noise performance (independent audit)')
    A('Rules (from code): 14-day average move by minute = band width; bands from the higher/lower of open and prior close; '
      'checks every 30 min 10:00-15:30 ET; enter on a close outside the band on the VWAP side, fill next minute; stop 2 '
      'band widths, target 3, exit when price is back inside the band or across VWAP at a check, flat at the close. '
      'Mechanism: after a move bigger than the normal intraday noise, index futures tend to keep going into the close '
      '(published intraday-momentum effect), so it earns on trend days and pays small losses on range days.')
    A(table(['Period', 'Trades', '$/trade', 'Win', 'PF', 'Day t'], [[k.upper(), v['n'], m(v['mean'], 2), p(v['win']), v['pf'], v['day_t']]
                                                         for k, v in per.items()]))
    A(f"* Look-ahead: prices after Jan 1 2021 scrambled -> all {la['future_sessions_perturbed']['trades_before_cut']} earlier "
      f"trades identical; bars after 11:30 replaced by noise -> all {la['bars_after_1130_perturbed']['entries_by_1130']} "
      f"earlier entries identical. **No look-ahead.**")
    A(f"* Random direction (same times, stops, targets; 300 runs): real {m(rd['all']['real'], 2)} vs random mean "
      f"{m(rd['all']['random_mean'], 2)}, best 5% {m(rd['all']['random_p95'], 2)} -> p < 0.003 (2024-26: "
      f"{m(rd['test']['real'], 2)} vs {m(rd['test']['random_mean'], 2)}).")
    A(f"* Walk-forward (stop/target/VWAP re-picked each year from 18 settings, 2018-26): {m(wf['wf_2018_2026']['mean'], 2)}/trade "
      f"vs frozen champion {m(wf['champion_2018_2026']['mean'], 2)}. The yearly pick never chose the champion, yet all 18 "
      f"settings are profitable, so the edge is a broad plateau, not a tuned point.")
    A(f"* Deflated Sharpe (annual Sharpe {ds['all']['annual_sr']}): probability the edge is real after N tries "
      f"= {ds['all']['N50_conservative_var']['dsr']:.2f} at N=50, {ds['all']['N1000_conservative_var']['dsr']:.2f} at N=1,000, "
      f"{ds['all']['N60000_conservative_var']['dsr']:.2f} at N=60,000 (conservative spread). Counting every one of the "
      f"~{ds['ledger_total']:,} configurations tested project-wide on all instruments is the harshest view; most were "
      'unrelated strategies, and Noise was picked in early December from a few dozen variants, so N~50 is the fair figure.')
    yr = bd['year']
    A('**By year ($/trade):** ' + ', '.join(f"{y} {m(v['mean'])}" for y, v in yr.items()) + '. Weak years: 2016, 2019, 2025.')
    ck = bd['check']
    A('**By check time:** ' + ', '.join(f"{k} {m(v['mean'])}" for k, v in ck.items()) +
      '. 10:00 and 15:00 carry the most; 12:00/13:00/14:00 are negative overall, but skipping them failed the '
      'pre-registered test (section 6).')
    A(f"**Direction:** long {m(bd['direction']['long']['mean'])}, short {m(bd['direction']['short']['mean'])}. "
      f"**Volatility (prior 20 days):** low {m(bd['vol']['low']['mean'])}, mid {m(bd['vol']['mid']['mean'])}, high "
      f"{m(bd['vol']['high']['mean'])}. **Prior-day range type:** trendy {m(bd['prior_day_trendiness']['high']['mean'])}, "
      f"choppy {m(bd['prior_day_trendiness']['low']['mean'])}. **Same-day (hindsight):** trend days "
      f"{m(bd['same_day_trendiness_ex_post']['high']['mean'])}, range days {m(bd['same_day_trendiness_ex_post']['low']['mean'])}. "
      f"**News:** NFP {m(bd['news']['NFP']['mean'])}, CPI {m(bd['news']['CPI']['mean'])}, FOMC {m(bd['news']['FOMC']['mean'])} "
      f"(none significant). **Gap size:** small {m(bd['gap']['low']['mean'])}, large {m(bd['gap']['high']['mean'])}.")
    A('What makes Noise lose is the range day, which cannot be known in the morning; no pre-trade filter tested here '
      'removes those days without also removing trend days.')

    A('## 4. External strategy findings')
    A('The four videos that could not be read on Dec 19 were identified (YouTube title lookup): D_P_XqB5nHs "My 5 Favorite '
      'Algo Trading Strategy Entries", kBW7-p2DMVU "7 Ways To Algo Trade The Mini S&P", 4-6UlIOhnsw "Algo Crude Oil '
      'Strategy", 4FBUZNGCf1E "Algo Trading - Walkforward Testing" (all Kevin Davey). The videos themselves stay '
      'unreadable from here (YouTube blocks automated access). For the first, a written summary of the same five '
      'entries exists (prorealcode forum); rules were taken from it, not invented. The crude-oil video is outside MNQ '
      '(MCL was rejected Dec 13); the walk-forward video is a method, already used here; the "7 ways" rules are unknown.')
    b5 = d5['best_dev']
    A(f"* Davey 'five entries': entry 4 = highest-close breakout and entry 2 = fixed-time range breakout were already rejected "
      f"(K7, ORB). Entries 1 (momentum + big range), 3 (low-volume reversal) and 5 (dueling momentum): 0 of {d5['cells']} "
      f"pass on 2016-21; best {b5['cfg']} t {b5['dev_t']:.2f}, then {m(b5['val_mean'])}/trade in 2022-23. Low-volume "
      'reversal loses in every setting.')
    bk = k6['best_dev']
    A(f"* Davey K6 (30-min ADX stop-and-reverse), re-run on the new split: 0 of {k6['cells']} pass (best 2016-21 t "
      f"{bk['dev_t']:.2f} misses the multiple-testing bar); that cell made {m(bk['val_mean'])}/trade in 2022-23 and "
      f"{m(bk['test_mean'])} in 2024-26 (t {bk['test_t']:.2f}). Stays exploratory: worth watching, not trading.")
    A('* Robot Wealth and MatFinOg: no change from Dec 19 (no free bid/ask volume for MatFinOg; Robot Wealth seasonality rejected).')

    A('## 5. Complementary strategy results')
    A('Five new families built to make money when Noise does not (failed breakouts, quiet-day reversion to VWAP, '
      'MNQ-MES divergence, value-area 80% rule, failed opening drive), each on MNQ and MES: 67 settings, developed on '
      '2016-21 only. Gate: multiple-testing pass, 100+ trades, PF 1.10+, t 2+.')
    fam = cdev.groupby('fam').agg(n=('name', 'size'), best_t=('dev_t', 'max'), pos=('dev_mean', lambda s: int((s > 0).sum())))
    names = {'C1': 'Failed band breakout', 'C2': 'Quiet-morning VWAP reversion', 'C3': 'MNQ-MES divergence',
             'C4': 'Value-area 80% rule', 'C5': 'Failed opening drive'}
    A(table(['Family', 'Settings', 'Profitable', 'Best t', 'Result'],
            [[names[f], int(r['n']), int(r['pos']), f"{r['best_t']:.2f}", 'REJECT'] for f, r in fam.iterrows()]))
    A('No setting passed, so 2022-23 and 2024-26 were never opened for these rules (they stay unused for future ideas). '
      'Fading Noise\'s own failed breakouts loses: when the move fails, Noise already exits at the next check.')

    A('## 6. Combine pass probability and timing')
    A('Fresh $50K Combine, 1 MNQ, every historical start date, 250-session limit; fees on your path ($85 + $14.50 API '
      'per month, $95 reset).')
    rows = []
    for lab, nm in (('dev', '2016-21'), ('val', '2022-23'), ('test', '2024-25')):
        b = tt['states']['fresh'][lab]['B0 baseline 1 MNQ']; b12 = tt12['states']['fresh'][lab]['B0 baseline 1 MNQ']
        rows.append([nm, p(b['pass_']), p(b['fail']), b['median_days'], p(b['pass_10']), p(b['pass_20']), p(b['pass_30']),
                     p(b['pass_60']), p(b['pass_90']), m(b['cost_per_pass']), f"{p(b12['pass_'])} / {p(b12['fail'])}"])
    A(table(['Starts', 'Pass', 'Fail', 'Median days', '<=10', '<=20', '<=30', '<=60', '<=90', 'Fees per pass',
             'Pass/fail at -$12'], rows))
    A('Passing within 5 sessions: 0% in every period; within 10: about 1%. A fast pass is not something Noise at 1 MNQ does. '
      'The 2024-25 row is lower than the 65-67% quoted before because each start now needs a full 250-session future '
      '(so starts end in Dec 2025) and 2025 was a weak Noise year; earlier figures also used the cheaper $49 fee path.')
    rows = []
    for k in tt['states']['fresh']['dev']:
        if k.startswith('B0'):
            continue
        r = [k]
        for lab in ('dev', 'val', 'test'):
            s = tt['states']['fresh'][lab][k]
            r.append(f"{p(s['pass_'])}/{p(s['fail'])}/{s['median_days']}")
        r.append('no')
        rows.append(r)
    A(table(['Change (vs 1 MNQ)', '2016-21 pass/fail/median', '2022-23', '2024-25', 'Adopt'], rows))
    A('2 MNQ halves the time but raises failure in every period (rule 9 forbids sizing up just to pass faster). Skipping '
      'the midday checks helped 2024-25 but hurt 2022-23; the volatility filter helped 2022-23 only. Inconsistent '
      'across periods = not adopted. Your current Combine (balance $50,018, 4 trading days) behaves the same as a fresh one.')

    A('## 7. Funded survival and payouts (one XFA, 250 sessions)')
    A('Rules: MLL $2,000 trailing, locks at $0; after the first payout the MLL is $0, so whatever is withdrawn is gone '
      'from the cushion. Payout caps conflict between Topstep pages ($2,000 / $4,000 / $5,000); at 1 MNQ the 50% '
      'limit binds first, so the cap does not matter.')
    rows = []
    for k in fu['xfa']['dev']:
        r = [k]
        for lab in ('dev', 'val', 'test'):
            s = fu['xfa'][lab][k]
            r.append(f"{p(s['alive_250'])} / {p(s['p_any_payout'])} / {m(s['net_paid_p50'])}")
        rows.append(r)
    A(table(['Policy', '2016-21 alive / paid / median net', '2022-23', '2024-25'], rows))
    A('Withdrawing as soon as allowed empties the cushion and the account dies soon after; keeping $2,500 in the account '
      'before asking (or the consistency path) roughly doubles median payouts in 2016-23. 2024-25 starts are poor for '
      'every policy (2025 was Noise\'s weakest recent year). 2 MNQ in the XFA is worse on every line.')

    A('## 8. Five-account projections (2-year runs, all accounts copy the same trades)')
    rows = []
    for k, s in fu['five'].items():
        s12 = fu12['five'][k]
        rows.append([k, p(s['p_reach_target']), s['median_sessions_to_target'], m(s['cost_mean']),
                     f"{m(s['net_p5'])} / {m(s['net_p50'])} / {m(s['net_p95'])}", m(s['net_per_month_p50']),
                     m(s['since_2022']['net_per_month_p50']), m(s12['since_2022']['net_per_month_p50']),
                     p(s12['since_2022']['p_net_loss'])])
    A(table(['Plan', 'Reach target', 'Median sessions', 'Fees 2 yr', 'Net 2 yr p5/p50/p95', '$/mo (all)',
             '$/mo since 2022', 'since 2022 at -$12', 'P(loss) at -$12'], rows))
    A('Reach target = 5 live XFAs at once (1 for the single-account row). Fees include every Combine month, reset and '
      'the API fee for the whole two years.')
    A(f"Copied accounts pass on the same day and fail on the same day: on average {f5['multi_fail_days_mean']:.1f} days per "
      'two years where two or more accounts break together. Five accounts are one bet five times over, not five sources '
      'of income: they multiply the result, good or bad. Serial (one Combine at a time) reaches five accounts in only '
      f"{p(fu['five']['5 serial (one Combine at a time)']['p_reach_target'])} of histories within two years. "
      'Live Funded call-up would end the bot (no API on Live) and close all XFAs; its timing is Topstep\'s choice, so it '
      'is not modelled: treat any call-up as the end of this plan. Pre-tax; Back2Funded not used.')

    A('## 9. Previous vs updated system')
    A(table(['', 'Before Phase 4', 'After Phase 4'], [
        ['Strategy', 'Noise 1 MNQ', 'Noise 1 MNQ (unchanged)'],
        ['Complement', 'none (ORB, ICT, external all rejected)', 'none (C1-C5, Davey E/K6 rejected)'],
        ['Combine pass (2016-21 / 2024-25 starts)', 'CONF 65-67% (2023-26, fee $63.50/mo)',
         f"{p(tt['states']['fresh']['dev']['B0 baseline 1 MNQ']['pass_'])} / {p(tt['states']['fresh']['test']['B0 baseline 1 MNQ']['pass_'])}; "
         f"{p(tt12['states']['fresh']['dev']['B0 baseline 1 MNQ']['pass_'])} / {p(tt12['states']['fresh']['test']['B0 baseline 1 MNQ']['pass_'])} at -$12"],
        ['Fees per pass', 'understated ($49 path)', f"{m(tt['states']['fresh']['dev']['B0 baseline 1 MNQ']['cost_per_pass'])}-{m(tt['states']['fresh']['test']['B0 baseline 1 MNQ']['cost_per_pass'])} ($85+$14.50, $95 reset)"],
        ['Real vs sim gap', '"$10-19 overstated"', 'explained: contract-value convention + threshold noise; real fills fine'],
        ['Funded policy', 'payout when eligible', 'keep $2,500 before withdrawing (research finding, not a bot change)']]))

    A('## 10. Recommended next action')
    A('1. **No production change.** Noise stays the only strategy at 1 MNQ. Nothing here needs your approval.')
    A('2. **Measure the gap forward.** Each Friday, reconcile live fills against the simulation '
      '(`python -m qt.phase4.forward_log`, flags missed/extra/late/side/P&L > 25%) and log it in docs/phase4/FORWARD_LOG.md. '
      'The decision point is 40 live trades: a gap near $0 keeps the funded plan; near -$15 means the funded plan likely '
      'loses money after fees.')
    A('3. **Optional free data step (needs you):** a free QuantConnect account would give real NQ/MNQ minute data back to '
      '2009 to re-run this audit on futures instead of QQQ. Nothing is bought.')
    A('4. When funded: keep at least $2,500 in the XFA before requesting payouts, stay at 1 MNQ, and do not add copied '
      'accounts until live results confirm the edge.')
    A('Rejected this phase (logged, not to be repeated without new data): C1-C5 complements, Davey E1/E3/E5, K6 on the '
      'new split, 2 MNQ, cushion step-up, daily profit stop, skipping midday checks, volatility filter. Code and raw '
      'results: qt/phase4/, docs/phase4/.')
    return '\n\n'.join(L)


def main(out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    md = build()
    (out / 'PHASE4_REPORT.md').write_text(md)
    Path('docs/phase4/PHASE4_REPORT.md').write_text(md)
    md_to_pdf(md, out / 'Phase4_Noise_Validation_2026-12-20.pdf', title='Topstep 50K Phase 4')
    print(out)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '/mnt/project-files/quant-trader/phase4-2026-12-20/')

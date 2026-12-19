"""Final report (Markdown + phone PDF) for the ICT sweep study.

    python -m qt.ictsweep.report OUT_DIR
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import run as RN
from . import sim as S

OUT = RN.OUT


def money(x, d=0):
    if x is None or x != x:
        return '-'
    return f'-${abs(x):,.{d}f}' if x < 0 else f'${x:,.{d}f}'


def pct(x):
    return '-' if x is None or x != x else f'{100 * x:.0f}%'


def f2(x):
    return '-' if x is None or x != x else f'{x:.2f}'


def load():
    r = json.loads((OUT / 'results.json').read_text())
    G = pd.read_csv(OUT / 'grid_with_holdout.csv')
    sel = json.loads((OUT / 'selection.json').read_text())
    ref = pd.read_csv(OUT / 'reference_by_session.csv')
    lv = pd.read_csv(OUT / 'level_grid.csv') if (OUT / 'level_grid.csv').exists() else None
    mac = json.loads((OUT / 'mac_digest.json').read_text()) if (OUT / 'mac_digest.json').exists() else None
    sh = None
    for p in sorted((OUT / 'shadow').glob('summary_*.json')):
        sh = json.loads(p.read_text())
    return r, G, sel, ref, lv, mac, sh


def build_md(r, G, sel, ref, lv, mac, sh):
    L = []
    a = L.append
    hold = pd.DataFrame(r['holdout'])
    cb = r['combine']; base = cb['MNQ Noise 1 MNQ (baseline)']
    a('# ICT liquidity sweep strategy on MNQ: final research report')
    a('19 Dec 2026. Research only. The Combine bot (Noise, 1 MNQ) was not touched.')
    a('## The answer')
    a('**No version of the strategy has an edge after costs. Verdict: REJECT all 7 models. Do not deploy, and nothing '
      'qualifies for forward shadow trading.**')
    a(f"* 1,890 combinations tested on 2016-2020 (7 models x 1/3/5-minute entries x 30 exits x 3 sessions). "
      f"**0** met the in-sample rule; after correcting for the number of tests, 0 were significant. Only "
      f"{int((G['is_t'] >= 2).sum())} had t >= 2, about what luck alone produces.")
    a(f"* The 5 best in-sample combinations were frozen anyway and run on the untouched 2023-2026 holdout: "
      f"**0 of 5 pass** (best: {money(hold['hold_mean'].max(), 2)} per trade, profit factor "
      f"{hold['hold_pf'].max():.2f}, not significant, no better than random entries).")
    wf = r['wf']
    a(f"* Walk-forward (re-pick the best combination every year, trade the next year, 2019-2026): "
      f"{wf['all']['n']} trades, **{money(wf['all']['mean'], 2)} per trade**, {money(wf['all']['total'])} in total.")
    f1 = [k for k in cb if k.startswith('F1')][0]
    a(f"* Topstep 50K Combine, 2023-2026 starts at 1 MNQ: the best ICT version passes **{pct(cb[f1]['fresh_conf']['pass_'])}** "
      f"(it trades about {cb[f1]['fresh_conf']['trades_per_week']:.1f} times a week, so the account just stalls); "
      f"Noise passes **{pct(base['fresh_conf']['pass_'])}**. Adding ICT to Noise does not raise the pass rate.")
    a('* Asian and London sessions (24-hour Nasdaq file, run on your Mac, 2,520 more versions): **0 qualified**, and a '
      'short real-MNQ check (Oct 7-Dec 4) agrees.')
    a('* This agrees with the Dec 6 ICT study (0 of 57,500 passed) and the Dec 1 CRT+FVG study (failed), using a '
      'different, richer definition this time (below).')
    a('## How this test differs from the earlier ICT work')
    a('* **Dec 6 (ICT/SMC lab):** generic swing sweeps + market-structure shift, Silver Bullet, OTE, order blocks, one '
      'stop/target each, 50 instruments. **No** higher-timeframe FVG context, named liquidity pools, IFVG, CISD, reclaim '
      'rule, liquidity targets, 3-minute entries or Combine sim.')
    a('* **Dec 1 (CRT+FVG):** candle-range theory on 40 stocks/ETFs, 2024-2026 only.')
    a('* **This test:** your spec. 15m/1h/4h FVG context; sweeps of previous-day high/low, pre-market and NY AM '
      'highs/lows, equal highs/lows and swing points; reclaim of the swept level required; IFVG, CISD and MSS with '
      'displacement as confirmations; 7 models; 1/3/5-minute entries; structural and ATR stops; 1R/1.5R/2R/3R and '
      'opposing-liquidity targets; breakeven, trailing and 60-minute exits; MNQ and Combine rules.')
    a('* **Do the results agree?** Yes. Every route lands at roughly zero before costs and negative after costs.')
    a('## Data and limits (no paid data, nothing invented)')
    a('* **NY sessions, 2016-2026:** QQQ 1-minute bars (Alpaca, free), converted to MNQ dollars at today\'s contract '
      'size. Checks against real MNQ found this proxy is slightly too kind (about $10-19 per trade), so real results '
      'would be a little worse than shown.')
    if mac and 'nsx' in mac and 'error' not in mac['nsx']:
        n = mac['nsx']
        a(f"* **Asian and London sessions:** a free 24-hour Nasdaq-100 CFD file (HistData) on your Mac, "
          f"{n['first']} to {n['last']}, same code, run there (clock corrected, see that section).")
    else:
        a('* **Asian and London sessions:** QQQ has no Asian session and only the last hour of London. They need the '
          '24-hour file on your Mac; see the Asia/London section for status.')
    a('* Costs: $1.22 commission per round trip, 1 tick slippage in, 2 ticks on stops, targets only fill if price '
      'trades 1 tick through, stop assumed first when a bar touches both. One position at a time.')
    a('* No look-ahead: every level, gap and swing is used only after the bar that creates it closes; entries are at '
      'the next minute\'s open. Checked by cutting the data short and confirming every earlier signal is identical.')
    a('* Split: 2016-2020 to choose, 2021-2022 to confirm, 2023-Dec 18 2026 holdout (untouched until the frozen list '
      'was saved, file selection.json, committed first).')

    a('## Every model at one standard exit (5-minute entries)')
    a('Structural stop beyond the sweep, 2R target, no management, entries 09:30-15:44 ET. $ = per trade at 1 MNQ, after costs.')
    a('| Model | 2016-20 trades | Win | PF | $/trade | 2021-22 $/trade | 2023-26 trades | Win | PF | $/trade | Trades/day |')
    a('|---|---|---|---|---|---|---|---|---|---|---|')
    D = ref[(ref['tf'] == 5)]
    for m in RN.MODELS:
        x = {}
        for per in ('is', 'oos', 'hold'):
            q = D[(D['model'] == m) & (D['period'] == per) & D['sess'].isin(['NY AM', 'lunch', 'NY PM'])]
            n = q['n'].sum()
            x[per] = dict(n=int(n), mean=(q['mean'] * q['n']).sum() / n if n else np.nan,
                          win=(q['win'] * q['n']).sum() / n if n else np.nan, pd=q['per_day'].sum())
            pos = (q['mean'] * q['n']).clip(lower=0).sum(); neg = -(q['mean'] * q['n']).clip(upper=0).sum()
        # PF from pooled sessions is approximated by session-weighted PF
        pf_is = _pool_pf(D, m, 'is'); pf_h = _pool_pf(D, m, 'hold')
        a(f"| {m} | {x['is']['n']} | {pct(x['is']['win'])} | {f2(pf_is)} | {money(x['is']['mean'], 1)} | "
          f"{money(x['oos']['mean'], 1)} | {x['hold']['n']} | {pct(x['hold']['win'])} | {f2(pf_h)} | "
          f"{money(x['hold']['mean'], 1)} | {x['hold']['pd']:.2f} |")
    a('Across all 270 exit/session versions of each model (median $/trade, share of versions with a profit):')
    a('| Model | 2016-20 median | Profitable | 2021-22 median | 2023-26 median | Profitable |')
    a('|---|---|---|---|---|---|')
    bm = r['confirm']['by_model']
    for m in RN.MODELS:
        a(f"| {m} | {money(bm['is'][m]['median_mean'], 1)} | {pct(bm['is'][m]['share_pos'])} | "
          f"{money(bm['oos'][m]['median_mean'], 1)} | {money(bm['hold'][m]['median_mean'], 1)} | {pct(bm['hold'][m]['share_pos'])} |")
    bt = r['confirm']['by_tf']
    a(f"Median $/trade by entry timeframe (all versions): 1-min {money(bt['is']['1'], 1)} / {money(bt['hold']['1'], 1)}, "
      f"3-min {money(bt['is']['3'], 1)} / {money(bt['hold']['3'], 1)}, 5-min {money(bt['is']['5'], 1)} / "
      f"{money(bt['hold']['5'], 1)} (2016-20 / 2023-26). Faster entries trade more and lose more to costs.")

    a('## Do extra confirmations help?')
    a('Same timeframe, session and exit, with and without the extra condition (share of 270 pairs where it improved '
      '$/trade, median change, and how many trades remain):')
    a('| Added | 2016-20 better | Median change | 2021-22 better | 2023-26 better | Median change | Trades kept |')
    a('|---|---|---|---|---|---|---|')
    for k, v in r['confirm'].items():
        if '->' not in k:
            continue
        a(f"| {k.split('->')[1].strip()} vs {k.split('->')[0].strip()} | {pct(v['is']['share_better'])} | "
          f"{money(v['is']['median_gain'], 1)} | {pct(v['oos']['share_better'])} | {pct(v['hold']['share_better'])} | "
          f"{money(v['hold']['median_gain'], 1)} | {pct(v['hold']['trade_ratio'])} |")
    a('Reading: adding the HTF FVG halves the trades and does not improve results consistently. The full-confluence '
      'model beat plain MSS in 2021-26 but not in 2016-20, and even its best versions are not significant after costs '
      'and trade only about once every 2 weeks per session. More filters mostly remove opportunities.')

    a('## Sessions and the 10:00 AM window')
    a('5-minute, standard exit. $/trade 2016-20 / 2023-26 (trades in 2023-26):')
    a('| Model | NY AM | Lunch | NY PM | 10:00 window | NY AM without 10:00 |')
    a('|---|---|---|---|---|---|')
    for m in RN.MODELS:
        cells = []
        for s in ('NY AM', 'lunch', 'NY PM', '10:00 window', 'NY AM ex 10:00'):
            qi = D[(D['model'] == m) & (D['sess'] == s) & (D['period'] == 'is')]
            qh = D[(D['model'] == m) & (D['sess'] == s) & (D['period'] == 'hold')]
            cells.append(f"{money(qi['mean'].iloc[0], 0)} / {money(qh['mean'].iloc[0], 0)} ({int(qh['n'].iloc[0])})")
        a(f"| {m} | " + ' | '.join(cells) + ' |')
    a('**10:00 window:** looked strong in 2016-2020 (+$47 to +$73 per trade for the FVG/IFVG/CISD models), then lost '
      'in 2021-22 and 2023-26 (-$14 to -$91 per trade). It is a pattern that faded, not an edge.')
    bs = r['confirm']['by_sess']
    a(f"All versions, median $/trade 2016-20 / 2021-22 / 2023-26: NY AM {money(bs['is']['NY AM'], 1)} / "
      f"{money(bs['oos']['NY AM'], 1)} / {money(bs['hold']['NY AM'], 1)}; NY PM {money(bs['is']['NY PM'], 1)} / "
      f"{money(bs['oos']['NY PM'], 1)} / {money(bs['hold']['NY PM'], 1)}. NY AM is the least bad; NY PM loses throughout.")
    if lv is not None:
        g = lv.groupby('lvl')[['is_mean', 'oos_mean', 'hold_mean']].median()
        nm = {'pd': 'previous-day high/low', 'pre': 'pre-market high/low', 'nyam': 'NY AM high/low',
              'eq': 'equal highs/lows', 'swing': 'swing highs/lows'}
        a('By which liquidity was swept (median $/trade over all versions, 2016-20 / 2021-22 / 2023-26): ' +
          '; '.join(f"{nm[k]} {money(g.loc[k, 'is_mean'], 0)} / {money(g.loc[k, 'oos_mean'], 0)} / {money(g.loc[k, 'hold_mean'], 0)}"
                    for k in ('pd', 'pre', 'nyam', 'eq', 'swing')) +
          '. Previous-day high/low sweeps are the worst; none is consistently positive.')
    a('## Asian and London sessions')
    a(_mac_text(mac))

    a('## Risk management variations')
    G2 = G.copy()
    G2['stop'] = G2['exit'].str.split('/').str[0]; G2['tgt'] = G2['exit'].str.split('/').str[1]
    G2['mg'] = G2['exit'].str.split('/').str[2]
    a('Median $/trade over every model, timeframe and session (2016-20 / 2023-26):')
    a('| Choice | 2016-20 | 2023-26 |')
    a('|---|---|---|')
    for col, lab in (('stop', {'struct': 'Structural stop', 'ATR': 'ATR stop'}),
                     ('tgt', {'1R': '1R target', '1.5R': '1.5R target', '2R': '2R target', '3R': '3R target',
                              'liq': 'Opposing liquidity target', '-': 'Trailing (no target)'}),
                     ('mg', {'none': 'No management', 'BE@1R': 'Breakeven at 1R', 'time60': '60-minute exit',
                             'trail1R': 'Trailing stop'})):
        g = G2.groupby(col)[['is_mean', 'hold_mean']].median()
        for k, v in lab.items():
            if k in g.index:
                a(f"| {v} | {money(g.loc[k, 'is_mean'], 1)} | {money(g.loc[k, 'hold_mean'], 1)} |")
    a('No stop, target or management choice turns the entries profitable. Wider targets lose least (fewer costs per '
      'dollar risked), which is what a zero-edge entry looks like.')

    a('## The 5 frozen candidates on the 2023-2026 holdout')
    a('None met the in-sample rule; these are simply the 5 best in-sample, frozen before the holdout was opened.')
    a('| # | Candidate | 2016-20 $/trade | 2021-22 | 2023-26 trades | $/trade | PF | Win | p (Holm) | Random p (same dir / coin flip) | After $5 haircut | Pass |')
    a('|---|---|---|---|---|---|---|---|---|---|---|---|')
    for i, h in hold.iterrows():
        a(f"| F{i + 1} | {clean(h['cfg'])} | {money(h['is_mean'], 1)} | {money(h['oos_mean'], 1)} | {int(h['hold_n'])} | "
          f"{money(h['hold_mean'], 1)} | {f2(h['hold_pf'])} | {pct(h['hold_win'])} | {f2(h['hold_p_holm'])} | "
          f"{f2(h['hold_rand_p_same_dir'])} / {f2(h['hold_rand_p_rand_dir'])} | {money(h['hold_mean_h5'], 1)} | {'yes' if h['hold_pass'] else 'no'} |")
    a('Random p = share of 500 matched random-entry runs (same days, session, stop size, exits; same direction, or a '
      'coin flip) that did at least as well. Values far above 0.05 mean the signal is no better than a random entry. '
      'The same-direction benchmark is generous to random (it knows the trade direction for the whole session), so '
      'the coin-flip value is shown too.')
    m7 = json.loads((OUT / 'm7_standard.json').read_text()) if (OUT / 'm7_standard.json').exists() else None
    rr = json.loads((OUT / 'noise_plus_random2.json').read_text()) if (OUT / 'noise_plus_random2.json').exists() else None
    if m7:
        x = m7['5']
        cbm = m7['combine']
        a('## The one weak pattern: full confluence on 5-minute bars')
        a(f"At the standard exit (structural stop, 2R) the full-confluence model was positive in all three periods: "
          f"{money(x['is']['mean'], 1)} / {money(x['oos']['mean'], 1)} / {money(x['hold']['mean'], 1)} per trade "
          f"(2016-20 / 2021-22 / 2023-26), about one trade a week, profit factor {x['hold']['pf']:.2f} in 2023-26. "
          f"But it is not significant (t = {x['is']['t']:.2f}, {x['oos']['t']:.2f}, {x['hold']['t']:.2f}), and the "
          f"ICT entry timing adds nothing measurable: entering in the same direction at a random minute after the "
          f"signal earns {money(rr['after_mean_hold'], 1) if rr else '-'} per trade in 2023-26 (timing p = "
          f"{f2(rr['after_p_hold']) if rr else '-'}). Found after looking at the holdout, so it cannot count as evidence.")
        if rr:
            cf = [z['conf'] for z in rr['after']]
            a(f"Combine: on its own it passes {pct(cbm['M7 5m std']['fresh_conf']['pass_'])} (too few trades). Added to "
              f"Noise it leaves pass/fail unchanged ({pct(cbm['Noise+M7']['fresh_conf']['pass_'])} / "
              f"{pct(cbm['Noise+M7']['fresh_conf']['fail'])}) and shortens the median time to pass from "
              f"{base['fresh_conf']['median_days']:.0f} to {cbm['Noise+M7']['fresh_conf']['median_days']:.0f} days, but "
              f"adding the same number of random-timed trades does nearly the same ({min(z[2] for z in cf):.0f}-"
              f"{max(z[2] for z in cf):.0f} days, pass {pct(min(z[0] for z in cf))}-{pct(max(z[0] for z in cf))}). "
              f"The speed comes from extra trades, not from the ICT rules.")

    a('## Walk-forward')
    a('| Year | Picked (using only earlier years) | Trades | $/trade | Total |')
    a('|---|---|---|---|---|')
    for p in wf['picks']:
        a(f"| {p['year']} | {clean(p['cfg'])} | {p['n']} | {money(p['mean'], 1)} | {money(p['total'])} |")
    a(f"Stitched 2019-2026: {money(wf['all']['mean'], 2)} per trade, PF {wf['all']['pf']:.2f}, max drawdown "
      f"{money(wf['all']['maxdd'])}. Holdout years only: {money(wf['holdout_years']['mean'], 2)} per trade.")

    a('## Topstep 50K Combine simulation (1 MNQ)')
    a('Verified rules ($3,000 target, $2,000 trailing MLL, $1,000 daily loss limit, 55% consistency, 2 days); every '
      'start date; 250-session horizon. Fresh account, 2023-2026 starts (2016-22 in brackets):')
    a('| System | Pass | Fail | Stall | Pass in 10/20/40/60 days | Median days | Trades/wk | Max DD median / p90 | Fees per attempt | Fees per pass |')
    a('|---|---|---|---|---|---|---|---|---|---|')
    for k, v in cb.items():
        c, d = v['fresh_conf'], v['fresh_dev']
        nm = clean(k)
        a(f"| {nm} | {pct(c['pass_'])} ({pct(d['pass_'])}) | {pct(c['fail'])} ({pct(d['fail'])}) | {pct(c['stall'])} | "
          f"{pct(c['pass_10'])}/{pct(c['pass_20'])}/{pct(c['pass_40'])}/{pct(c['pass_60'])} | "
          f"{c['median_days'] if c['median_days'] else '-'} | {c['trades_per_week']:.1f} | "
          f"{money(c['maxdd_median'])} / {money(c['maxdd_p90'])} | {money(c['fees'])} | "
          f"{money(c['cost_per_pass']) if c['cost_per_pass'] else 'never passes'} |")
    now = base['now_conf']
    a(f"From today's account ($50,018.02, MLL $48,018.02, 4 days, best day $829.76) the numbers are the same within a "
      f"point: Noise {pct(now['pass_'])} pass / {pct(now['fail'])} fail; ICT F1 {pct(cb[f1]['now_conf']['pass_'])}. "
      f"With a $10/trade real-MNQ haircut, Noise drops to {pct(r['combine_h10']['MNQ Noise 1 MNQ (baseline)']['fresh_conf']['pass_'])} "
      f"and Noise + F1 is {pct(r['combine_h10']['Noise + ' + f1]['fresh_conf']['pass_'])}.")
    a('Note: Noise numbers here use the same simulator on freshly rebuilt data through Dec 18; they differ slightly '
      'from Friday\'s report (66% vs 67% pass) because a handful of start dates now resolve instead of running out of data.')
    a('**Risk-adjusted and consistency (2023-26):** ' + '; '.join(
        f"{k.split(' | ')[0]}: {pct(v['pos_months'])} of months positive" for k, v in r['consistency'].items() if v) + '.')

    a('## Monte Carlo (block bootstrap of 2023-26 daily results, 10-day blocks, 5,000 one-year paths, 1 MNQ)')
    a('| System | Chance of a losing year | Median year | 5% worst year | Max drawdown median / 95% |')
    a('|---|---|---|---|---|')
    for k, v in r['mc'].items():
        a(f"| {clean(k)} | {pct(v['p_loss'])} | {money(v['median'])} | {money(v['p5'])} | {money(v['mdd_median'])} / {money(v['mdd_p95'])} |")

    a('## Market regimes (best candidate F1, all years)')
    rg = r['regimes'][f1]
    a('Per-trade results swing with conditions, and the sign flips between years: ' +
      ', '.join(f"{y}: {money(v['mean'], 0)}" for y, v in rg['year'].items()) + '.')
    a('By volatility: ' + ', '.join(f"{k} {money(v['mean'], 0)} ({v['n']})" for k, v in rg['vol'].items()) +
      '. By trend: ' + ', '.join(f"{k} {money(v['mean'], 0)} ({v['n']})" for k, v in rg['trend'].items()) +
      '. By gap: ' + ', '.join(f"{k} {money(v['mean'], 0)} ({v['n']})" for k, v in rg['gap'].items()) + '.')
    a('Most of its profit came from 2018 and from days below the 50-day average (a few big trend days). That is not a '
      'repeatable rule; filtering on it afterwards would be fitting to history.')

    a('## Parameter sensitivity (frozen candidates, holdout $/trade)')
    SN = pd.DataFrame(r['sensitivity'])
    P = SN.pivot_table(index='param', columns='cfg', values='hold_mean')
    cols = list(P.columns)
    a('| Setting | ' + ' | '.join(f'F{i + 1}' for i in range(len(cols))) + ' |')
    a('|---|' + '---|' * len(cols))
    order = ['default'] + [k for k in P.index if k != 'default']
    fl = [label_of(h) for h in hold['cfg']]
    for k in order:
        a(f"| {k} | " + ' | '.join(money(P.loc[k, c], 0) for c in [cc for cc in fl if cc in P.columns]) + ' |')
    a('Results move by $10-30 per trade when one setting changes, and no setting makes every candidate positive in '
      'both the choosing period and the holdout. (The stop buffer only affects structural stops; these candidates use '
      'ATR stops, so it changes nothing.)')

    a('## Statistical uncertainty')
    a(f"* {sel['n_configs']} in-sample tests: by chance alone about {int(0.025 * sel['n_configs'])} would show t > 2 if "
      f"none had an edge; we saw {int((G['is_t'] >= 2).sum())}. After Benjamini-Hochberg correction: {sel['n_bh']}.")
    a(f"* Of {len(G)} versions, {r['confirm']['n_pos_all3']} were profitable in all three periods; ranking in 2016-20 "
      f"barely predicts 2023-26 (rank correlation {r['confirm']['rank_corr_is_hold']:.2f}).")
    a('* A typical version makes 100-500 trades in the holdout; with a per-trade spread of about $150-250, the 95% '
      'range on its average is roughly +/- $15-40 per trade, wider than any average we found.')

    a('## Forward testing')
    if sh:
        a(f"Nothing qualified, so no strategy is placed in forward shadow trading. The shadow logger is built "
          f"(qt/ictsweep/shadow.py): it records every signal, every rejected signal with the reason, and each simulated "
          f"entry, exit, cost and result. A replay of Dec 1-18 for the 5 frozen versions logged {sh['signals']} signals "
          f"and {sh['trades']} trades (a test of the logger, not evidence). It can run after any close in one command.")
    a('## Recommendations')
    a('* **Retain:** none.')
    a('* **Reject:** all 7 models (sweep+FVG, +IFVG, +CISD, +MSS, +HTF FVG+IFVG, +HTF FVG+CISD, full confluence), on '
      '1, 3 and 5-minute entries, in every session tested, with every stop/target/management choice.')
    a('* **Investigate further (low priority):** only the full-confluence model on 5-minute bars, standard exit. It '
      'was mildly positive in every period but not significant and no better than random timing. The shadow logger '
      'can track it forward at no cost; it would need a year or more of forward trades to judge.')
    a('* **Production:** no change. Noise stays the only active strategy on the Combine.')
    a('## Files')
    a('* Code: qt/ictsweep/ (PROTOCOL.md pre-registered, engine.py, sim.py, run.py, analysis.py, mac.py, shadow.py, report.py).')
    a('* Results: /mnt/project-files/quant-trader/ictsweep-2026-12-19/ (this PDF, grid with all 1,890 versions, '
      'selection.json, results.json, shadow ledger).')
    return '\n'.join(L)


def clean(s):
    return str(s).replace(' | ', ', ')


def label_of(cfg):
    return cfg


def _pool_pf(D, m, per):
    # session-level PF pooled through gross win/loss estimates: sum(mean*n) positive vs negative is not a PF, so use
    # the trade-weighted PF of the session rows (approximation shown in the table header)
    q = D[(D['model'] == m) & (D['period'] == per) & D['sess'].isin(['NY AM', 'lunch', 'NY PM'])]
    return float((q['pf'] * q['n']).sum() / q['n'].sum()) if q['n'].sum() else np.nan


def _mac_text(mac):
    if not mac:
        return ('Not available: this needs the free 24-hour Nasdaq file that is on your Mac. Nothing is assumed for '
                'these sessions.')
    n = mac['nsx']; ag = n['agg']
    t = [f"Run on your Mac with the same code on the free 24-hour Nasdaq-100 CFD file (HistData), {n['first']} to "
         f"{n['last']}: {n['n_configs']} versions (7 models x 1/3/5-min x 30 exits x 4 sessions: Asia 20:00-23:59, "
         f"London 02:00-04:59, NY AM 08:30-11:59, NY PM 13:30-15:44 ET). **In-sample rule met: {n['n_is_rule']}. "
         f"Qualified: none.**"]
    t.append('Median $/trade over all versions (2017-20 / 2021-22 / 2023-26): ' + '; '.join(
        f"{s_} {money(ag['is']['by_session'][s_], 1)} / {money(ag['oos']['by_session'][s_], 1)} / "
        f"{money(ag['hold']['by_session'][s_], 1)}" for s_ in ('Asia', 'London', 'NY AM', 'NY PM')) +
        f". Profitable versions: {pct(ag['is']['share_pos'])} / {pct(ag['oos']['share_pos'])} / {pct(ag['hold']['share_pos'])}.")
    fr = n['frozen']
    t.append(f"The 5 best in-sample versions (none qualified) on 2023-26: 4 lose money; the best makes "
             f"{money(max(x['hold_mean'] for x in fr), 2)} per trade (t 0.46).")
    m7 = n.get('m7_struct2R')
    if m7:
        t.append('Full confluence, 5-min, standard exit, by session ($/trade 2017-20 / 2021-22 / 2023-26, trades in '
                 '2023-26): ' + '; '.join(f"{k} {money(v[0], 0)} / {money(v[1], 0)} / {money(v[2], 0)} ({v[3]})"
                                          for k, v in m7.items()) +
                 '. London and NY PM look good only in 2023-26 after losing in earlier periods.')
    t.append(f"10:00 window on this file: {money(n['ten_window']['is_median'], 0)} per trade in 2017-20, "
             f"{money(n['ten_window']['hold_median'], 0)} in 2023-26 (same fade as on QQQ).")
    rm = mac.get('real_mnq')
    if rm:
        b = rm['by_session_model_struct2R']
        t.append(f"Real MNQ (TopstepX, {rm['first']} to {rm['last']}, {rm['days']} days, too short to judge alone): "
                 f"{pct(rm['share_pos'])} of versions profitable; standard exit median by session " +
                 ', '.join(f"{k} {money(v['all_mean'], 0)}" for k, v in b.items()) + '.')
    t.append('Data notes: the file\'s clock is not fixed EST as earlier code assumed (2017-18 New York time, 2019+ '
             'London time minus 5 h). It was corrected for this run (1-minute moves then match real MNQ at 0.98 '
             'correlation). The Dec 6 ICT study used the old assumption for its Asia/London results on this file, '
             'so its session timing on this file was about an hour off in summer (it also found nothing on the other 49 instruments, so its verdict is unlikely to flip, but it was not re-run). '
             'Many daytime bars are missing from Feb 20 to Jul 28 2023, and it is a CFD price with no volume.')
    return ' '.join(t)


def main(out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    md = build_md(*load())
    (out / 'ICT_SWEEP_REPORT.md').write_text(md)
    from qt.complement.report import md_to_pdf
    md_to_pdf(md, out / 'ICT_Liquidity_Sweep_Report_2026-12-19.pdf', title='ICT liquidity sweep study')
    return out


if __name__ == '__main__':
    print(main(sys.argv[1]))

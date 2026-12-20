"""Short report (Markdown + phone PDF) for the external-algorithm study.

    python -m qt.extalgo.report OUT_DIR
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from . import bars as BR
from . import families as F

OUT = BR.OUT
SEL = Path(__file__).with_name('selection.json')


def money(x, d=0):
    if x is None or x != x:
        return '-'
    x = round(x, d) + 0.0
    return f'-${abs(x):,.{d}f}' if x < 0 else f'${x:,.{d}f}'


def pct(x):
    return '-' if x is None or x != x else f'{100 * x:.0f}%'


def f2(x):
    return '-' if x is None or x != x else f'{x:.2f}'


def short(lbl):
    fam = lbl.split()[0]
    return f"{fam} {F.FAMILY_NAMES.get(fam, '')}: {' '.join(lbl.split()[1:])}" if fam in F.FAMILY_NAMES else lbl


def build_md(r, k6, fam, sel):
    C = r['combine']; Ch = r['combine_h10']
    base = C['Noise 1 MNQ (baseline)']
    D = pd.DataFrame(r['holdout'])
    L = []
    L.append('# External futures algorithms vs Noise (Topstep 50K)')
    L.append('Research only, Dec 19 2026. Production bot, settings and execution untouched. Topstep only (Lucid and '
             'scalping kept separate). Free data, $0 spent.')
    L.append('## Bottom line')
    L.append('* **No change recommended. Keep Noise alone at 1 MNQ.** Nothing passed the pre-registered tests, and '
             'nothing improved the Combine or the funded account.')
    L.append(f"* Reproduced {sel['n_configs']:,} versions of 13 strategy families from Kevin Davey (9), Robot Wealth (3) "
             f"and MatFinOg (1, order-flow proxy) on MNQ (QQQ 1-minute proxy, 2016-2026, Topstep costs, flat by the close).")
    L.append(f"* {sel['n_is_and_oos']} versions passed 2016-20 and 2021-22; the best of each family "
             f"({len(D)}) was frozen. **All {len(D)} failed on 2023-26**: they made {money(D['hold_mean'].min(), 0)} to "
             f"{money(D['hold_mean'].max(), 0)} per trade, versus {money(r['noise']['hold']['mean'], 0)} for Noise.")
    worst = min(C['Noise + ' + x['label']]['fresh_conf']['pass_'] for x in r['holdout'])
    best = max(C['Noise + ' + x['label']]['fresh_conf']['pass_'] for x in r['holdout'])
    L.append(f"* Adding any of them to Noise **lowers** the 2023-26 Combine pass rate from {pct(base['fresh_conf']['pass_'])} "
             f"to {pct(worst)}-{pct(best)} and raises the failure rate.")
    cm = [v['hold']['corr_daily'] for v in r['complement'].values()]
    L.append(f"* None of them does well when Noise struggles. Their daily results move with Noise (correlation "
             f"{min(cm):.2f} to {max(cm):.2f}) and they lose money on Noise's losing days. They are the same kind of bet "
             f"(Nasdaq intraday trend), just weaker.")
    L.append("* Closest call: Davey's 30-minute ADX stop-and-reverse (K6), re-optimised every year, made "
             f"{money(k6['hold']['mean'], 0)} per trade in 2023-26 (t {f2(k6['hold']['t'])}). It failed the in-sample "
             "test, is not significant after counting the 14 walk-forward tries, and Noise + K6 passes the Combine "
             f"less often ({pct(k6['combine']['Noise + K6 walk-forward']['fresh_conf']['pass_'])} vs "
             f"{pct(k6['combine']['Noise 1 MNQ (baseline)']['fresh_conf']['pass_'])}).")

    L.append('## Topstep 50K Combine and funded account (1 MNQ each, fresh $50K)')
    L.append('Pass / fail = share of every historical start date that hit +$3,000 or the $2,000 trailing loss limit '
             'within 250 sessions. Funded = Express Funded Account, 120 sessions, current payout rules. DEV 2017-22, '
             'CONF 2023-26. Today\'s state ($50,018) gives the same numbers within 1 point.')
    L.append('| System | Pass DEV | Fail DEV | Pass CONF | Fail CONF | Pass in 60 CONF | Median days CONF | '
             'Pass CONF -$10/trade | Funded alive 120 CONF | Payout CONF | Paid/120 CONF |')
    L.append('|' + '---|' * 11)

    def row(nm, lab=None):
        v = C[nm]; h = Ch.get(nm)
        fd, fc = v['fresh_dev'], v['fresh_conf']
        L.append(f"| {lab or nm} | {pct(fd['pass_'])} | {pct(fd['fail'])} | {pct(fc['pass_'])} | {pct(fc['fail'])} | "
                 f"{pct(fc['pass_60'])} | {int(fc['median_days']) if fc['median_days'] else '-'} | {pct(h['fresh_conf']['pass_']) if h else '-'} | "
                 f"{pct(v['funded_conf']['alive_120'])} | {pct(v['funded_conf']['p_payout'])} | "
                 f"{money(v['funded_conf']['paid_120'])} |")
    row('Noise 1 MNQ (baseline)', '**Noise alone (current)**')
    row('Noise 2 MNQ (equal-risk yardstick)', 'Noise at 2 MNQ (same extra risk)')
    for x in r['holdout']:
        row('Noise + ' + x['label'], 'Noise + ' + short(x['label']))
    for x in r['holdout']:
        row(x['label'] + ' alone', short(x['label']) + ' alone')
    row('Noise + Walk-forward pick (all families)', 'Noise + yearly re-picked best external')
    zk = [k for k in C if k.startswith('Noise + zero-edge random (matched to Noise)')][0]
    row(zk, 'Noise + random coin-flip trades (zero edge)')
    L.append('Pass within 10 / 20 sessions is about 0-1% for Noise at 1 MNQ; no external combination gets a '
             'meaningful fast pass without a large rise in failures.')

    L.append('## Out-of-sample test of the frozen picks (2023-01 to 2026-12-18, $ per MNQ trade after costs)')
    L.append('| Candidate | 2016-20 | 2021-22 | 2023-26 | Trades | PF | t | Random-direction entries, same days | Pass |')
    L.append('|---|---|---|---|---|---|---|---|---|')
    for x in r['holdout']:
        L.append(f"| {short(x['label'])} | {money(x['is_mean'])} | {money(x['oos_mean'])} | {money(x['hold_mean'])} | "
                 f"{x['hold_n']} | {f2(x['hold_pf'])} | {f2(x['hold_t'])} | {'n/a (long only)' if x['long_share'] == 1 else money(x['rand_dir_mean'])} | "
                 f"{'yes' if x['hold_pass'] else 'no'} |")
    nz = r['noise']
    L.append(f"| Noise (reference) | {money(nz['is']['mean'])} | {money(nz['oos']['mean'])} | {money(nz['hold']['mean'])} | "
             f"{nz['hold']['n']} | {f2(nz['hold']['pf'])} | {f2(nz['hold']['t'])} | - | - |")
    cf = r['confirm']
    L.append(f"The {cf['n']} versions that passed 2016-22 averaged {money(cf['hold_mean_median'], 1)} per trade in 2023-26 "
             f"(median); none reached t 2. The MACD family's strong in-sample plateau (45 of 48 30-minute versions) "
             f"disappeared after 2022.")

    L.append('## Do they help when Noise struggles? (2023-26, daily $)')
    L.append('| Candidate | Correlation with Noise | $ on Noise losing days | $ on Noise winning days | $ on days Noise is flat | '
             '$/month in Noise\'s worst months | Noise+cand max drawdown (Noise alone ' +
             money(list(r['complement'].values())[0]['hold']['noise_maxdd']) + ') |')
    L.append('|---|---|---|---|---|---|---|')
    comp = dict(r['complement']); comp['K6 yearly re-picked (exploratory)'] = k6['complement']
    for nm, v in comp.items():
        h = v['hold']
        L.append(f"| {short(nm)} | {f2(h['corr_daily'])} | {money(h['cand_mean_on_noise_loss_days'])} | "
                 f"{money(h['cand_mean_on_noise_win_days'])} | {money(h['cand_mean_on_noise_flat_days'])} | "
                 f"{money(h['cand_month_mean_in_noise_worst_tercile'])} | {money(h['combo_maxdd'])} |")
    L.append('A useful complement would earn money on Noise\'s losing days and in its worst months. Every candidate '
             'does the opposite.')

    L.append('## All families (median $/trade over every version)')
    L.append('| Family | Source | Versions | 2016-20 | 2021-22 | 2023-26 | Share positive 2023-26 | Passed 2016-20 test |')
    L.append('|---|---|---|---|---|---|---|---|')
    for _, x in fam.iterrows():
        L.append(f"| {x['fam']} {F.FAMILY_NAMES[x['fam']]} | {F.SOURCE[x['fam']]} | {x['n']} | {money(x['is_med'], 1)} | "
                 f"{money(x['oos_med'], 1)} | {money(x['hold_med'], 1)} | {pct(x['hold_pos'])} | {int(x['is_rule'])} |")
    L.append('Families that trade both directions symmetrically sit at -$2.22 (the round-trip cost) when they have no '
             'edge. Robot Wealth\'s open-to-close long (W3) is just the Nasdaq uptrend; it failed the significance test.')

    L.append('## What could not be reproduced')
    L.append('* Four of the YouTube links (D_P_XqB5nHs, kBW7-p2DMVU, 4-6UlIOhnsw, 4FBUZNGCf1E) could not be opened: '
             'YouTube blocks automated access, and no browser on your Mac was available to this session. Nothing was '
             'assumed about them. If they show specific rules, a screenshot or the rules typed out is enough to add them.')
    L.append('* Davey\'s code shown only inside videos, his newsletter-only strategies and his paid Strategy Factory '
             'systems were not used. His published Backtest Series rules (golden cross, RSI, MACD, Bollinger, reverse '
             'RSI) and two Active Trader articles were reproduced.')
    L.append('* MatFinOg\'s order-flow idea needs bid/ask volume, which is not free. A price/volume proxy was tested '
             'and failed; true order flow is untested.')
    L.append('* Robot Wealth\'s strongest equity-index effect is the overnight return, which Topstep does not allow '
             '(flat by 3:10 PM CT). Its other strategies are ETFs, FX, VIX or crypto, not MNQ.')
    pf = r['published_form']
    L.append('* Davey\'s systems in their published swing form (overnight holds, daily bars) mostly ride the 2016-26 '
             'Nasdaq bull market; they cannot be traded on Topstep and break your day-trading rule, so they are not '
             'candidates (appendix numbers in results.json).')

    L.append('## Method (pre-registered before any result)')
    L.append(f"Protocol committed first (qt/extalgo/PROTOCOL.md), then the 2016-22 grid, then the frozen list "
             f"(selection.json), then 2023-26. Rules: at least 150 trades, profit factor 1.10, t 2.0 and a "
             f"false-discovery control over all {sel['n_configs']:,} versions in 2016-20; positive in 2021-22; in 2023-26 a "
             f"Holm-corrected p < 0.05, PF 1.10, beating random entries and still positive with a $10/trade haircut "
             f"(real MNQ fills were ~$15/trade worse than the QQQ proxy). Walk-forward re-picks every year 2019-26. "
             f"Combine: the same simulator as earlier studies with rules re-checked today on help.topstep.com ($3,000 "
             f"target, $2,000 end-of-day trailing loss limit, $1,000 daily limit, 55% consistency, 2 days, flat by "
             f"3:10 PM CT; payouts: 5 days of $150+, 50% up to $4,000 with the DLL offer, 90% split). Any production "
             f"change needs your approval.")
    return '\n'.join(L) + '\n'


def main(out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    r = json.loads((OUT / 'results.json').read_text())
    k6 = json.loads((OUT / 'k6_wf_exploratory.json').read_text())
    fam = pd.read_csv(OUT / 'family_summary.csv')
    sel = json.loads(SEL.read_text())
    md = build_md(r, k6, fam, sel)
    Path('docs/extalgo').mkdir(parents=True, exist_ok=True)
    Path('docs/extalgo/EXTERNAL_ALGOS_REPORT.md').write_text(md)
    (out / 'EXTERNAL_ALGOS_REPORT.md').write_text(md)
    from qt.complement.report import md_to_pdf
    md_to_pdf(md, out / 'External_Algorithms_vs_Noise_2026-12-19.pdf', title='External algorithms vs Noise')
    return out


if __name__ == '__main__':
    print(main(sys.argv[1]))

"""Preliminary report (Markdown + phone PDF) for the complementary / multi-market study.

python -m qt.complement.report <out_dir>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .study import OUT


def pct(x):
    return '-' if x is None or x != x else f'{100 * x:.0f}%'


def pct1(x):
    return '-' if x is None or x != x else f'{100 * x:.1f}%'


def money(x):
    return '-' if x is None or x != x else (f'-${abs(x):,.0f}' if x < 0 else f'${x:,.0f}')


def load():
    R = pd.read_csv(OUT / 'ranking.csv')
    R.loc[R['candidate'] == 'MNQ Noise', 'verdict'] = 'BASELINE (unchanged)'
    P = json.loads((OUT / 'prop.json').read_text())
    I = json.loads((OUT / 'income.json').read_text())
    S = pd.read_csv(OUT / 'screen.csv')
    return R, P, I, S


DESC = {
    'MNQ Noise': 'Frozen champion: breakout of the noise band, VWAP confirm, 30-min checks',
    'MNQ ORB': 'Frozen Dec 6 opening-range breakout (60 min, gap + VWAP filter)',
    'MNQ range fade': 'NEW: fade toward VWAP while the day stays inside the noise band',
    'MNQ NR4 breakout': 'NEW: prior-day high/low breakout after the narrowest 4-day range',
    'MNQ turn of month': 'Published: long open to close, last + first 3 days of the month',
    'MGC Noise': 'Noise rule on gold',
    'MGC NR7 breakout': 'NEW: prior-day high/low breakout after the narrowest 7-day range',
    'MGC ORB': 'ORB rule on gold',
    'MYM Noise': 'Noise rule on the Dow',
    'MYM ORB': 'ORB rule on the Dow',
    'MYM turn of month': 'Turn-of-month long on the Dow',
    'MES Noise': 'Noise rule on the S&P 500',
    'MES ORB': 'ORB rule on the S&P 500',
    'MES turn of month': 'Turn-of-month long on the S&P 500',
    'M2K Noise': 'Noise rule on the Russell 2000',
    'MCL Noise': 'Noise rule on crude oil',
    'M6E Noise': 'Noise rule on the euro',
    'SIL Noise': 'Noise rule on silver',
    'MBT Noise': 'Noise rule on bitcoin (US hours)',
}


def build_md(R, P, I, S):
    b = R[R['candidate'] == 'MNQ Noise'].iloc[0]
    fr = P['noise_frontier']; ze = P['zero_edge']['3.0']['conf']
    nA = int(S['A'].sum()); nAB = int((S['A'] & S['B']).sum())
    L = []
    L.append('# Complementary strategies and other markets: preliminary results')
    L.append('Sun Dec 13 2026, evening (PT). Research only: the Combine bot, Noise and all production code are unchanged.')
    L.append('## Bottom line')
    L += [
        f'* **No new strategy or market beat MNQ Noise.** {len(S)} pre-registered tests on 9 markets. Only {nA} passed the '
        f'2016-22 screen (MNQ Noise and the old MNQ ORB), and only MNQ Noise also held up in 2023-26.',
        '* **MGC (gold) and MYM (Dow):** no strategy works on either. Noise loses money on MYM and is flat on MGC. The '
        'best gold rule (NR7 breakout) was positive in 2016-22 but not strong enough once 120 tests are '
        'corrected for (BH q 0.23), and it made almost nothing in 2023-26.',
        '* **Scanning MNQ + MGC + MYM and taking the strongest setup makes things worse.** 2023-26 Combine pass rate: '
        f"{pct(P['combos']['MNQ+MGC+MYM Noise | strongest-setup scanner']['conf']['pass_final'])}, against "
        f"{pct(b['ts_pass'])} for MNQ alone. The extra trades have no edge, so they add risk without adding profit.",
        f"* **Over 65% pass is reachable only by trading smaller, not by adding markets.** MNQ Noise at 2 units passes "
        f"{pct(fr['2.0']['conf']['pass_final'])} (2023-26) but takes a median {fr['2.0']['conf']['median_sessions_to_pass']:.0f} "
        f"sessions, against {b['ts_median']:.0f} at 3 units. Every combination tested lies on or below this size trade-off.",
        '* **Turn of the month** (a published calendar effect) was strong on all four stock indices in 2023-26 but '
        'absent in 2016-22. It fails the rules set in advance, so its verdict is REJECT. It will be logged in the '
        'shadow because it costs nothing to watch.',
        '* **Income:** five copied Noise accounts make $1,000/month plausible in the second year (68%), $2,500 '
        'possible (34%), $5,000 unlikely (4%) and $10,000 not achievable at safe size (0%). Year 1 is weaker '
        '($8.7k mean, 28% chance of a losing year).',
    ]
    L.append('## What counts as validated')
    L += [
        '* Rules, candidates and pass marks were committed before any test ran (qt/complement/PROTOCOL.md).',
        '* **Selection: 2016-22 only.** 2023-Nov 2026 was used once, for confirmation. We have seen that period '
        'before for other strategies, so a pass there is "semi-fresh" and can earn SHADOW TEST at most.',
        '* **The only truly untouched data is the forward shadow from Mon Dec 14.** Nothing can be ELIGIBLE FOR '
        'APPROVAL by Friday. That needs at least 30 forward trades, about 6-7 weeks for a Noise-like trade rate.',
        '* Every test was run with full costs, double costs, a 1-minute execution delay and a matched random-direction '
        'benchmark (300 replays). Multiple testing is corrected with Benjamini-Hochberg across all 120 tests. '
        'Yearly walk-forward was also run.',
        '* Prices: free Alpaca 1-minute ETF/spot proxies, 9:30-16:00 ET only. Gold, oil, the euro and silver trade '
        'almost 24 hours, so their overnight sessions are NOT tested. Data quality is listed per market below.',
    ]
    L.append('## Ranked comparison (2023-Nov 2026 unless marked; Topstep 50K at equal dollar risk)')
    L.append(f"1 unit = the median risk of one MNQ Noise trade (${P['unit_risk_usd']:,.0f}). Every stream trades 3 "
             "units with the approved taper rules, so all markets carry the same dollar risk. Strategy stats are per "
             "1 micro. Funded survival is at 1 unit over 120 sessions. Income is the five-account second-year "
             "average (after fees, before tax).")
    L.append('| # | Candidate | Verdict | Win | PF | $/trade | Trades/wk | Net 23-26 | Max DD | Corr w/ Noise |')
    L.append('|---|---|---|---|---|---|---|---|---|---|')
    for i, r in enumerate(R.itertuples(), 1):
        L.append(f'| {i} | {r.candidate} | {r.verdict} | {pct(r.win)} | {r.pf:.2f} | {money(r.exp_usd)} | '
                 f'{r.per_week:.1f} | {money(r.net_conf)} | {money(r.maxdd_conf)} | {r.corr_noise:.2f} |')
    L.append('')
    L.append('| # | Candidate | Pass | Pass <=10 | Pass <=20 | Fail <=20 | Median days | Funded alive | 5-acct $/mo | Confidence |')
    L.append('|---|---|---|---|---|---|---|---|---|---|')
    for i, r in enumerate(R.itertuples(), 1):
        conf = (f'2016-22 t {r.dev_t:.1f} (q {r.dev_q:.2f}); 2023-26 t {r.conf_t:.1f}')
        L.append(f'| {i} | {r.candidate} | {pct(r.ts_pass)} | {pct1(r.ts_p10)} | {pct1(r.ts_p20)} | {pct(r.ts_fail20)} | '
                 f'{r.ts_median:.0f} | {pct(r.funded120)} | {money(r.y2_monthly)} | {conf} |')
    L.append(f"Zero-edge control (Noise trades with random direction, 3 units): pass {pct(ze['pass_final'])}, "
             f"fail within 20 sessions {pct(ze['fail_20'])}. Noise beats it by {100 * (b['ts_pass'] - ze['pass_final']):.0f} points.")
    L.append('## MNQ vs MGC vs MYM, and multi-market rules (2023-26 starts)')
    L.append('| System | Pass | <=5 | <=10 | <=20 | Fail <=20 | Median days | Funded alive |')
    L.append('|---|---|---|---|---|---|---|---|')
    rows = [('MNQ Noise alone (3 units)', P['streams']['MNQ Noise']['conf']),
            ('MGC Noise alone', P['streams']['MGC Noise']['conf']), ('MYM Noise alone', P['streams']['MYM Noise']['conf']),
            ('MGC NR7 alone (best gold rule)', P['streams']['MGC NR7 breakout']['conf'])]
    for k in ('MNQ+MGC+MYM Noise | strongest-setup scanner', 'MNQ+MGC+MYM Noise | all at full size',
              'MNQ+MGC+MYM Noise | equal split', 'MNQ+MGC+MYM Noise | MNQ priority (others only while MNQ flat)',
              'MNQ+MGC+MYM best per market (DEV) | strongest-setup scanner',
              'All markets Noise (MNQ MGC MYM MES M2K MCL SIL) | strongest-setup scanner',
              'MNQ Noise + MNQ turn of month | equal split', 'MNQ Noise + MGC NR7 | equal split',
              'MNQ Noise + MNQ range fade | equal split'):
        rows.append((k.replace(' | ', ': '), P['combos'][k]['conf']))
    for u in ('1.5', '2.0', '2.5'):
        rows.append((f'MNQ Noise alone at {u} units (size yardstick)', P['noise_frontier'][u]['conf']))
    for n, e in rows:
        L.append(f"| {n} | {pct(e['pass_final'])} | {pct1(e['pass_5'])} | {pct1(e['pass_10'])} | {pct1(e['pass_20'])} | "
                 f"{pct(e['fail_20'])} | {e['median_sessions_to_pass'] or 0:.0f} | {pct(e['funded_alive_120'])} |")
    cm = P['corr_matrix_conf']; ov = P['overlap_conf_noise3']
    L += [
        f"* Daily P&L correlation with MNQ Noise (2023-26): MGC {cm['MNQ Noise']['MGC Noise']:.2f}, "
        f"MYM {cm['MNQ Noise']['MYM Noise']:.2f}. Gold is independent of Noise, but independence only helps if the "
        "added stream makes money, and gold's does not.",
        f"* Overlapping losses: on {pct(ov['share_multi_loss'])} of losing days, two or more of MNQ/MGC/MYM lost together.",
        '* "Equal split" combinations pass more often only because each trade is smaller. At the same size, MNQ Noise '
        'alone is as good or better (compare with the yardstick rows).',
        '* A trap caught and removed: a first draft of "MNQ first" used "days when Noise did not trade", which is '
        'only known after the close. That look-ahead made the range fade look great. With the real-time version the '
        'gain disappears.',
    ]
    L.append('Units vs contracts: 1 unit = $%.0f of initial risk = the median stop of one MNQ Noise trade, so on MNQ 1 unit = '
             '1 MNQ and the Combine plan is 3 units. Other markets: contracts per unit in ranking.csv (MGC Noise 2.25, MYM '
             'Noise 3.14). Fractional yardstick rows (1.5/2/2.5 units) are a measuring stick, not a tradable size.' % P['unit_risk_usd'])
    L.append('## Sizing: 1, 2 or 3 MNQ (2023-26, Noise unchanged)')
    L.append('| MNQ | Pass | Pass <=20 | Fail <=20 | Median days | Funded alive |')
    L.append('|---|---|---|---|---|---|')
    for u, e in P['frontier']['MNQ Noise'].items():
        L.append(f"| {u} | {pct(e['pass_final'])} | {pct1(e['pass_20'])} | {pct1(e['fail_20'])} | {e['median_sessions_to_pass']:.0f} | {pct(e['funded_alive_120'])} |")
    L.append('Same conclusion as Dec 13: size is the dial. 3 MNQ is fastest. 2 MNQ is the only plan above a 60% pass '
             'rate that still passes some attempts within 20 sessions. 1 MNQ almost never passes within a month. '
             'No dynamic sizing rule beat fixed size in the Dec 13 study. Nothing is changed for this week.')
    L.append('## Income with five copied accounts (MNQ Noise, Combine 3 MNQ, funded 1 MNQ, pre-tax, after fees)')
    y2 = I['eval3_fund1|year2_steady']; y1 = I['eval3_fund1|all_2017_2025']; yc = I['eval3_fund1|starts_2023_2025']
    f2 = I['eval3_fund2|year2_steady']
    L.append('| Target / month | Year 1 (all starts) | Year 1 (2023-25 starts) | Year 2 (ladder running) | Funded at 2 MNQ, year 2 |')
    L.append('|---|---|---|---|---|')
    for t in (1000, 2500, 5000, 10000):
        L.append(f"| ${t:,} | {pct(y1[f'p_{t}_per_month'])} | {pct(yc[f'p_{t}_per_month'])} | {pct(y2[f'p_{t}_per_month'])} | {pct(f2[f'p_{t}_per_month'])} |")
    L.append(f"| Mean net / year | {money(y1['net_mean'])} | {money(yc['net_mean'])} | {money(y2['net_mean'])} | {money(f2['net_mean'])} |")
    L.append(f"| Median net / year | {money(y1['net_p50'])} | {money(yc['net_p50'])} | {money(y2['net_p50'])} | {money(f2['net_p50'])} |")
    L.append(f"| Chance of a losing year | {pct(y1['p_losing_year'])} | {pct(yc['p_losing_year'])} | {pct(y2['p_losing_year'])} | {pct(f2['p_losing_year'])} |")
    L.append(f"| Fees / year | {money(y1['fees_mean'])} | {money(yc['fees_mean'])} | {money(y2['fees_mean'])} | {money(f2['fees_mean'])} |")
    L += [
        '* The five accounts copy the same signals, so a bad month hits all five at once. The simulation keeps this: '
        'every account trades the same historical days.',
        '* **$1,000/month:** realistic from year 2 (about 2 in 3). **$2,500:** about 1 in 3, and only once 3-5 funded '
        'accounts are running. **$5,000:** 4%; funding at 2 MNQ lifts it to 15% but makes a losing year more likely '
        'than not (60%). Not recommended. **$10,000:** not achievable through Topstep at safe size. As a long-term '
        'path it needs personal IBKR capital: about 11 MNQ, roughly $280k at the $26k-per-contract safety rule, '
        'and about double that if the real edge is half the backtest.',
        '* Rough personal-capital needs at backtest edge ($45/day per MNQ): $1k/mo ~1 MNQ (~$28k); $2.5k ~3 MNQ '
        '(~$70k); $5k ~5-6 MNQ (~$140k); $10k ~11 MNQ (~$280k).',
    ]
    L.append('## Verdicts (protocol section 5)')
    for r in R.itertuples():
        why = ('production baseline, keeps trading the Combine unchanged' if r.candidate == 'MNQ Noise' else
               ('failed the 2016-22 screen' if not r.A else 'failed 2023-26 confirmation'))
        if 'turn of month' in r.candidate:
            why += '; strong 2023-26 on all indices, logged in shadow for information only'
        L.append(f'* **{r.candidate}**: {r.verdict}. {why}.')
    L.append('## Data quality per market')
    from .data import SPEC
    for m, sp in SPEC.items():
        L.append(f"* {m}: {sp['proxy']} proxy, {sp['quality']}")
    L.append('## This week')
    L += [
        '* Mon-Fri: Noise trades the Combine unchanged (run by the Combine bot, not by this study).',
        '* A read-only shadow logs every rule above on MNQ, MGC, MYM and the other markets each evening from free '
        'Alpaca data, including days when Noise does not trade. No orders, nothing on your Mac.',
        '* Next research steps: gold, oil and euro overnight sessions (needs the free HistData files on your Mac, '
        'only if you approve), and more families tested on Noise-flat days with causal rules.',
        '* Friday: master report with the actual Combine results (from the Combine bot thread), forward shadow stats, '
        'updated pass odds and the final verdicts.',
        'Topstep rules re-read today (help.topstep.com): 50K target $3,000, $2,000 trailing MLL, 55% consistency, 2 '
        'days minimum, flat by 3:10 PM CT. The API works on Combine and Practice, not on Live, and must run from your '
        'own device (no VPS). These match the bot config.',
    ]
    return '\n'.join(L)


def md_to_pdf(md: str, path: Path, title='Complementary strategies: preliminary'):
    W, H = 6 * inch, 10.5 * inch
    doc = SimpleDocTemplate(str(path), pagesize=(W, H), leftMargin=0.3 * inch, rightMargin=0.3 * inch,
                            topMargin=0.35 * inch, bottomMargin=0.35 * inch, title=title)
    h1 = ParagraphStyle('h1', fontName='Helvetica-Bold', fontSize=15, leading=18, spaceAfter=6)
    h2 = ParagraphStyle('h2', fontName='Helvetica-Bold', fontSize=11.5, leading=14, spaceBefore=8, spaceAfter=4,
                        textColor=colors.HexColor('#1f3b63'))
    body = ParagraphStyle('b', fontName='Helvetica', fontSize=8.6, leading=11, alignment=TA_LEFT, spaceAfter=3)
    bul = ParagraphStyle('bl', parent=body, leftIndent=9, bulletIndent=0)
    cell = ParagraphStyle('c', fontName='Helvetica', fontSize=6.3, leading=7.4)
    cellb = ParagraphStyle('cb', parent=cell, fontName='Helvetica-Bold')

    def fmt(s):
        import re
        s = s.replace('&', '&amp;').replace('<=', '&le;').replace('<', '&lt;').replace('>', '&gt;')
        return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)

    flow = []; tbl = []
    first_h2 = True

    def flush():
        nonlocal tbl
        if not tbl:
            return
        rows = [r for r in tbl if not set(''.join(r)) <= set('-| ')]
        data = [[Paragraph(fmt(c), cellb if i == 0 else cell) for c in r] for i, r in enumerate(rows)]
        n = len(rows[0])
        wts = [2.4 if rows[0][j] in ('Candidate', 'System') else (0.45 if rows[0][j] == '#' else 1.0) for j in range(n)]
        tot = W - 0.6 * inch
        t = Table(data, colWidths=[tot * w / sum(wts) for w in wts], repeatRows=1)
        t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.25, colors.grey),
                               ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8eef7')),
                               ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 2),
                               ('RIGHTPADDING', (0, 0), (-1, -1), 2)]))
        flow.append(t); flow.append(Spacer(1, 4)); tbl = []

    for line in md.split('\n'):
        if line.startswith('|'):
            tbl.append([c.strip() for c in line.strip('|').split('|')]); continue
        flush()
        if line.startswith('# '):
            flow.append(Paragraph(fmt(line[2:]), h1))
        elif line.startswith('## '):
            if not first_h2 and any(k in line for k in ('Ranked', 'MNQ vs', 'Income', 'Verdicts')):
                flow.append(PageBreak())
            first_h2 = False
            flow.append(Paragraph(fmt(line[3:]), h2))
        elif line.startswith('* '):
            flow.append(Paragraph(fmt(line[2:]), bul, bulletText='•'))
        elif line.startswith('  * '):
            flow.append(Paragraph(fmt(line[4:]), ParagraphStyle('bl2', parent=bul, leftIndent=20, bulletIndent=10),
                                  bulletText='–'))
        elif line.strip():
            flow.append(Paragraph(fmt(line), body))
    flush()
    doc.build(flow)


def main(out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    R, P, I, S = load()
    md = build_md(R, P, I, S)
    Path('docs/complement').mkdir(parents=True, exist_ok=True)
    Path('docs/complement/PRELIMINARY_REPORT.md').write_text(md)
    (out / 'PRELIMINARY_REPORT.md').write_text(md)
    md_to_pdf(md, out / 'Complementary_Strategies_Preliminary_2026-12-13.pdf')
    return md


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '/tmp/complement_report')

"""Run stage D (Topstep at equal dollar risk) on the selected streams and multi-market rules -> data/complement/prop.json"""
from __future__ import annotations

import json
import sys

from . import prop as P
from .study import OUT

SEL = {
    'MNQ Noise': ('MNQ', 'N', 'noise'),
    'MNQ ORB': ('MNQ', 'O', 'orb_frozen'),
    'MNQ range fade': ('MNQ', 'R', 'S120_z0.5'),
    'MNQ NR4 breakout': ('MNQ', 'V', 'nr4'),
    'MNQ turn of month': ('MNQ', 'C', 'turn_of_month'),
    'MGC Noise': ('MGC', 'N', 'noise'),
    'MGC NR7 breakout': ('MGC', 'V', 'nr7'),
    'MGC ORB': ('MGC', 'O', 'orb_frozen'),
    'MYM Noise': ('MYM', 'N', 'noise'),
    'MYM ORB': ('MYM', 'O', 'orb_frozen'),
    'MYM turn of month': ('MYM', 'C', 'turn_of_month'),
}
EXTRA = {
    'MES Noise': ('MES', 'N', 'noise'),
    'MES ORB': ('MES', 'O', 'orb_frozen'),
    'MES turn of month': ('MES', 'C', 'turn_of_month'),
    'M2K Noise': ('M2K', 'N', 'noise'),
    'MCL Noise': ('MCL', 'N', 'noise'),
    'M6E Noise': ('M6E', 'N', 'noise'),
    'SIL Noise': ('SIL', 'N', 'noise'),
    'MBT Noise': ('MBT', 'N', 'noise'),
}
GROUPS = {
    'MNQ+MGC+MYM Noise': ['MNQ Noise', 'MGC Noise', 'MYM Noise'],
    'MNQ+MGC+MYM best per market (DEV)': ['MNQ Noise', 'MGC NR7 breakout', 'MYM ORB'],
    'MNQ Noise + MNQ range fade': ['MNQ Noise', 'MNQ range fade'],
    'MNQ Noise + MNQ turn of month': ['MNQ Noise', 'MNQ turn of month'],
    'MNQ Noise + MGC NR7': ['MNQ Noise', 'MGC NR7 breakout'],
    'MNQ Noise + MNQ ORB': ['MNQ Noise', 'MNQ ORB'],
    'All markets Noise (MNQ MGC MYM MES M2K MCL SIL)': ['MNQ Noise', 'MGC Noise', 'MYM Noise', 'MES Noise', 'M2K Noise',
                                                         'MCL Noise', 'SIL Noise'],
    'MNQ Noise + MES Noise': ['MNQ Noise', 'MES Noise'],
}


def main(extra_sel=None, extra_groups=None):
    sel = dict(SEL); sel.update(EXTRA); sel.update(extra_sel or {})
    groups = dict(GROUPS); groups.update(extra_groups or {})
    res, streams, D = P.main(sel)
    sessions = P.sessions_all()
    res['combos'] = P.combos(streams, groups, sessions)
    res['noise_frontier'] = P.noise_frontier(sessions)
    res['zero_edge'] = P.noise_frontier(sessions, units=(3.0,), flips=10)
    import pandas as pd
    prim = [c for c in ('MNQ Noise', 'MGC Noise', 'MYM Noise', 'MGC NR7 breakout', 'MYM ORB') if c in D]
    x = D.loc[(D.index >= pd.Timestamp('2023-01-01')) & (D.index <= pd.Timestamp('2026-11-30')), prim]
    res['corr_matrix_conf'] = x.corr().round(3).to_dict()
    res['overlap_conf_noise3'] = P.streak_overlap(x[[c for c in ('MNQ Noise', 'MGC Noise', 'MYM Noise') if c in x]])
    (OUT / 'prop.json').write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == '__main__':
    main()

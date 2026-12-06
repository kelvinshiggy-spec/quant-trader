"""DEV selection (PROTOCOL.md section 6). Reads data/ict/results/dev/*.parquet, writes dev_selection.json and
dev_all.parquet. Nothing here reads holdout data."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from .run import DEFAULTS, GROUP, OUT, cfg_id

STOCKS = {'AAPL', 'MSFT', 'NVDA', 'AMZN', 'META', 'GOOGL', 'TSLA', 'AMD', 'AVGO', 'NFLX', 'JPM', 'BAC',
          'XOM', 'UNH', 'LLY', 'COST', 'WMT', 'ORCL', 'CRM', 'INTC', 'BA', 'MU'}


def asset_group(sym, kind):
    if kind == 'crypto_alpaca':
        return 'crypto (Alpaca)'
    if kind == 'crypto_binance':
        return 'crypto (Binance, true order flow)'
    if kind == 'hist':
        return 'FX / index CFDs (HistData)'
    if sym in STOCKS:
        return 'large-cap stocks'
    if sym in ('XLK', 'XLF', 'XLE', 'SMH'):
        return 'sector ETFs'
    return 'futures proxies (ETFs)'


def bh(p, q=0.10):
    p = np.asarray(p, float); n = len(p)
    order = np.argsort(p); ranked = p[order]
    thr = q * (np.arange(1, n + 1) / n)
    ok = ranked <= thr
    k = np.max(np.where(ok)[0]) + 1 if ok.any() else 0
    out = np.zeros(n, bool); out[order[:k]] = True
    return out


def load_dev():
    D = pd.concat([pd.read_parquet(p) for p in sorted((OUT / 'dev').glob('*.parquet'))
                   if not p.name.endswith('default_daily.parquet')], ignore_index=True)
    D['asset_group'] = [asset_group(s, k) for s, k in zip(D['sym'], D['kind'])]
    return D


def pooled(D):
    """Equal-weight daily R of each family's pre-declared default variant across the instruments of a group."""
    rows = []
    daily = {}
    for p in sorted((OUT / 'dev').glob('*.default_daily.parquet')):
        sym = p.name.split('.')[0]
        daily[sym] = pd.read_parquet(p)
    kinds = D.drop_duplicates('sym').set_index('sym')['kind'].to_dict()
    for fam in DEFAULTS:
        by_group = {}
        for sym, df in daily.items():
            if fam in df:
                g = asset_group(sym, kinds.get(sym, 'equity'))
                by_group.setdefault(g, []).append(df[fam].rename(sym))
        for g, cols in by_group.items():
            M = pd.concat(cols, axis=1)
            port = M.mean(axis=1, skipna=True)     # R per day per instrument traded (equal weight)
            port.index = pd.to_datetime(port.index)
            t = port.mean() / (port.std(ddof=1) / np.sqrt(len(port))) if len(port) > 2 else 0
            yr = port.groupby(port.index.year).sum()
            rows.append(dict(family=fam, group=GROUP[fam], asset_group=g, n_instruments=M.shape[1],
                             days=len(port), meanR_day=float(port.mean()), t=float(t),
                             p=float(norm.sf(t)), yrs=len(yr), yrs_pos=int((yr > 0).sum()),
                             cfg=cfg_id(fam, DEFAULTS[fam])))
    return pd.DataFrame(rows)


def main():
    D = load_dev()
    tested = D[D['n'] > 0].copy()
    tested['p_rand'] = tested['p_rand'].fillna(1.0)
    # global BH across cloud + Mac tests (Mac p-values < 0.01 enter as their reported cumulative counts per decade,
    # spread evenly inside each decade; the rest > 0.01 cannot change a threshold this far below 0.01)
    macp = []
    mac = json.loads((OUT / 'mac_dev_digest.json').read_text()) if (OUT / 'mac_dev_digest.json').exists() else None
    if mac:
        cc = mac['p_rand_cumulative_counts']; lo_ = 0.0; prev = 0
        for key in ('0', '1e-6', '1e-5', '1e-4', '1e-3', '1e-2'):
            hi_ = float(key); c = cc[key] - prev; prev = cc[key]
            macp += [0.0] * c if hi_ == 0 else list(np.linspace(lo_, hi_, c + 2)[1:-1])
            lo_ = hi_
        macp += [1.0] * (mac['n_tests'] - len(macp))
    allp = np.r_[tested['p_rand'].to_numpy(), macp]
    flags = bh(allp)
    tested['bh_rand'] = flags[:len(tested)]
    thr = float(np.max(allp[flags])) if flags.any() else 0.0
    if mac:   # Mac rows that met the non-BH DEV rules join the candidate pool on equal terms
        rows = pd.DataFrame(mac['kept'])
        rows['params'] = [json.dumps(x) for x in rows['params']]
        rows['bh_rand'] = rows['p_rand'] <= thr
        tested = pd.concat([tested, rows], ignore_index=True)
    need = np.where(tested['yrs'] >= 6, 4, np.ceil(0.6 * tested['yrs']))
    tested['dev_pass'] = ((tested['n'] >= 100) & (tested['meanR'] > 0) & (tested['pf'] >= 1.10) &
                          (tested['t'] >= 2.0) & (tested['yrs_pos'] >= need) & tested['bh_rand'])
    tested['dev_pass_no_bh'] = ((tested['n'] >= 100) & (tested['meanR'] > 0) & (tested['pf'] >= 1.10) &
                                (tested['t'] >= 2.0) & (tested['yrs_pos'] >= need) & (tested['p_rand'] < 0.05))
    tested.to_parquet(OUT / 'dev_all.parquet')
    cand = tested[tested['dev_pass']].sort_values('t', ascending=False).head(25)
    # secondary track (amendment 3): best DEV configs that meet every rule except the BH correction
    sec = tested[tested['dev_pass_no_bh'] & ~tested['dev_pass']].sort_values('t', ascending=False).head(10)
    P = pooled(D)
    P['bh'] = bh(P['p'].to_numpy()) if len(P) else []
    Pc = P[(P['t'] >= 2.0) & (P['meanR_day'] > 0) & P['bh']]
    Pc = Pc.sort_values('t', ascending=False).drop_duplicates('family')
    P.to_csv(OUT / 'dev_pooled.csv', index=False)
    sel = dict(
        written_utc=pd.Timestamp.utcnow().isoformat(), bh_threshold=thr, n_tests_total=int(len(allp)),
        n_tests=int(len(tested)), n_instruments=int(tested['sym'].nunique()),
        n_dev_pass=int(tested['dev_pass'].sum()), n_dev_pass_without_bh=int(tested['dev_pass_no_bh'].sum()),
        candidates=[dict(sym=r.sym, family=r.family, cfg=r.cfg, params=json.loads(r.params), dev_t=r.t,
                         dev_meanR=r.meanR, dev_n=int(r.n), dev_pf=r.pf, dev_p_rand=r.p_rand)
                    for r in cand.itertuples()],
        secondary=[dict(sym=r.sym, family=r.family, cfg=r.cfg, params=json.loads(r.params), dev_t=r.t,
                        dev_meanR=r.meanR, dev_n=int(r.n), dev_pf=r.pf, dev_p_rand=r.p_rand)
                   for r in sec.itertuples()],
        pooled_candidates=[dict(family=r.family, asset_group=r.asset_group, cfg=r.cfg, dev_t=r.t,
                                dev_meanR_day=r.meanR_day) for r in Pc.itertuples()],
    )
    (OUT / 'dev_selection.json').write_text(json.dumps(sel, indent=1, default=float))
    print(json.dumps({k: v for k, v in sel.items() if k not in ('candidates', 'pooled_candidates')}, indent=1))
    print('candidates', len(sel['candidates']), 'pooled', len(sel['pooled_candidates']))


if __name__ == '__main__':
    main()

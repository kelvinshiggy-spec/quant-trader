import itertools, json, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from .sweep import load, k_orb, k_gapfade, k_orfade, k_vwaprev, k_powerhour, k_gapgo, k_midbreak, summarise
from .fetch import ROOT

GRIDS = {
    'orb': [dict(or_n=a, stop_k=b, tgt_r=c, cutoff=d, long_only=e, exit_m=f) for a, b, c, d, e, f in itertools.product(
        (5, 15, 30), (0.0, 0.25, 0.5, 0.75, 1.0), (0.0, 2.0, 3.0), (60, 120, 360), (0, 1), (389, 150)) if d > a],
    'gapfade': [dict(gap_min=a, conf_n=b, stop_k=c, tgt_mode=d, cutoff=e) for a, b, c, d, e in itertools.product(
        (0.02, 0.03, 0.04, 0.05, 0.07), (5, 15, 30), (0.0, 0.5, 1.0), (0, 1, 2), (120, 360))],
    'orfade': [dict(or_n=a, window=b, tgt_mode=c, cutoff=d) for a, b, c, d in itertools.product(
        (5, 15, 30), (5, 15, 30), (0, 1), (120, 360))],
    'vwaprev': [dict(k=a, start=b, end=c, stop_k=d) for a, b, c, d in itertools.product(
        (0.5, 0.75, 1.0, 1.5), (60, 120, 180), (300, 360), (0.5, 1.0))],
    'gapgo': [dict(gap_min=a, or_n=b, stop_k=c, tgt_r=d, cutoff=e) for a, b, c, d, e in itertools.product(
        (0.02, 0.04, 0.07), (5, 15, 30), (0.0, 0.5, 1.0), (0.0, 2.0), (60, 120, 360)) if e > b],
    'midbreak': [dict(rng_end=a, start=b, stop_k=c, tgt_r=d) for a, b, c, d in itertools.product(
        (60, 120), (120, 180, 240), (0.0, 0.5, 1.0), (0.0, 2.0)) if b >= a],
    'powerhour': [dict(start=a, move_k=b, near_k=c) for a, b, c in itertools.product((300, 330, 350), (0.5, 1.0, 1.5), (0.1, 0.25))],
}
_C = {}


def _get(uni):
    if uni not in _C:
        X, M = load(uni)
        _C[uni] = (X, M, M['prev_atr14'].to_numpy(np.float64), M['prev_c'].to_numpy(np.float64),
                   M['c_open'].to_numpy(np.float64), M['c_day'].to_numpy(np.float64))
    return _C[uni]


def run_one(fam, uni, p, X, atr, pc, co, cd):
    if fam == 'orb':
        return k_orb(X, atr, co, cd, p['or_n'], p['stop_k'], p['tgt_r'], p['cutoff'], p['long_only'], p['exit_m'])
    if fam == 'gapfade':
        return k_gapfade(X, atr, pc, co, cd, p['gap_min'], p['conf_n'], p['stop_k'], p['tgt_mode'], p['cutoff'])
    if fam == 'orfade':
        return k_orfade(X, atr, co, cd, p['or_n'], p['window'], p['tgt_mode'], p['cutoff'])
    if fam == 'vwaprev':
        return k_vwaprev(X, atr, co, cd, p['k'], p['start'], p['end'], p['stop_k'])
    if fam == 'gapgo':
        return k_gapgo(X, atr, pc, co, cd, p['gap_min'], p['or_n'], p['stop_k'], p['tgt_r'], p['cutoff'])
    if fam == 'midbreak':
        return k_midbreak(X, atr, co, cd, p['rng_end'], p['start'], p['stop_k'], p['tgt_r'])
    return k_powerhour(X, atr, co, cd, p['start'], p['move_k'], p['near_k'])


def job(args):
    fam, uni, plist = args
    X, M, atr, pc, co, cd = _get(uni)
    X = X.astype(np.float64) if X.dtype != np.float64 else X
    out = []
    for p in plist:
        res = run_one(fam, uni, p, X, atr, pc, co, cd)
        s = summarise(res, M)
        out.append(dict(family=fam, universe=uni, params=p, **{f'{k}_{kk}': vv for k, d in s.items() for kk, vv in d.items()}))
    return out


if __name__ == '__main__':
    t0 = time.time()
    jobs = []
    for uni in ('1b', '200m'):
        for fam, g in GRIDS.items():
            if len(sys.argv) > 1 and fam not in sys.argv[1:]:
                continue
            for i in range(0, len(g), 30):
                jobs.append((fam, uni, g[i:i + 30]))
    rows = []
    with ProcessPoolExecutor(4) as ex:
        for k, r in enumerate(ex.map(job, jobs)):
            rows += r
            if k % 10 == 0:
                print(k, len(jobs), round(time.time() - t0), flush=True)
    R = pd.DataFrame(rows)
    R['params'] = R['params'].map(json.dumps)
    out = ROOT / ('sweep_results.parquet' if len(sys.argv) == 1 else 'sweep_results_' + '_'.join(sys.argv[1:]) + '.parquet')
    R.to_parquet(out)
    print('done', len(R), round(time.time() - t0))

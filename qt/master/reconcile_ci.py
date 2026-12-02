"""Reconciles the two challenge-pass confidence intervals in VALIDATION_REPORT.md (34-84% vs 28-80%).

No new optimisation: same frozen champion, same 150K / f 0.15 / 1 MNQ configuration, same 20-day block bootstrap.
Cause of the disagreement: both earlier runs drew only 200 resampled histories x 50 challenge starts and took the
5th/95th percentile of the 200 per-history pass rates. With 50 starts each, binomial noise inside every history
(sd ~ sqrt(.6*.4/50) = 7 points) widens the interval, and 200 draws make the tails seed-dependent.
Canonical method (pre-stated here before running): 1,000 resampled 1,500-day histories, ALL overlapping starts in
each (1,250 per history), percentile interval; repeated with seeds 7 and 11 to show the remaining Monte Carlo error.
Added after the first run (2026-12-02): the same method on resampled histories of the FULL observed length
(2,700 days), which is the standard bootstrap of the observed pass rate; the 1,500-day version measures how much a
6-year window can vary. Neither variant changes the acceptance gate. Also reported: a Wilson interval on the historical pass rate using effective N = trading days / mean challenge length."""
from __future__ import annotations
import json, sys, time
import numpy as np
sys.path.insert(0, '.')
from qt.master.engine import run
from qt.master.risk import arrays
from qt.master.validate import normalized, today_arrays, summarize, run_challenges, block_boot, HZ

SIZE, F, L, NB = 150, 0.15, 1500, 1000


def wilson(p, n, z=1.645):
    d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(float(c - h), 3), round(float(c + h), 3)]


def boot(z, w, b, sigma, seed, nb=NB, starts=None, L=L):
    rng = np.random.default_rng(seed); prs = []
    for _ in range(nb):
        zb, wb, bb = block_boot(z, w, b, L, rng)
        Pb, Wb, Bb, _ = today_arrays(zb, wb, bb, sigma, SIZE, F)
        st_ = np.arange(0, L - HZ) if starts is None else rng.integers(0, L - HZ, starts)
        st = np.array([r[0] for r in run_challenges(Pb, Wb, Bb, SIZE, st_, L)])
        prs.append(float((st == 1).mean()))
    prs = np.array(prs)
    return dict(histories=nb, starts_per_history=int(len(st_)), mean=round(float(prs.mean()), 3),
                ci90=[round(float(np.quantile(prs, .05)), 3), round(float(np.quantile(prs, .95)), 3)])


if __name__ == '__main__':
    t0 = time.time()
    S = run('QQQ'); z, w, b, d = normalized(S)
    sigma = float(arrays(S)[3][-1])
    P, W, B, n = today_arrays(z, w, b, sigma, SIZE, F)
    end = len(P); h = summarize(P, W, B, SIZE, 1.0, np.arange(0, end - 20), end, fund=False)
    res = run_challenges(P, W, B, SIZE, np.arange(0, end - 20), end)
    nd = np.array([r[1] for r in res]); mean_len = float(nd.mean())
    neff = end / mean_len
    out = {'contracts': n, 'sigma_per_MNQ': round(sigma), 'history_pass': round(h['pass_rate'], 3), 'history_n_starts': h['n'],
           'mean_challenge_days': round(mean_len, 1), 'effective_independent_challenges': round(neff, 1),
           'wilson90_effective_n': wilson(h['pass_rate'], neff)}
    out['old_method_seed7'] = boot(z, w, b, sigma, 7, nb=200, starts=50)
    out['old_method_seed11'] = boot(z, w, b, sigma, 11, nb=200, starts=50)
    out['canonical_seed7'] = boot(z, w, b, sigma, 7)
    out['canonical_seed11'] = boot(z, w, b, sigma, 11)
    out['full_length_seed7'] = boot(z, w, b, sigma, 7, L=len(z))
    out['full_length_seed11'] = boot(z, w, b, sigma, 11, L=len(z))
    out['seconds'] = round(time.time() - t0)
    print(json.dumps(out, indent=1))
    json.dump(out, open('data/fl/ci_reconcile.json', 'w'), indent=1)

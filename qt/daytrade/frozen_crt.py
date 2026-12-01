"""Frozen CRT + FVG futures configuration (the one that scored PF 1.24 on 2026, enh_score.py fut).

  Strategy : CRT 60-minute candles, 5-minute FVG, limit at the FVG near edge, stop = sweep extreme, target 2R.
  Setup score: L2 logistic regression (l2=10) on FEATS, fit on 2024 futures-proxy trades (SPY/QQQ/IWM/DIA/GLD,
               win = gross - 1.4 bps > 0), standardised with 2024 mean/std; take trades whose score is in the top 15%
               of the 2024 score distribution. Cost filter: round-trip cost <= 15% of the stop distance.
`python -m qt.daytrade.frozen_crt freeze` writes data/crt/frozen_crt.json once; afterwards it is only READ.
"""
from __future__ import annotations
import json
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.crt_orb import ROOT
from qt.daytrade.enh_score import FEATS, logit_fit

PROXY = ['SPY', 'QQQ', 'IWM', 'DIA', 'GLD']
FUT_RT = 1.4e-4
PATH = ROOT / 'frozen_crt.json'


def freeze():
    if PATH.exists():
        raise SystemExit('already frozen')
    T = pd.read_parquet(ROOT / 'enh_trades.parquet')
    T = T[(T['config'] == 'CRT60') & ~T['missed'] & T['symbol'].isin(PROXY)].copy()
    T['date'] = pd.to_datetime(T['date'])
    T['cost_R'] = FUT_RT / T['risk']
    tr = (T['date'].dt.year == 2024).to_numpy()
    X = T[FEATS].astype(float)
    mu, sd = X[tr].mean(), X[tr].std().replace(0, 1)
    Z = ((X - mu) / sd).fillna(0).clip(-4, 4).to_numpy()
    w = logit_fit(Z[tr], ((T['gross'] - FUT_RT).to_numpy()[tr] > 0).astype(float), l2=10.0)
    sc = np.c_[np.ones(len(Z)), Z] @ w
    thr = float(np.quantile(sc[tr], 0.85))
    PATH.write_text(json.dumps(dict(feats=FEATS, mu=mu.tolist(), sd=sd.tolist(), w=w.tolist(), threshold=thr,
                                    cost_R_max=0.15, fut_rt=FUT_RT, frozen_utc=pd.Timestamp.utcnow().isoformat()), indent=1))
    print(json.loads(PATH.read_text()))


def select(T):
    """Rows of CRT60 trades that the frozen configuration would take (T must carry FEATS and gross, risk)."""
    F = json.loads(PATH.read_text())
    T = T.copy()
    T['cost_R'] = F['fut_rt'] / T['risk']
    Z = ((T[F['feats']].astype(float) - np.array(F['mu'])) / np.array(F['sd'])).fillna(0).clip(-4, 4).to_numpy()
    sc = np.c_[np.ones(len(Z)), Z] @ np.array(F['w'])
    return T[(sc >= F['threshold']) & (T['cost_R'] <= F['cost_R_max'])]


if __name__ == '__main__':
    freeze()

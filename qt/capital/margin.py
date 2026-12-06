"""IBKR margin facts and minimum safe starting capital per instrument.

Margins: IBKR "Futures & FOPs Margin Requirements", residents of the United States, risk-based margin (official page
interactivebrokers.com/en/trading/margin-futures-fops.php, stored copy dated 2026-10-26, read 2026-12-06). IBKR sets
these from the exchange and can change them daily; re-check before going live. IBKR's intraday window for index futures
ends 15:45 ET (marginFuturesIntradayCA page) while the champion can hold until 15:59 ET, so the binding number is the
OVERNIGHT initial margin.

Minimum safe capital per contract. Drawdowns come from a 20-day block bootstrap of the frozen champion's daily P&L
(2017-2026), 3-year paths, with the edge HAIRCUT TO HALF (live results are usually worse than a backtest):
  minimum  = overnight margin + 99th pct 3-year max drawdown      (can still post margin after a very bad stretch)
  safe     = max(minimum, 95th pct 3-year max drawdown / 0.30)    (a bad stretch costs at most ~30% of the account)
The 'safe' figure is the one the personal profile uses."""
from __future__ import annotations

import math

import numpy as np

SOURCE = ("https://www.interactivebrokers.com/en/trading/margin-futures-fops.php (US residents, risk-based; "
          "stored copy 2026-10-26, read 2026-12-06)")

# USD per contract: intraday initial, intraday maintenance, overnight initial, overnight maintenance
IBKR_FUTURES = {
    'MNQ': dict(name='Micro E-mini Nasdaq-100', intraday_initial=4484.07, intraday_maint=3316.31,
                overnight_initial=6405.81, overnight_maint=4737.59, mnq_equiv=1.0, validated=True),
    'NQ': dict(name='E-mini Nasdaq-100', intraday_initial=44840.70, intraday_maint=33163.12,
               overnight_initial=64058.15, overnight_maint=47375.89, mnq_equiv=10.0, validated=True),
    'MES': dict(name='Micro E-mini S&P 500', intraday_initial=2412.82, intraday_maint=1821.47,
                overnight_initial=3446.89, overnight_maint=2602.10, mnq_equiv=None, validated=False),
    'ES': dict(name='E-mini S&P 500', intraday_initial=24128.21, intraday_maint=18214.70,
               overnight_initial=34468.875, overnight_maint=26021.0, mnq_equiv=None, validated=False),
    'MYM': dict(name='Micro E-mini Dow', intraday_initial=1235.19, intraday_maint=1074.08,
                overnight_initial=1764.56, overnight_maint=1534.40, mnq_equiv=None, validated=False),
    'M2K': dict(name='Micro E-mini Russell 2000', intraday_initial=871.976, intraday_maint=758.24,
                overnight_initial=1245.68, overnight_maint=1083.20, mnq_equiv=None, validated=False),
}

# QQQ shares: 1 MNQ ~ 82 QQQ shares of P&L (champion trade log: QQQ points x 82 = MNQ dollars).
QQQ_SHARES_PER_MNQ = 82
IBKR_STOCK_COMMISSION = dict(pro_fixed_per_share=0.005, pro_fixed_min=1.00, pro_tiered_per_share=0.0035,
                             pro_tiered_min=0.35, source='interactivebrokers.com/en/pricing/commissions-stocks.php, read 2026-12-06')
IBKR_FUTURES_COMMISSION = dict(micro_per_side=0.25, emini_per_side=0.85, plus='exchange + regulatory fees',
                               source='interactivebrokers.com/en/pricing/commissions-futures.php, read 2026-12-06')
DD_SAFE_SHARE = 0.30


EDGE_HAIRCUT = 0.5
DD_HORIZON = 756


def bootstrap_drawdowns(P: np.ndarray, n_paths: int = 4000, horizon: int = DD_HORIZON, block: int = 20, seed: int = 11) -> np.ndarray:
    """Max drawdown (positive $) of n_paths block-bootstrapped equity paths of daily P&L P (1 unit)."""
    rng = np.random.default_rng(seed)
    nb = math.ceil(horizon / block)
    starts = rng.integers(0, len(P) - block, size=(n_paths, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_paths, -1)[:, :horizon]
    eq = np.cumsum(P[idx], axis=1)
    peak = np.maximum.accumulate(np.maximum(eq, 0.0), axis=1)
    return (peak - eq).max(axis=1)


def historical_max_dd(P: np.ndarray) -> float:
    eq = np.cumsum(P)
    return float((np.maximum.accumulate(np.maximum(eq, 0.0)) - eq).max())


def min_capital_table(P_mnq: np.ndarray, qqq_price: float) -> list[dict]:
    """P_mnq: champion daily P&L for 1 MNQ (today's contract value). Returns one row per instrument."""
    Ph = P_mnq - EDGE_HAIRCUT * P_mnq.mean()
    dd = bootstrap_drawdowns(Ph)
    d95, d99 = float(np.quantile(dd, 0.95)), float(np.quantile(dd, 0.99))
    hist = historical_max_dd(P_mnq)
    yr = float(P_mnq.mean() * 252)           # backtest average (not haircut); haircut return shown separately
    yr_h = float(Ph.mean() * 252)
    rows = []
    for sym, m in IBKR_FUTURES.items():
        if not m['validated']:
            rows.append(dict(instrument=sym, name=m['name'], margin_overnight_initial=m['overnight_initial'],
                             margin_intraday_initial=m['intraday_initial'], eligible=False,
                             why='champion is Nasdaq-only (S&P/Dow/Russell versions lost money in the Dec 6 study)'))
            continue
        k = m['mnq_equiv']
        minimum = m['overnight_initial'] + k * d99
        safe = max(minimum, k * d95 / DD_SAFE_SHARE)
        rows.append(dict(instrument=sym, name=m['name'], unit='1 contract', mnq_equiv=k,
                         margin_overnight_initial=m['overnight_initial'], margin_intraday_initial=m['intraday_initial'],
                         dd_hist=round(k * hist), dd95_3y_half_edge=round(k * d95), dd99_3y_half_edge=round(k * d99),
                         backtest_year=round(k * yr), half_edge_year=round(k * yr_h), minimum=round(minimum, -2),
                         safe=round(safe, -2), eligible=True, safe_return_pct_half_edge=round(100 * k * yr_h / safe, 1)))
    # QQQ shares in a cash account: no leverage, no PDT; 1 share ~ 1/82 MNQ. Unit = 82 shares (1 MNQ equivalent).
    notional = QQQ_SHARES_PER_MNQ * qqq_price
    safe_q = max(2 * notional, d95 / DD_SAFE_SHARE)
    rows.append(dict(instrument='QQQ', name='Invesco QQQ shares in a cash account (82 shares = 1 MNQ of P&L)', unit='82 shares',
                     mnq_equiv=1.0, margin_overnight_initial=round(notional), margin_intraday_initial=round(notional),
                     dd_hist=round(hist), dd95_3y_half_edge=round(d95), dd99_3y_half_edge=round(d99), backtest_year=round(yr),
                     half_edge_year=round(yr_h), minimum=round(notional, -2), safe=round(safe_q, -2), eligible=True,
                     safe_return_pct_half_edge=round(100 * yr_h / safe_q, 1),
                     why=('cash account: no leverage and no day-trading minimum, but you pay full price for the shares. '
                          'Sales settle the next day and a third of champion days have 2+ trades, so the safe size keeps '
                          'half the cash free (2x notional). Small sizes are possible, but IBKR Pro charges a $0.35-$1.00 '
                          'minimum per order against an average trade of ~$0.34/share (~$0.17 at half edge): below ~30 '
                          'shares, costs take 20%+ of the edge. FINRA removed the $25k day-trading minimum for margin '
                          'accounts (Notice 26-10, effective 2026-06-04, firms may phase in to 2027-10-20); IBKR\'s '
                          'implementation date is not verified.')))
    return rows

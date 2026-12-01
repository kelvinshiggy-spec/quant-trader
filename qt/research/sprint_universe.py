"""Universes for the Dec-2026 profitability sprint.

UNIVERSE A (development): the symbols every earlier research round used (qt/universe.py).
UNIVERSE B (untouched validation): liquid US stocks, ETFs and coins that NO earlier research round,
parameter choice or strategy selection has used. Chosen by rule before any result was seen: large,
liquid S&P 100-style names not already in A, plus the most-traded mid/large caps active day traders
scan, plus broad/sector/thematic ETFs not in A. B is only evaluated once, after configurations are frozen.
Known bias: the list is chosen in 2026, so it contains survivors.
"""
from ..universe import ASSET_CLASS_SET, CRYPTO, DAILY_UNIVERSE, INDEX_ETFS, INTRADAY_UNIVERSE, SECTOR_ETFS

A_INTRADAY = list(INTRADAY_UNIVERSE)
A_DAILY = list(DAILY_UNIVERSE)
A_CRYPTO = list(CRYPTO)

B_STOCKS = ["ORCL", "CRM", "ADBE", "QCOM", "TXN", "AMAT", "CSCO", "IBM", "ACN", "INTU", "NOW", "V", "MA",
            "BAC", "WFC", "GS", "MS", "C", "AXP", "BLK", "SCHW", "HD", "LOW", "COST", "WMT", "TGT", "NKE",
            "SBUX", "MCD", "KO", "PEP", "PG", "PM", "MO", "JNJ", "PFE", "MRK", "ABBV", "TMO", "ABT", "DHR",
            "AMGN", "GILD", "BMY", "CVS", "CVX", "COP", "GE", "HON", "DE", "LMT", "RTX", "UPS", "UNP", "DIS",
            "CMCSA", "T", "VZ", "TMUS", "PYPL", "UBER", "BKNG", "LIN", "NEE", "DUK", "SO", "MDT", "ISRG",
            "SPGI", "MET",
            # high-volume names active traders scan
            "SMCI", "MSTR", "HOOD", "SOFI", "RIVN", "SNOW", "SHOP", "CRWD", "PANW", "ARM", "MRVL", "ANET", "DELL"]
B_ETFS = ["ACWI", "VEA", "VWO", "EWZ", "FXI", "EWG", "INDA", "AGG", "BND", "EMB", "IAU", "XME", "ITB",
          "XHB", "IBB", "KWEB", "ARKK", "TAN", "XOP", "OIH"]
B_INTRADAY = B_STOCKS + B_ETFS
B_DAILY = B_STOCKS + B_ETFS
B_CRYPTO = ["AVAX/USD", "LINK/USD", "DOGE/USD", "LTC/USD", "BCH/USD", "UNI/USD", "AAVE/USD", "DOT/USD",
            "XRP/USD"]

ALL_DAILY = list(dict.fromkeys(A_DAILY + B_DAILY))
ALL_INTRADAY = list(dict.fromkeys(A_INTRADAY + B_INTRADAY))
ALL_CRYPTO = A_CRYPTO + ["PAXG/USD"] + B_CRYPTO

# 15-minute crypto (slow to download from Alpaca) and 1-minute stocks (heavy) use smaller sets.
CRYPTO_15 = ["BTC/USD", "ETH/USD", "SOL/USD", "AVAX/USD", "LINK/USD", "DOGE/USD", "LTC/USD"]
ONE_MIN_A = ["SPY", "QQQ", "IWM", "NVDA", "TSLA", "AAPL", "AMD", "META", "MSFT", "AMZN"]
ONE_MIN_B = ["ORCL", "CRM", "BAC", "WMT", "COST", "V", "HOOD", "SMCI", "MSTR", "UBER"]
ONE_MIN = ONE_MIN_A + ONE_MIN_B

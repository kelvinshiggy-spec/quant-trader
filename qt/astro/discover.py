"""Dynamic asset discovery: every instrument this project can reach for free, with an exclusion log.

Sources reachable from the research environment (checked 2026-12-05):
* Alpaca trading API /v2/assets: all US equities and ETFs, ACTIVE and INACTIVE (delisted names keep their SIP history,
  which removes most survivorship bias), and all Alpaca crypto pairs.
* GitHub-hosted public mirrors of FRED / EIA daily series (datasets/* repos): 22 spot FX rates vs USD since 1971,
  WTI and Brent crude spot, Henry Hub natural gas spot. Close-only reference series, not directly tradable at Alpaca.
Not reachable / not free (documented, never purchased): CME futures history, tick FX with bid/ask, international
exchange listings, bond cash prices, Yahoo/Stooq/FRED direct, NOAA space weather, JPL ephemeris files.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests

TRADE_API = "https://paper-api.alpaca.markets/v2/assets"
EXCHANGES = {"NASDAQ", "NYSE", "ARCA", "BATS", "AMEX"}

GITHUB_SERIES = {
    # key: (url, kind, asset_class, tradable_proxy)
    "WTI_SPOT": ("https://raw.githubusercontent.com/datasets/oil-prices/main/data/wti-daily.csv", "commodity", "USO / CL futures"),
    "BRENT_SPOT": ("https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv", "commodity", "BNO / BZ futures"),
    "HENRYHUB_SPOT": ("https://raw.githubusercontent.com/datasets/natural-gas/main/data/daily.csv", "commodity", "UNG / NG futures"),
}
FX_URL = "https://raw.githubusercontent.com/datasets/exchange-rates/main/data/daily.csv"
FX_MAJORS = {"Euro", "Japan", "United Kingdom", "Switzerland", "Canada", "Australia", "New Zealand"}

ETF_WORDS = re.compile(r"\b(ETF|ETN|FUND|TRUST|ISHARES|SPDR|PROSHARES|INVESCO|VANGUARD|DIREXION|WISDOMTREE|GLOBAL X|"
                       r"VANECK|SCHWAB|ARK |FIRST TRUST|FRANKLIN|JPMORGAN .*ETF|GRAYSCALE|SELECT SECTOR|POWERSHARES|"
                       r"TEUCRIUM|UNITED STATES (OIL|NATURAL GAS|GASOLINE|COMMODITY)|SPROTT|ABRDN|AMPLIFY|ROUNDHILL)\b", re.I)
LEVERED = re.compile(r"(\b[23]X\b|-?[23]x\b|ULTRA|LEVERAGED|INVERSE|\bBEAR\b|\bBULL\b|DAILY .*SHORT|SHORT .*DAILY|"
                     r"-1X|\b2X\b|\b3X\b|1\.5X|1\.25X|\bVOLATILITY\b|VIX)", re.I)
NOT_COMMON = re.compile(r"(WARRANT|\bRIGHTS?\b|\bUNITS?\b|PREFERRED|PREF\b|DEPOSITARY SHARES REPRESENTING|NOTES DUE|"
                        r"\bDEBENTURE|\bSUBORDINATED|%|ESCROW|CONTINGENT VALUE)", re.I)

CATEGORY_RULES = [
    ("bond", re.compile(r"(TREASURY|BOND|AGGREGATE|MUNI|CREDIT|INCOME|CORPORATE|HIGH YIELD|T-BILL|TIPS|FIXED|"
                        r"\bMBS\b|LOAN|DURATION)", re.I)),
    ("currency", re.compile(r"(CURRENCYSHARES|\bDOLLAR\b|\bYEN\b|\bEURO\b TRUST|SWISS FRANC|BRITISH POUND|CANADIAN DOLLAR|"
                            r"AUSTRALIAN DOLLAR)", re.I)),
    ("commodity", re.compile(r"(GOLD|SILVER|PLATINUM|PALLADIUM|OIL|NATURAL GAS|COMMODITY|AGRICULTURE|COPPER|"
                             r"\bCORN\b|WHEAT|SOYBEAN|SUGAR|URANIUM|METALS)", re.I)),
    ("crypto_etp", re.compile(r"(BITCOIN|ETHER|ETHEREUM|SOLANA|CRYPTO|BLOCKCHAIN|XRP)", re.I)),
    ("international", re.compile(r"(MSCI|EMERGING|EUROPE|JAPAN|CHINA|INDIA|BRAZIL|GERMANY|KOREA|TAIWAN|CANADA|"
                                 r"INTERNATIONAL|EAFE|DEVELOPED|LATIN|PACIFIC|ASIA|EX-US|EX US|WORLD|GLOBAL|AUSTRALIA|"
                                 r"MEXICO|SOUTH AFRICA|UNITED KINGDOM|FRANCE|ITALY|SPAIN|SWITZERLAND|SINGAPORE|"
                                 r"HONG KONG|VIETNAM|SAUDI|ISRAEL|TURKEY|INDONESIA)", re.I)),
    ("sector", re.compile(r"(SECTOR|TECHNOLOGY|FINANCIAL|HEALTH|ENERGY|INDUSTRIAL|UTILITIES|MATERIALS|REAL ESTATE|"
                          r"CONSUMER|SEMICONDUCTOR|BIOTECH|BANK|REIT|HOMEBUILD|INSURANCE|RETAIL|TRANSPORT|"
                          r"COMMUNICATION|MEDIA|SOFTWARE|CYBER|CLEAN|SOLAR|INFRASTRUCTURE|AEROSPACE|DEFENSE)", re.I)),
]


def _headers():
    return {"APCA-API-KEY-ID": os.environ["ALPACA_PAPER_API_KEY"],
            "APCA-API-SECRET-KEY": os.environ["ALPACA_PAPER_API_SECRET"]}


FUND_WORDS = re.compile(r"\b(ETF|ETN|FUND|PORTFOLIO|INDEX|TRUST|SHARES)\b", re.I)
CORP_WORDS = re.compile(r"\b(CORP|CORPORATION|INC|INCORPORATED|BANCORP|HOLDINGS|COMPANY|PLC|LTD|LIMITED|"
                        r"DEPOSITARY|COMMON STOCK|CLASS [A-C])\b", re.I)


def classify(a: dict) -> tuple[str, str]:
    """(asset_type, category) from the CURRENT Alpaca name. ETF detection is a name heuristic (Alpaca has no ETF
    flag): an issuer/fund word plus a fund word, and no corporate word unless 'ETF'/'ETN' is explicit. A reused
    ticker (e.g. FB, PCLN now name ETFs) is classified by its current name; its older history belongs to the
    previous security and is removed by the duplicate-history check in panel.py when it duplicates the renamed one."""
    name = a.get("name") or ""
    explicit = re.search(r"\b(ETF|ETN)\b", name, re.I)
    if explicit or (ETF_WORDS.search(name) and FUND_WORDS.search(name) and not CORP_WORDS.search(name)):
        for cat, rx in CATEGORY_RULES:
            if rx.search(name):
                return "etf", cat
        return "etf", "us_equity_index_or_other"
    return "stock", "us_stock"


def discover(out_dir: Path) -> dict:
    """Write universe_candidates.json (everything eligible for download) and exclusions.json (with reasons)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cands, excl = [], []
    for status in ("active", "inactive"):
        r = requests.get(TRADE_API, params={"status": status, "asset_class": "us_equity"}, headers=_headers(), timeout=120)
        r.raise_for_status()
        for a in r.json():
            sym, name = a["symbol"], a.get("name") or ""
            rec = {"symbol": sym, "name": name, "status": status, "exchange": a["exchange"], "source": "alpaca"}
            if a["exchange"] not in EXCHANGES:
                excl.append({**rec, "reason": f"exchange {a['exchange']} (OTC / non-listed: unreliable SIP data, not tradable)"})
                continue
            if status == "active" and not a.get("tradable", False):
                excl.append({**rec, "reason": "not tradable at Alpaca"})
                continue
            if NOT_COMMON.search(name) or re.search(r"[.\-/ ]", sym) or len(sym) > 5:
                excl.append({**rec, "reason": "warrant / right / unit / preferred / note (not a common share or ETF)"})
                continue
            if LEVERED.search(name):
                excl.append({**rec, "reason": "leveraged / inverse / volatility product (excluded by owner, Nov 27)"})
                continue
            t, cat = classify(a)
            cands.append({**rec, "asset_type": t, "category": cat, "asset_class": "us_equity",
                          "shortable": bool(a.get("shortable")), "fractionable": bool(a.get("fractionable"))})
    r = requests.get(TRADE_API, params={"asset_class": "crypto"}, headers=_headers(), timeout=120)
    r.raise_for_status()
    for a in r.json():
        sym = a["symbol"]
        rec = {"symbol": sym, "name": a.get("name"), "status": a["status"], "exchange": a["exchange"], "source": "alpaca"}
        base, quote = sym.split("/")
        if quote != "USD":
            excl.append({**rec, "reason": f"quoted in {quote}: duplicate of the USD pair (USD pair kept)"})
            continue
        if base in {"USDT", "USDC", "USDG", "PAXG"} and base != "PAXG":
            excl.append({**rec, "reason": "stablecoin (pegged, no price signal)"})
            continue
        cands.append({**rec, "asset_type": "crypto", "category": "crypto" if base != "PAXG" else "commodity",
                      "asset_class": "crypto", "shortable": False, "fractionable": True})
    for key, (url, cat, proxy) in GITHUB_SERIES.items():
        cands.append({"symbol": key, "name": f"{key} (EIA via FRED mirror)", "status": "reference", "exchange": "none",
                      "source": url, "asset_type": "spot_reference", "category": cat, "asset_class": "reference",
                      "tradable_proxy": proxy, "shortable": True, "fractionable": False})
    cands.append({"symbol": "FX:*", "name": "FRED H.10 daily FX vs USD (22 currencies)", "status": "reference",
                  "exchange": "none", "source": FX_URL, "asset_type": "spot_reference", "category": "forex",
                  "asset_class": "reference", "tradable_proxy": "spot FX / CME FX futures (not at Alpaca)"})
    (out_dir / "universe_candidates.json").write_text(json.dumps(cands, indent=0))
    (out_dir / "exclusions_discovery.json").write_text(json.dumps(excl, indent=0))
    return {"candidates": len(cands), "excluded": len(excl)}


if __name__ == "__main__":
    import sys
    print(discover(Path(sys.argv[1] if len(sys.argv) > 1 else "data/astro")))

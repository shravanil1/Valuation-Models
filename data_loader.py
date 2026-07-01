"""
data_loader.py — Fetch financials via Financial Modeling Prep (FMP) API.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  FREE TIER NOTES (FMP free plan)
  ─────────────────────────────────────────────────
  ✅ Works:   US-listed stocks (NYSE, NASDAQ, AMEX)
  ✅ Works:   Up to 5 years of annual statements
  ✅ Works:   Income statement, balance sheet, cash flow, profile
  ❌ Limited: International stocks may have incomplete data
  ❌ Limited: 250 API requests/day (resets daily)

  Uses /stable/ endpoints with symbol as query param:
    https://financialmodelingprep.com/stable/profile?symbol=AAPL&apikey=KEY
  Get your free API key → https://financialmodelingprep.com
  Set it in config.py:  FMP_API_KEY = "your_key_here"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import requests
import pandas as pd
from config import FMP_API_KEY

BASE = "https://financialmodelingprep.com/stable"


# ══════════════════════════════════════════════════════════════════════════════
#  PUBLIC ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

def load(ticker: str) -> dict:
    """
    Fetch all data needed for DCF from FMP /stable/ endpoints.
    symbol is always passed as a query param — not a path segment.
    """
    ticker = ticker.upper()

    print(f"  📡  Fetching profile...")
    profile = _get("profile", symbol=ticker)
    if not profile:
        raise RuntimeError(
            f"Ticker '{ticker}' not found on FMP.\n"
            f"  • Check the ticker symbol (e.g. AAPL, MSFT, GOOGL)\n"
            f"  • Verify FMP_API_KEY in config.py\n"
            f"  • Free tier covers US stocks only"
        )
    p = profile[0]

    print(f"  📡  Fetching income statement...")
    income = _get("income-statement", symbol=ticker, period="annual", limit=5)

    print(f"  📡  Fetching balance sheet...")
    balance = _get("balance-sheet-statement", symbol=ticker, period="annual", limit=5)

    print(f"  📡  Fetching cash flow statement...")
    cashflow = _get("cash-flow-statement", symbol=ticker, period="annual", limit=5)

    if not income or not balance or not cashflow:
        raise RuntimeError(
            f"Financial statements not available for '{ticker}' on the free FMP tier.\n"
            f"  • Try a major US stock (AAPL, MSFT, GOOGL, AMZN, NVDA)\n"
            f"  • Run with --demo to test the pipeline without an API key"
        )

    # ── Multi-year series (newest → oldest) ──────────────────────────────────
    rev_s    = _series(income,   "revenue")
    ebit_s   = _series(income,   "operatingIncome")
    da_s     = _series(income,   "depreciationAndAmortization")
    ocf_s    = _series(cashflow, "operatingCashFlow")
    capex_s  = _series(cashflow, "capitalExpenditure")
    if capex_s is not None:
        capex_s = capex_s.abs()   # FMP returns CapEx as negative

    ca_s  = _series(balance, "totalCurrentAssets")
    cl_s  = _series(balance, "totalCurrentLiabilities")
    nwc_s = (ca_s - cl_s) if (ca_s is not None and cl_s is not None) else None

    # ── Most-recent snapshot ──────────────────────────────────────────────────
    inc = income[0]
    bal = balance[0]
    cf  = cashflow[0]

    revenue = inc.get("revenue")                       or 0
    ebit    = inc.get("operatingIncome")               or 0
    da      = inc.get("depreciationAndAmortization")   or 0
    ocf     = cf.get("operatingCashFlow")              or 0
    capex   = abs(cf.get("capitalExpenditure")         or 0)
    fcf     = ocf - capex

    total_debt = (bal.get("totalDebt")
                  or (bal.get("longTermDebt", 0) + bal.get("shortTermDebt", 0))
                  or 0)
    cash = (bal.get("cashAndCashEquivalents")
            or bal.get("cashAndShortTermInvestments")
            or 0)
    nwc  = (bal.get("totalCurrentAssets", 0)
            - bal.get("totalCurrentLiabilities", 0))

    # Tax rate from filings, clamped to [5%, 50%]
    pretax  = inc.get("incomeBeforeTax")  or 0
    tax_exp = inc.get("incomeTaxExpense") or 0
    tax_rate = (tax_exp / pretax) if pretax > 0 else 0.21
    tax_rate = max(0.05, min(0.50, tax_rate))

    # ── Market data ───────────────────────────────────────────────────────────
    # FMP /stable/profile uses "marketCap" not "mktCap"
    price   = p.get("price") or p.get("stockPrice") or 0
    mkt_cap = (p.get("marketCap") or p.get("mktCap") or 0)
    shares  = (p.get("sharesOutstanding") or p.get("outstandingShares") or 0)
    beta    = p.get("beta") or 1.0

    # Derive whichever is missing from the other two
    if not shares and mkt_cap and price:
        shares = mkt_cap / price
    if not mkt_cap and shares and price:
        mkt_cap = shares * price

    return {
        "ticker":       ticker,
        "company_name": p.get("companyName") or ticker,
        "currency":     p.get("currency")    or "USD",
        "sector":       p.get("sector")      or "N/A",
        "industry":     p.get("industry")    or "N/A",
        "price":        price,
        "market_cap":   mkt_cap,
        "shares":       shares,
        "beta":         beta,
        "revenue":      revenue,
        "ebit":         ebit,
        "da":           da,
        "capex":        capex,
        "ocf":          ocf,
        "fcf":          fcf,
        "nwc":          nwc,
        "total_debt":   total_debt,
        "cash":         cash,
        "tax_rate":     tax_rate,
        "rev_series":   rev_s,
        "ebit_series":  ebit_s,
        "da_series":    da_s,
        "capex_series": capex_s,
        "nwc_series":   nwc_s,
    }


# ══════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _get(endpoint: str, **params) -> list:
    """
    GET https://financialmodelingprep.com/stable/{endpoint}?symbol=X&apikey=Y
    symbol is always a query param, never a path segment.
    """
    url = f"{BASE}/{endpoint}"
    params["apikey"] = FMP_API_KEY
    try:
        r = requests.get(url, params=params, timeout=15)

        if r.status_code == 401:
            raise RuntimeError(
                "FMP API key rejected (401). Check FMP_API_KEY in config.py."
            )
        if r.status_code == 403:
            raise RuntimeError(
                f"FMP returned 403 for /{endpoint} — endpoint may require a paid plan.\n"
                f"  Run with --demo to test the pipeline without a live key."
            )
        if r.status_code == 404:
            return []   # ticker not found — handled by caller

        r.raise_for_status()
        data = r.json()

        if isinstance(data, dict) and "Error Message" in data:
            raise RuntimeError(f"FMP error: {data['Error Message']}")

        return data if isinstance(data, list) else []

    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Network error calling FMP: {e}")


def _series(records: list, field: str) -> "pd.Series | None":
    """Build a date-indexed pandas Series from a list of FMP statement dicts."""
    if not records:
        return None
    dates, vals = [], []
    for r in records:
        raw = r.get(field)
        if raw is not None:
            try:
                dates.append(pd.to_datetime(r["date"]))
                vals.append(float(raw))
            except (ValueError, KeyError):
                continue
    if not dates:
        return None
    s = pd.Series(vals, index=dates).sort_index(ascending=False)
    return s if not s.empty else None
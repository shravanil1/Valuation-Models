"""
models/dcf.py

DCF (Discounted Cash Flow) valuation model.

The approach here is standard equity research DCF:
  - Forecast FCFF = NOPAT + D&A - CapEx - change in NWC
  - Discount back at WACC
  - Add terminal value using the Gordon Growth Model
  - Bridge to equity value by subtracting debt and adding cash

Assumptions can either be auto-derived from historical averages
or entered manually by the user.
"""

import numpy as np
import pandas as pd

from config import (
    DCF_FORECAST_YEARS,
    DCF_WACC,
    DCF_TERMINAL_GROWTH,
    BUY_THRESHOLD,
    SELL_THRESHOLD,
)
from utils import fmt, fmt_pct, section, row


class DCFModel:
    name = "Discounted Cash Flow (DCF)"

    # These three methods form the standard interface every model must implement.
    # main.py calls them without needing to know anything about the model internals.

    @staticmethod
    def get_assumptions(hist: dict, manual: bool) -> dict:
        if manual:
            return _manual_assumptions(hist)
        return _auto_assumptions(hist)

    @staticmethod
    def run(fin: dict, asmp: dict) -> dict:
        fc = _forecast(fin, asmp)
        result = _dcf_valuation(fc, fin, asmp)
        result["forecast_df"] = fc
        return result

    @staticmethod
    def print_results(res: dict, fin: dict) -> None:
        _print_forecast(res["forecast_df"], fin["currency"])
        _print_valuation(res, fin)
        sens = DCFModel.sensitivity(res["forecast_df"], fin, res["_asmp"])
        _print_sensitivity(sens, fin["price"])

    # Extra methods specific to DCF (not part of the standard interface)

    @staticmethod
    def analyse_history(fin: dict) -> dict:
        return _analyse_history(fin)

    @staticmethod
    def forecast(fin: dict, asmp: dict) -> pd.DataFrame:
        return _forecast(fin, asmp)

    @staticmethod
    def sensitivity(forecast_df, fin, asmp) -> pd.DataFrame:
        return _sensitivity(forecast_df, fin, asmp)


# =============================================================================
# Historical analysis
# =============================================================================

def _analyse_history(fin: dict) -> dict:
    """
    Compute the historical averages we use as assumption anchors.
    All ratios are expressed as a fraction of revenue.
    """
    rev   = fin["rev_series"]
    ebit  = fin["ebit_series"]
    da    = fin["da_series"]
    capex = fin["capex_series"]
    nwc   = fin["nwc_series"]

    return {
        "revenue_cagr": _cagr(rev),
        "ebit_margin":  _avg_ratio(ebit,  rev),
        "da_ratio":     _avg_ratio(da,    rev),
        "capex_ratio":  _avg_ratio(capex, rev),
        "nwc_ratio":    _avg_delta_ratio(nwc, rev),
        "tax_rate":     fin["tax_rate"],
    }


def print_history(hist: dict) -> None:
    section("HISTORICAL FINANCIAL ANALYSIS")
    row("Revenue CAGR",             fmt_pct(hist["revenue_cagr"]))
    row("Avg EBIT Margin",          fmt_pct(hist["ebit_margin"]))
    row("Avg D&A / Revenue",        fmt_pct(hist["da_ratio"]))
    row("Avg CapEx / Revenue",      fmt_pct(hist["capex_ratio"]))
    row("Avg ΔNWC / Revenue",       fmt_pct(hist["nwc_ratio"]))
    row("Effective Tax Rate (avg)", fmt_pct(hist["tax_rate"]))


# =============================================================================
# Assumptions
# =============================================================================

def _auto_assumptions(hist: dict) -> dict:
    """
    Build assumptions from historical averages.
    Revenue growth starts at the historical CAGR and converges toward
    the terminal growth rate over the forecast horizon — the idea being
    that most companies slow down as they mature.
    """
    base_growth = hist["revenue_cagr"] or 0.07
    tgr         = DCF_TERMINAL_GROWTH
    years       = DCF_FORECAST_YEARS

    return {
        "forecast_years":  years,
        "growth_rates":    _converging_rates(base_growth, tgr, years),
        "ebit_margin":     hist["ebit_margin"]  or 0.15,
        "da_ratio":        hist["da_ratio"]     or 0.03,
        "capex_ratio":     hist["capex_ratio"]  or 0.04,
        "nwc_ratio":       hist["nwc_ratio"]    or 0.01,
        "tax_rate":        hist["tax_rate"]     or 0.21,
        "wacc":            DCF_WACC,
        "terminal_growth": tgr,
        "mode":            "auto",
    }


def _manual_assumptions(hist: dict) -> dict:
    """
    Prompt the user for each assumption. Defaults to the auto-derived value
    so the user can just hit Enter to accept it.
    """
    print("\n  Enter your assumptions below. Press Enter to accept the [default].\n")

    def ask(prompt, default, is_pct=True):
        display = f"{default * 100:.1f}%" if is_pct else str(default)
        raw = input(f"  {prompt} [{display}]: ").strip()
        if not raw:
            return default
        val = float(raw.rstrip("%"))
        return val / 100 if is_pct else val

    years = int(
        input(f"  Forecast horizon (years) [{DCF_FORECAST_YEARS}]: ").strip()
        or DCF_FORECAST_YEARS
    )
    base_growth  = ask("Revenue Growth Rate (Year 1)",  hist["revenue_cagr"] or 0.08)
    tgr          = ask("Terminal Growth Rate",           DCF_TERMINAL_GROWTH)
    wacc         = ask("WACC",                           DCF_WACC)
    ebit_margin  = ask("EBIT Margin",                    hist["ebit_margin"]  or 0.15)

    # Everything else comes from history — user can extend this later
    return {
        "forecast_years":  years,
        "growth_rates":    _converging_rates(base_growth, tgr, years),
        "ebit_margin":     ebit_margin,
        "da_ratio":        hist["da_ratio"]    or 0.03,
        "capex_ratio":     hist["capex_ratio"] or 0.04,
        "nwc_ratio":       hist["nwc_ratio"]   or 0.01,
        "tax_rate":        hist["tax_rate"]    or 0.21,
        "wacc":            wacc,
        "terminal_growth": tgr,
        "mode":            "manual",
    }


def print_assumptions(asmp: dict) -> None:
    mode = "Manual" if asmp["mode"] == "manual" else "Auto-derived"
    section(f"ASSUMPTIONS  ({mode})")
    row("Forecast horizon", f"{asmp['forecast_years']} years")
    row("WACC",             fmt_pct(asmp["wacc"]))
    row("Terminal growth",  fmt_pct(asmp["terminal_growth"]))
    row("EBIT margin",      fmt_pct(asmp["ebit_margin"]))
    row("D&A / Revenue",    fmt_pct(asmp["da_ratio"]))
    row("CapEx / Revenue",  fmt_pct(asmp["capex_ratio"]))
    row("ΔNWC / Revenue",   fmt_pct(asmp["nwc_ratio"]))
    row("Tax rate",         fmt_pct(asmp["tax_rate"]))
    print()
    for i, g in enumerate(asmp["growth_rates"], 1):
        row(f"  Revenue growth Year {i}", fmt_pct(g))


# =============================================================================
# Forecasting
# =============================================================================

def _forecast(fin: dict, asmp: dict) -> pd.DataFrame:
    """
    Project the income statement and compute FCFF for each forecast year.

    FCFF = NOPAT + D&A - CapEx - change in NWC
         = EBIT * (1 - tax) + D&A - CapEx - ΔNWC
    """
    revenue  = fin["revenue"]
    # Seed prev_nwc from the model's own ratio applied to LTM revenue,
    # not the raw balance-sheet figure. This avoids a giant one-time ΔNWC
    # spike in Year 1 when the balance-sheet NWC differs from the modelled level.
    prev_nwc = revenue * abs(asmp["nwc_ratio"] or 0)
    records  = []

    for i, growth in enumerate(asmp["growth_rates"]):
        revenue    = revenue * (1 + growth)
        ebit       = revenue * asmp["ebit_margin"]
        da         = revenue * asmp["da_ratio"]
        capex      = revenue * asmp["capex_ratio"]
        nwc_level  = revenue * abs(asmp["nwc_ratio"] or 0)
        delta_nwc  = nwc_level - prev_nwc
        prev_nwc   = nwc_level

        nopat = ebit * (1 - asmp["tax_rate"])
        fcff  = nopat + da - capex - delta_nwc

        records.append({
            "year":      i + 1,
            "growth":    growth,
            "revenue":   revenue,
            "ebit":      ebit,
            "nopat":     nopat,
            "da":        da,
            "capex":     capex,
            "delta_nwc": delta_nwc,
            "fcff":      fcff,
        })

    return pd.DataFrame(records).set_index("year")


def _print_forecast(df: pd.DataFrame, currency: str) -> None:
    section("FCFF FORECAST")
    col_w = 14
    header = f"  {'':8}" + "".join(f"{'Yr ' + str(i):>{col_w}}" for i in df.index)
    print(header)

    line_items = [
        ("Revenue",    "revenue"),
        ("EBIT",       "ebit"),
        ("NOPAT",      "nopat"),
        ("+ D&A",      "da"),
        ("- CapEx",    "capex"),
        ("- ΔNWC",     "delta_nwc"),
    ]
    for label, col in line_items:
        print(f"  {label:<8}" + "".join(f"{fmt(v, currency):>{col_w}}" for v in df[col]))

    print("  " + "-" * (8 + col_w * len(df)))
    print(f"  {'FCFF':<8}" + "".join(f"{fmt(v, currency):>{col_w}}" for v in df["fcff"]))


# =============================================================================
# Valuation
# =============================================================================

def _dcf_valuation(fc: pd.DataFrame, fin: dict, asmp: dict) -> dict:
    """
    Core DCF math:
      1. Discount forecast FCFFs back to present
      2. Compute terminal value via Gordon Growth Model
      3. Discount terminal value
      4. Enterprise Value = PV(FCFFs) + PV(TV)
      5. Equity Value = EV - Debt + Cash
      6. Per-share value = Equity Value / shares outstanding
    """
    wacc  = asmp["wacc"]
    tgr   = asmp["terminal_growth"]
    fcffs = fc["fcff"].tolist()
    n     = len(fcffs)

    if wacc <= tgr:
        raise ValueError(
            f"WACC ({wacc:.1%}) must be greater than terminal growth ({tgr:.1%}). "
            "The Gordon Growth Model breaks down otherwise."
        )

    pv_fcffs = [cf / (1 + wacc) ** (i + 1) for i, cf in enumerate(fcffs)]
    total_pv  = sum(pv_fcffs)

    # Terminal value: last year's FCFF grows in perpetuity at tgr
    tv    = fcffs[-1] * (1 + tgr) / (wacc - tgr)
    pv_tv = tv / (1 + wacc) ** n

    ev         = total_pv + pv_tv
    equity_val = ev - fin["total_debt"] + fin["cash"]
    intrinsic  = equity_val / fin["shares"] if fin["shares"] > 0 else 0

    price = fin["price"]
    mos   = (intrinsic - price) / price if price > 0 else None

    return {
        "total_pv_fcff":    total_pv,
        "terminal_value":   tv,
        "pv_tv":            pv_tv,
        "tv_pct_ev":        pv_tv / ev if ev else 0,
        "enterprise_value": ev,
        "equity_value":     equity_val,
        "intrinsic_price":  intrinsic,
        "market_price":     price,
        "margin_of_safety": mos,
        "recommendation":   _recommend(mos),
        "_asmp":            asmp,   # stored so sensitivity can reuse it
    }


def _recommend(mos):
    if mos is None:
        return "N/A"
    if mos > BUY_THRESHOLD:
        return "✅  BUY"
    if mos < SELL_THRESHOLD:
        return "❌  SELL"
    return "⚠️   HOLD"


def _print_valuation(res: dict, fin: dict) -> None:
    c = fin["currency"]
    section(f"DCF VALUATION — {fin['company_name']} ({fin['ticker']})")

    row("PV of Forecast FCFFs",         fmt(res["total_pv_fcff"], c))
    row("Terminal Value (undiscounted)", fmt(res["terminal_value"], c))
    row("PV of Terminal Value",          fmt(res["pv_tv"], c))
    row("TV as % of Enterprise Value",   fmt_pct(res["tv_pct_ev"]))
    print()
    row("Enterprise Value",   fmt(res["enterprise_value"], c))
    row("  − Total Debt",     fmt(fin["total_debt"], c))
    row("  + Cash",           fmt(fin["cash"], c))
    row("Equity Value",       fmt(res["equity_value"], c))
    row("Shares Outstanding", f"{fin['shares'] / 1e6:.1f}M")
    print()
    row("Intrinsic Value / Share", f"${res['intrinsic_price']:.2f}")
    row("Market Price",            f"${res['market_price']:.2f}")

    mos   = res["margin_of_safety"]
    arrow = "▲" if (mos or 0) >= 0 else "▼"
    row("Margin of Safety", f"{arrow} {fmt_pct(abs(mos)) if mos else 'N/A'}")
    print(f"\n  {'Recommendation':<38}: {res['recommendation']}")


# =============================================================================
# Sensitivity analysis
# =============================================================================

# Grid ranges around the base assumptions
WACC_OFFSETS = [-0.02, -0.01, 0.00, +0.01, +0.02]
TGR_OFFSETS  = [-0.01,  0.00, +0.01]


def _sensitivity(fc: pd.DataFrame, fin: dict, asmp: dict) -> pd.DataFrame:
    """
    Build a WACC × terminal growth grid of intrinsic prices.
    Useful for understanding how sensitive the valuation is to assumptions.
    """
    fcffs  = fc["fcff"].tolist()
    n      = len(fcffs)
    base_w = asmp["wacc"]
    base_g = asmp["terminal_growth"]

    results = {}
    for w in [round(base_w + d, 4) for d in WACC_OFFSETS]:
        row_data = {}
        for g in [round(base_g + d, 4) for d in TGR_OFFSETS]:
            if w <= g:
                row_data[g] = np.nan
                continue
            pv_fcff = sum(cf / (1 + w) ** (i + 1) for i, cf in enumerate(fcffs))
            tv      = fcffs[-1] * (1 + g) / (w - g)
            ev      = pv_fcff + tv / (1 + w) ** n
            equity  = ev - fin["total_debt"] + fin["cash"]
            row_data[g] = round(equity / fin["shares"], 2) if fin["shares"] > 0 else np.nan
        results[w] = row_data

    df = pd.DataFrame(results).T
    df.index.name   = "WACC"
    df.columns.name = "Terminal Growth"
    return df


def _print_sensitivity(df: pd.DataFrame, price: float) -> None:
    section("SENSITIVITY ANALYSIS  (Intrinsic Price per Share)")
    col_w = 14
    print(f"\n  {'WACC':<10}" + "".join(f"{'TGR ' + f'{v:.1%}':>{col_w}}" for v in df.columns))
    print("  " + "-" * (10 + col_w * len(df.columns)))

    for wacc, row_data in df.iterrows():
        line = f"  {wacc:.1%}    "
        for val in row_data:
            if np.isnan(val):
                cell = "—"
            else:
                # flag cells close to the current market price
                marker = " ◄" if abs(val - price) / price < 0.05 else ""
                cell   = f"${val:.2f}{marker}"
            line += f"{cell:>{col_w}}"
        print(line)

    print(f"\n  ◄ = within 5% of market price (${price:.2f})")


# =============================================================================
# Helper functions
# =============================================================================

def _cagr(s):
    """Compound annual growth rate over the full available series."""
    if s is None or len(s) < 2:
        return None
    v = s.dropna().sort_index()
    return float((v.iloc[-1] / v.iloc[0]) ** (1 / (len(v) - 1)) - 1)


def _avg_ratio(num, denom):
    """Average of num/denom across matching years, ignoring negatives."""
    if num is None or denom is None:
        return None
    common = num.index.intersection(denom.index)
    if common.empty:
        return None
    ratios = (num[common] / denom[common]).replace([np.inf, -np.inf], np.nan).dropna()
    return float(ratios[ratios > 0].mean()) if not ratios.empty else None


def _avg_delta_ratio(nwc, rev):
    """
    Average annual change in NWC as a fraction of revenue.
    We need at least 2 years of NWC data for this to make sense.
    """
    if nwc is None or rev is None or len(nwc) < 2:
        return None
    common = nwc.index.intersection(rev.index).sort_values(ascending=False)
    if len(common) < 2:
        return None
    delta  = nwc[common].diff(-1).dropna()
    ratios = (delta / rev[delta.index]).replace([np.inf, -np.inf], np.nan).dropna()
    return float(ratios.mean()) if not ratios.empty else None


def _converging_rates(start, terminal, years):
    """
    Generate a list of growth rates that step down linearly from `start`
    toward `terminal` over the forecast period.
    """
    if years == 1:
        return [start]
    step = (start - terminal) / years
    return [max(start - step * i, terminal + 0.005) for i in range(years)]
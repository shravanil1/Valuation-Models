"""
main.py — Automated Equity Valuation Engine
============================================
Usage:
    python main.py --ticker MSFT
    python main.py --ticker TCS.NS
    python main.py --ticker AAPL --no-dashboard
"""

import argparse
import sys

from data_loader import load
from models      import REGISTRY, MENU
from models.dcf  import print_history, print_assumptions
from dashboard   import render
from utils       import section, row, fmt, fmt_pct


def parse_args():
    p = argparse.ArgumentParser(description="Equity Valuation Engine")
    p.add_argument("--ticker",        required=True, help="e.g. MSFT, AAPL, TCS.NS")
    p.add_argument("--no-dashboard",  action="store_true")
    return p.parse_args()


def main():
    args   = parse_args()
    ticker = args.ticker.upper()

    print(f"\n{'═'*60}")
    print(f"  AUTOMATED EQUITY VALUATION ENGINE  |  {ticker}")
    print(f"{'═'*60}")

    # ── 1. Fetch data ─────────────────────────────────────────────────────────
    print(f"\n⏳  Fetching financials for {ticker} ...")
    try:
        fin = load(ticker)
    except RuntimeError as e:
        print(f"\n❌  {e}"); sys.exit(1)

    if not fin["revenue"]:
        print("❌  No revenue data found. Check ticker."); sys.exit(1)

    # ── 2. Company snapshot ───────────────────────────────────────────────────
    section(f"COMPANY SNAPSHOT — {fin['company_name']}")
    row("Market Price",       f"${fin['price']:.2f}")
    row("Market Cap",         fmt(fin["market_cap"], fin["currency"]))
    row("Revenue (LTM)",      fmt(fin["revenue"],    fin["currency"]))
    row("EBIT (LTM)",         fmt(fin["ebit"],       fin["currency"]))
    row("FCF (LTM)",          fmt(fin["fcf"],        fin["currency"]))
    row("Total Debt",         fmt(fin["total_debt"], fin["currency"]))
    row("Cash",               fmt(fin["cash"],       fin["currency"]))
    row("Shares Outstanding", f"{fin['shares']/1e6:.1f}M")
    row("Beta",               f"{fin['beta']:.2f}")
    row("Effective Tax Rate", fmt_pct(fin["tax_rate"]))

    # ── 3. Model selection ────────────────────────────────────────────────────
    print(MENU)
    choice = input("  Enter model number [1]: ").strip() or "1"
    if choice not in REGISTRY:
        print(f"  ⚠️  Model '{choice}' not available yet."); sys.exit(0)

    Model = REGISTRY[choice]
    print(f"\n  Running: {Model.name}\n")

    # ── 4. Historical analysis (DCF only for now) ─────────────────────────────
    hist = Model.analyse_history(fin)
    print_history(hist)

    # ── 5. Assumptions ────────────────────────────────────────────────────────
    manual = input("\n  Provide custom assumptions? (Y/N) [N]: ").strip().upper() == "Y"
    asmp   = Model.get_assumptions(hist, manual=manual)
    print_assumptions(asmp)

    # ── 6. Run model ──────────────────────────────────────────────────────────
    try:
        res = Model.run(fin, asmp)
    except ValueError as e:
        print(f"\n❌  {e}"); sys.exit(1)

    # ── 7. Print results ──────────────────────────────────────────────────────
    Model.print_results(res, fin)

    # ── 8. Dashboard ──────────────────────────────────────────────────────────
    if not args.no_dashboard:
        # attach sensitivity for the dashboard
        if hasattr(Model, "sensitivity"):
            res["sensitivity_df"] = Model.sensitivity(
                res["forecast_df"], fin, res["_asmp"]
            )
        try:
            render(fin, Model.name, res)
            print("  Dashboard opened in your browser.\n")
        except Exception as e:
            print(f"  ⚠️  Dashboard error: {e}")

    # ── 9. Final summary ──────────────────────────────────────────────────────
    section("FINAL SUMMARY")
    row("Company",          fin["company_name"])
    row("Model",            Model.name)
    row("Intrinsic Price",  f"${res['intrinsic_price']:.2f}")
    row("Market Price",     f"${res['market_price']:.2f}")
    row("Margin of Safety", fmt_pct(res["margin_of_safety"]))
    row("Recommendation",   res["recommendation"])
    print()


if __name__ == "__main__":
    main()
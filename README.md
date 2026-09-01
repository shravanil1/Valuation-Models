# Automated Equity Valuation Engine

A command-line tool that pulls a company's financial statements, runs a discounted cash flow (DCF) valuation, and opens an interactive Plotly dashboard summarizing the result.

```
python main.py --ticker MSFT
```

## What it does

1. **Fetches financials** for a given ticker from the [Financial Modeling Prep](https://financialmodelingprep.com) (FMP) API — income statement, balance sheet, cash flow statement, and company profile (up to 5 years, annual).
2. **Prints a company snapshot** — market cap, revenue, EBIT, FCF, debt, cash, shares outstanding, beta, and effective tax rate.
3. **Runs a valuation model** (currently DCF) using either auto-derived or manually entered assumptions.
4. **Prints the results** — intrinsic value per share, margin of safety, and a Buy/Hold/Sell recommendation.
5. **Opens an interactive dashboard** in your browser with six panels: historical revenue, projected FCFF, intrinsic vs. market price, a WACC × terminal-growth sensitivity heatmap, a margin-of-safety gauge, and a Year-1 FCFF bridge.

## Requirements

- Python 3.9+
- A free FMP API key ([sign up here](https://financialmodelingprep.com))

Install dependencies:

```
pip install -r requirements.txt
```

## Setup

1. Get a free API key from [financialmodelingprep.com](https://financialmodelingprep.com).
2. Open `config.py` and set:

```python
FMP_API_KEY = "your_key_here"
```

3. (Optional) Adjust the default DCF assumptions in the same file:

```python
DCF_FORECAST_YEARS   = 5
DCF_WACC             = 0.09     # 9%
DCF_TERMINAL_GROWTH  = 0.03     # 3%

BUY_THRESHOLD        = 0.20     # margin of safety > +20% → Buy
SELL_THRESHOLD       = -0.10    # margin of safety < -10% → Sell
```

> **Free tier limits:** US-listed stocks only (NYSE, NASDAQ, AMEX), up to 5 years of annual statements, 250 requests/day.

## Usage

```
python main.py --ticker AAPL
```

Skip the dashboard and just print results to the terminal:

```
python main.py --ticker AAPL --no-dashboard
```

You'll be prompted to:
- Choose a valuation model (DCF is currently the only implemented model)
- Optionally override the default assumptions with your own

## DCF methodology

The DCF model forecasts unlevered free cash flow to the firm (FCFF), discounts it at WACC, and bridges to a per-share intrinsic value:

```
FCFF = EBIT × (1 − tax rate)     [NOPAT]
     + D&A
     − CapEx
     − ΔNWC

Enterprise Value = PV(forecast FCFFs) + PV(Terminal Value)
Terminal Value    = FCFF_final × (1 + terminal growth) / (WACC − terminal growth)   [Gordon Growth]
Equity Value      = Enterprise Value − Total Debt + Cash
Intrinsic Price   = Equity Value / Shares Outstanding
Margin of Safety  = (Intrinsic Price − Market Price) / Market Price
```

**Assumptions** (auto or manual):
- Revenue growth converges linearly from Year-1 growth (historical CAGR, or your input) down to the terminal growth rate over the forecast horizon — modeling the common pattern of a company's growth slowing as it matures.
- EBIT margin, D&A/revenue, CapEx/revenue, and ΔNWC/revenue default to historical averages (with sane fallbacks if history is missing), and can be overridden manually.
- WACC must be greater than the terminal growth rate, or the Gordon Growth formula is undefined — the model raises an error rather than silently returning nonsense.

**Sensitivity grid:** intrinsic price is recomputed across a 5×3 grid of WACC (±2%, ±1%, base) and terminal growth (±1%, base), so you can see how much the valuation swings with the assumptions — the same grid feeds the dashboard's heatmap.

**Recommendation:** derived purely from margin of safety against `BUY_THRESHOLD` / `SELL_THRESHOLD` in `config.py` — anything in between is a Hold.

## Project structure

```
.
├── main.py               # CLI entry point — orchestrates fetch → model → dashboard
├── data_loader.py        # Pulls and normalizes financials from the FMP API
├── models/
│   ├── __init__.py       # Model registry (REGISTRY, MENU) — main.py reads this to build the menu
│   └── dcf.py            # DCF model: history analysis, assumptions, forecast, valuation, sensitivity
├── dashboard.py          # Builds the interactive Plotly dashboard
├── utils.py              # Formatting/printing helpers ($, %, section headers)
├── config.py             # API key and default assumptions
└── requirements.txt
```

## Extending

Every model must expose four methods — `get_assumptions()`, `run()`, `print_results()`, `analyse_history()` — which is the interface `main.py` calls without knowing anything about the model internals. To add one:

1. Create `models/your_model.py` implementing that interface (see `models/dcf.py` for the reference implementation).
2. Import it in `models/__init__.py` and add it to `REGISTRY` under the next number, with a matching line in `MENU`.

No changes to `main.py` are needed — the menu (`[2] CCA`, `[3] EV/EBITDA Multiples`, `[4] P/E`, `[5] Reverse DCF`) is already stubbed out for future models.

## Disclaimer

This tool is for educational and research purposes only. It is not financial advice. DCF outputs are highly sensitive to the WACC, growth, and margin assumptions used — always sanity-check the assumptions and treat the output as a starting point, not a conclusion.

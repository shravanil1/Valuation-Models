"""
config.py — Global constants. Edit before running.
"""

# ── FMP API key ───────────────────────────────────────────────────────────────
# Get your free key at: https://financialmodelingprep.com
# Free tier: 250 requests/day, US stocks only, 5 years of statements
FMP_API_KEY = "1OnxH5Q45qLzOYUr63owY5dqp1GRjoMb"

# ── DCF defaults ──────────────────────────────────────────────────────────────
DCF_FORECAST_YEARS   = 5
DCF_WACC             = 0.09     # 9%
DCF_TERMINAL_GROWTH  = 0.03     # 3%

# ── Recommendation thresholds (margin of safety) ──────────────────────────────
BUY_THRESHOLD   =  0.20         # > +20% → Buy
SELL_THRESHOLD  = -0.10         # < -10% → Sell
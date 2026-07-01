"""
utils.py

Small formatting and printing helpers used across the codebase.
Nothing fancy — just keeps the other modules cleaner.
"""


def fmt(n, currency="USD"):
    """Format a large number into something readable (e.g. $4.23B)."""
    if n is None:
        return "N/A"

    # pick the right symbol
    sym = "$" if currency in ("USD", "") else f"{currency} "

    abs_n = abs(n)
    if abs_n >= 1e12:
        return f"{sym}{n / 1e12:.2f}T"
    if abs_n >= 1e9:
        return f"{sym}{n / 1e9:.2f}B"
    if abs_n >= 1e6:
        return f"{sym}{n / 1e6:.2f}M"
    return f"{sym}{n:,.0f}"


def fmt_pct(n):
    if n is None:
        return "N/A"
    return f"{n * 100:.2f}%"


def section(title, width=60):
    """Print a section header."""
    print(f"\n{'═' * width}\n  {title}\n{'═' * width}")


def row(label, value, width=38):
    """Print a single labeled row — used throughout the result tables."""
    print(f"  {label:<{width}}: {value}")

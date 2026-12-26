"""The single rule for writing an amount of money: 4,250 without .00 and 4,250.50 with its piasters.

app.js has the same rule (function F) for figures the browser updates itself.
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def to_decimal(v):
    try:
        return Decimal(str(v if v not in (None, "") else 0))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(0)


def format_amount(v):
    v = to_decimal(v).quantize(CENT, ROUND_HALF_UP)
    return f"{v:,.0f}" if v == v.to_integral_value() else f"{v:,.2f}"

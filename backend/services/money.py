"""Deterministic money utilities using integer paise and basis points."""

from decimal import Decimal, ROUND_HALF_UP
import re


def apply_bp(amount_paise: int, bp: int, rounding: str = ROUND_HALF_UP) -> int:
    """Multiply an integer paise amount by basis points (10000 bp = 100%)."""
    if amount_paise < 0 or bp < 0:
        raise ValueError("amount_paise and bp must be non-negative")
    if rounding == ROUND_HALF_UP:
        return (amount_paise * bp + 5_000) // 10_000
    result = (Decimal(amount_paise) * Decimal(bp) / Decimal(10000)).quantize(
        Decimal("1"), rounding=rounding
    )
    return int(result)


def parse_indian_amount_to_paise(raw: str) -> int:
    """Parse INR strings like '₹4,50,000', 'Rs. 30,000.50', 'INR 450000' to integer paise."""
    cleaned = re.sub(r"(?i)(?:rs\.?|inr|₹|\s)", "", raw).replace(",", "")
    if not cleaned or not re.fullmatch(r"\d+(?:\.\d{1,2})?", cleaned):
        raise ValueError(f"Invalid INR amount format: {raw!r}")
    paise = (Decimal(cleaned) * Decimal(100)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    return int(paise)


def paise_to_inr_str(paise: int) -> str:
    """Format integer paise as Indian-grouped INR string (e.g. '₹4,50,000')."""
    if paise < 0:
        return f"-{paise_to_inr_str(-paise)}"
    rupees, rem_paise = divmod(paise, 100)
    s = str(rupees)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3
    else:
        formatted = s
    if rem_paise:
        return f"₹{formatted}.{rem_paise:02d}"
    return f"₹{formatted}"

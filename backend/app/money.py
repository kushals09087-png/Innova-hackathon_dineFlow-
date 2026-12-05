"""Exact integer-paise monetary, tax, and deterministic split-rounding helpers."""
from __future__ import annotations


def compute_tax_breakdown(
    *,
    subtotal_paise: int,
    discount_paise: int,
    additional_charge_paise: int,
    cgst_rate_bps: int,
    sgst_rate_bps: int,
    tax_inclusive: bool,
) -> dict[str, int]:
    """Calculate CGST, SGST, taxable value, and grand total using integer-paise math."""
    net_amount = max(0, int(subtotal_paise) - int(discount_paise) + int(additional_charge_paise))
    cgst_bps = max(0, int(cgst_rate_bps))
    sgst_bps = max(0, int(sgst_rate_bps))
    total_bps = cgst_bps + sgst_bps

    if tax_inclusive:
        if total_bps > 0 and net_amount > 0:
            total_tax = (net_amount * total_bps + (10000 + total_bps) // 2) // (10000 + total_bps)
            cgst_paise = (total_tax * cgst_bps + total_bps // 2) // total_bps
            sgst_paise = total_tax - cgst_paise
            taxable_paise = net_amount - total_tax
        else:
            cgst_paise = 0
            sgst_paise = 0
            taxable_paise = net_amount
        return {
            "taxable_paise": taxable_paise,
            "cgst_paise": cgst_paise,
            "sgst_paise": sgst_paise,
            "total_paise": net_amount,
        }

    cgst_paise = (net_amount * cgst_bps + 5000) // 10000
    sgst_paise = (net_amount * sgst_bps + 5000) // 10000
    return {
        "taxable_paise": net_amount,
        "cgst_paise": cgst_paise,
        "sgst_paise": sgst_paise,
        "total_paise": net_amount + cgst_paise + sgst_paise,
    }


def distribute_equal_paise(total_paise: int, count: int) -> list[int]:
    """Divide integer paise across `count` payers, assigning any remainder paise to the final share."""
    safe_count = max(1, int(count))
    safe_total = max(0, int(total_paise))
    base = safe_total // safe_count
    remainder = safe_total % safe_count
    shares = [base] * safe_count
    shares[-1] += remainder
    return shares


def distribute_weighted_paise(total_paise: int, weights: list[int]) -> list[int]:
    """Proportionally split integer paise by item weights, assigning remainder paise to the final share."""
    if not weights:
        return []
    safe_total = max(0, int(total_paise))
    clean_weights = [max(0, int(w)) for w in weights]
    sum_weights = sum(clean_weights)
    if sum_weights <= 0:
        return distribute_equal_paise(safe_total, len(clean_weights))
    shares = [(safe_total * w) // sum_weights for w in clean_weights]
    diff = safe_total - sum(shares)
    shares[-1] += diff
    return shares

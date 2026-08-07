"""Check 7: cross-file arithmetic -- invoice header amount_total vs the sum
of its lines. A basis-point tolerance absorbs decimal rounding only; the
tolerance floor is a single cent, so it never masks a real mismatch.
"""
from __future__ import annotations

from collections import defaultdict

from ..findings import make_finding


def check_invoice_line_totals(
    invoice_rows,
    invoice_coerced,
    line_rows,
    line_coerced,
    tolerance_bps,
    invoice_key_field,
    line_ref_field="invoice_ref",
    subtotal_field="price_subtotal",
):
    findings = []
    sums = defaultdict(float)
    counts = defaultdict(int)

    for row in line_rows:
        values = line_coerced.get(row.row_number, {})
        ref = (row.data.get(line_ref_field) or "").strip()
        if not ref:
            continue
        subtotal = values.get(subtotal_field)
        if subtotal is None:
            continue  # already reported by the type check
        sums[ref] += subtotal
        counts[ref] += 1

    for row in invoice_rows:
        values = invoice_coerced.get(row.row_number, {})
        key = row.key(invoice_key_field)
        amount_total = values.get("amount_total")
        if amount_total is None:
            continue
        if key not in sums:
            continue  # no matching lines -- referential integrity covers orphan lines
        line_sum = round(sums[key], 2)
        delta = round(amount_total - line_sum, 2)
        tolerance = max(0.01, abs(amount_total) * tolerance_bps / 10000)
        if abs(delta) > tolerance:
            findings.append(
                make_finding(
                    model="account.move",
                    record_key=key,
                    check="ARITHMETIC",
                    field_name="amount_total",
                    message=(
                        f"amount_total {amount_total} does not match the sum of "
                        f"{counts[key]} line(s) ({line_sum}); delta {delta}"
                    ),
                    amount_total=amount_total,
                    line_sum=line_sum,
                    delta=delta,
                )
            )
    return findings

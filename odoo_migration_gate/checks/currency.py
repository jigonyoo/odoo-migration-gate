"""Check 6: currency and sign-convention checks on account.move -- an
invoice line in a foreign currency with no conversion rate on record, and
credit notes / invoices carrying a total with the wrong sign.
"""
from __future__ import annotations

from ..findings import make_finding

_CREDIT_TYPES = {"out_refund", "in_refund"}
_DEBIT_TYPES = {"out_invoice", "in_invoice"}


def check_currency_and_signs(rows, model_def, coerced, company_currency):
    findings = []
    for row in rows:
        key = row.key(model_def.key_field)
        values = coerced.get(row.row_number, {})

        currency = (row.data.get("currency") or "").strip()
        rate_raw = (row.data.get("currency_rate") or "").strip()
        if currency and currency != company_currency and not rate_raw:
            findings.append(
                make_finding(
                    model=model_def.name,
                    record_key=key,
                    check="CURRENCY",
                    field_name="currency",
                    message=(
                        f"invoice currency {currency!r} differs from the company "
                        f"currency {company_currency!r} and no currency_rate was supplied"
                    ),
                    company_currency=company_currency,
                )
            )

        move_type = values.get("move_type")
        amount_total = values.get("amount_total")
        if amount_total is None or move_type is None:
            continue
        if move_type in _CREDIT_TYPES and amount_total > 0:
            findings.append(
                make_finding(
                    model=model_def.name,
                    record_key=key,
                    check="SIGN_CONVENTION",
                    field_name="amount_total",
                    message=(
                        f"move_type {move_type!r} is a credit note and should carry a "
                        f"non-positive amount_total, found {amount_total}"
                    ),
                )
            )
        elif move_type in _DEBIT_TYPES and amount_total < 0:
            findings.append(
                make_finding(
                    model=model_def.name,
                    record_key=key,
                    check="SIGN_CONVENTION",
                    field_name="amount_total",
                    message=(
                        f"move_type {move_type!r} should carry a non-negative "
                        f"amount_total, found {amount_total}"
                    ),
                )
            )
    return findings

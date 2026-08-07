"""Check 5 (and, via allowed_uom, half of check 6): selection field
violations -- a value outside the contract's declared allowed set. Unit of
measure fields are modeled as selection fields against the contract's
allowed_uom list, so a bad UoM is caught here.
"""
from __future__ import annotations

from ..findings import make_finding


def check_selection(rows, model_def, coerced):
    findings = []
    for row in rows:
        key = row.key(model_def.key_field)
        values = coerced.get(row.row_number, {})
        for fname, fdef in model_def.fields.items():
            if fdef.type != "selection" or not fdef.allowed:
                continue
            if fname not in values:
                continue  # blank, or already reported by the type check
            value = values[fname]
            if value not in fdef.allowed:
                findings.append(
                    make_finding(
                        model=model_def.name,
                        record_key=key,
                        check="SELECTION",
                        field_name=fname,
                        message=f"value {value!r} is not in the allowed set for '{fname}'",
                        allowed=", ".join(fdef.allowed),
                    )
                )
    return findings

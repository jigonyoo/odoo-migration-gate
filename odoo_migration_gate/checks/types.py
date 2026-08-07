"""Check 2: type coercion -- values that will not coerce to the declared
Odoo field type. Also produces the coerced value table that downstream
checks (selection, currency, arithmetic) build on, so a value only has to
fail to coerce once.
"""
from __future__ import annotations

from ..coerce import COERCERS, CoercionError
from ..findings import make_finding


def check_types(rows, model_def):
    """Returns (findings, coerced).

    coerced[row_number][field_name] = coerced value, present only for
    fields that were non-blank and coerced successfully. Blank values are
    the required-field check's business, not this one's.
    """
    findings = []
    coerced = {}
    for row in rows:
        key = row.key(model_def.key_field)
        row_values = {}
        for fname, fdef in model_def.fields.items():
            raw = row.data.get(fname, "")
            if raw is None or raw.strip() == "":
                continue
            coercer = COERCERS[fdef.type]
            try:
                row_values[fname] = coercer(raw)
            except CoercionError as exc:
                findings.append(
                    make_finding(
                        model=model_def.name,
                        record_key=key,
                        check="TYPE",
                        field_name=fname,
                        message=str(exc),
                        declared_type=fdef.type,
                    )
                )
        coerced[row.row_number] = row_values
    return findings, coerced

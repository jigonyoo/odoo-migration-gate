"""Check 1: required/null -- a contract field marked required that is
missing or blank in the export.
"""
from __future__ import annotations

from ..findings import make_finding


def check_required(rows, model_def):
    findings = []
    for row in rows:
        key = row.key(model_def.key_field)
        for fname, fdef in model_def.fields.items():
            if not fdef.required:
                continue
            raw = row.data.get(fname, "")
            if raw is None or raw.strip() == "":
                findings.append(
                    make_finding(
                        model=model_def.name,
                        record_key=key,
                        check="REQUIRED",
                        field_name=fname,
                        message=f"required field '{fname}' is missing or blank",
                    )
                )
    return findings

"""Check 3: referential integrity for many2one fields -- a foreign key that
points at an external_id absent from the export. Reports the dangling key
itself, not just "invalid reference", so it can be looked up directly.
"""
from __future__ import annotations

from ..findings import make_finding


def check_referential_integrity(rows, model_def, targets):
    """targets: dict[relation_model_name] -> set of valid external ids."""
    findings = []
    for row in rows:
        key = row.key(model_def.key_field)
        for fname, fdef in model_def.fields.items():
            if fdef.type != "many2one":
                continue
            raw = row.data.get(fname, "")
            if raw is None or raw.strip() == "":
                continue
            ref_id = raw.strip()
            valid_ids = targets.get(fdef.relation, set())
            if ref_id not in valid_ids:
                findings.append(
                    make_finding(
                        model=model_def.name,
                        record_key=key,
                        check="REF_INTEGRITY",
                        field_name=fname,
                        message=(
                            f"'{fname}' points at {fdef.relation} external_id "
                            f"{ref_id!r} which does not exist in the export"
                        ),
                        relation=fdef.relation,
                        dangling_key=ref_id,
                    )
                )
    return findings

"""Check 4: duplicate external ids, and near-duplicate partners -- records
Odoo's own import will happily accept as two separate rows because nothing
about a plain create() call notices "this is the same company again".
"""
from __future__ import annotations

import re
from collections import defaultdict

from ..findings import make_finding

_PUNCT_RE = re.compile(r"[^\w\s]")
_WS_RE = re.compile(r"\s+")


def normalize_name(name: str) -> str:
    n = name.strip().lower()
    n = _PUNCT_RE.sub("", n)
    n = _WS_RE.sub(" ", n).strip()
    return n


def email_domain(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email:
        return ""
    return email.rsplit("@", 1)[-1]


def check_duplicate_ids(rows, model_def):
    findings = []
    seen = defaultdict(list)
    for row in rows:
        raw_id = (row.data.get(model_def.key_field) or "").strip()
        if not raw_id:
            continue
        seen[raw_id].append(row)

    for ext_id in sorted(seen):
        occurrences = seen[ext_id]
        if len(occurrences) <= 1:
            continue
        row_numbers = sorted(r.row_number for r in occurrences)
        for row in occurrences:
            findings.append(
                make_finding(
                    model=model_def.name,
                    record_key=ext_id,
                    check="DUPLICATE_ID",
                    field_name=model_def.key_field,
                    message=(
                        f"external_id {ext_id!r} appears {len(occurrences)} times "
                        f"in the export (rows {row_numbers})"
                    ),
                    row_number=row.row_number,
                )
            )
    return findings


def check_near_duplicate_partners(rows, model_def, name_field="name", email_field="email"):
    findings = []
    buckets = defaultdict(list)
    for row in rows:
        name = row.data.get(name_field, "") or ""
        email = row.data.get(email_field, "") or ""
        norm = normalize_name(name)
        domain = email_domain(email)
        if not norm or not domain:
            continue
        buckets[(norm, domain)].append(row)

    for bucket_key in sorted(buckets):
        occurrences = buckets[bucket_key]
        if len(occurrences) <= 1:
            continue
        norm, domain = bucket_key
        keys = sorted(row.key(model_def.key_field) for row in occurrences)
        for row in occurrences:
            own_key = row.key(model_def.key_field)
            others = ", ".join(k for k in keys if k != own_key) or ", ".join(keys)
            findings.append(
                make_finding(
                    model=model_def.name,
                    record_key=own_key,
                    check="NEAR_DUPLICATE",
                    field_name=name_field,
                    message=(
                        f"looks like the same company as {others} "
                        f"(normalized name {norm!r}, email domain {domain!r})"
                    ),
                )
            )
    return findings

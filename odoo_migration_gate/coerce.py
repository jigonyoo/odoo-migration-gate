"""Strict type coercion for CSV string values into declared Odoo field types.

Deliberately narrow: this is the boundary that catches "the file loaded but
the value is not what it claims to be" -- ambiguous date formats, numbers
with thousands separators or currency symbols, and Y/N-style booleans are
all rejected rather than guessed at, because guessing is how bad data gets
into production silently.
"""
from __future__ import annotations

import datetime
import re


class CoercionError(ValueError):
    pass


_INT_RE = re.compile(r"^-?\d+$")
_FLOAT_RE = re.compile(r"^-?\d+(\.\d+)?$")
_BOOL_TRUE = {"true", "1"}
_BOOL_FALSE = {"false", "0"}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def coerce_string(raw: str) -> str:
    return raw.strip()


def coerce_integer(raw: str) -> int:
    v = raw.strip()
    if not _INT_RE.match(v):
        raise CoercionError(
            f"{raw!r} is not a valid integer "
            "(thousands separators / currency symbols are not accepted)"
        )
    return int(v)


def coerce_float(raw: str) -> float:
    v = raw.strip()
    if not _FLOAT_RE.match(v):
        raise CoercionError(
            f"{raw!r} is not a valid decimal number "
            "(thousands separators / currency symbols are not accepted)"
        )
    return float(v)


def coerce_boolean(raw: str) -> bool:
    v = raw.strip().lower()
    if v in _BOOL_TRUE:
        return True
    if v in _BOOL_FALSE:
        return False
    raise CoercionError(f"{raw!r} is not a valid boolean (use true/false or 1/0, not Y/N)")


def coerce_date(raw: str) -> datetime.date:
    v = raw.strip()
    if not _DATE_RE.match(v):
        raise CoercionError(f"{raw!r} is not an ISO date (expected YYYY-MM-DD)")
    try:
        return datetime.date.fromisoformat(v)
    except ValueError as exc:
        raise CoercionError(f"{raw!r} is not a valid calendar date") from exc


COERCERS = {
    "string": coerce_string,
    "text": coerce_string,
    "integer": coerce_integer,
    "float": coerce_float,
    "boolean": coerce_boolean,
    "date": coerce_date,
    "selection": coerce_string,
    "many2one": coerce_string,
}

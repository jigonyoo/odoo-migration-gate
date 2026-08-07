"""The Finding record every check emits. Kept uniform on purpose so the
report can sort, group, and render findings from any check the same way,
and every finding always carries the record key that makes it actionable.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    model: str
    record_key: str
    check: str
    field: str
    message: str
    detail: tuple = ()  # sorted tuple of (key, value) pairs -- keeps output deterministic

    def sort_key(self):
        return (self.model, self.check, self.record_key, self.field, self.message)

    def to_dict(self) -> dict:
        d = {
            "model": self.model,
            "record_key": self.record_key,
            "check": self.check,
            "field": self.field,
            "message": self.message,
        }
        if self.detail:
            d["detail"] = dict(self.detail)
        return d


def make_finding(model: str, record_key: str, check: str, field_name: str, message: str, **detail) -> Finding:
    return Finding(
        model=model,
        record_key=record_key,
        check=check,
        field=field_name,
        message=message,
        detail=tuple(sorted((k, str(v)) for k, v in detail.items())),
    )

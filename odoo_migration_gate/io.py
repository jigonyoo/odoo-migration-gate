"""CSV loading. Kept deliberately dumb: read the file, keep raw strings, keep
row numbers for record keys when an export lacks a usable external_id.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass


@dataclass(frozen=True)
class Row:
    model: str
    row_number: int  # 1-based, header row excluded
    data: dict

    def key(self, key_field: str) -> str:
        value = self.data.get(key_field, "")
        value = value.strip() if value else value
        return value if value else f"<row {self.row_number}>"


def load_csv(path: str, model: str) -> list:
    rows = []
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for idx, raw in enumerate(reader, start=1):
            data = {k: ("" if v is None else v) for k, v in raw.items()}
            rows.append(Row(model=model, row_number=idx, data=data))
    return rows

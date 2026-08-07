"""Loads and validates the JSON model contract that describes the target
Odoo models: required fields, field types, selection values, many2one
relations, the company currency, and the allowed unit-of-measure list.
"""
from __future__ import annotations

import json
from dataclasses import dataclass


class ContractError(ValueError):
    """Raised when a model contract JSON file is malformed."""


_VALID_TYPES = {
    "string",
    "text",
    "boolean",
    "integer",
    "float",
    "date",
    "selection",
    "many2one",
}


@dataclass(frozen=True)
class FieldDef:
    name: str
    type: str
    required: bool = False
    relation: str = ""
    allowed: tuple = ()


@dataclass(frozen=True)
class ModelDef:
    name: str
    source_file: str
    key_field: str
    fields: dict


@dataclass(frozen=True)
class Contract:
    company_currency: str
    allowed_uom: tuple
    arithmetic_tolerance_bps: int
    models: dict

    def model(self, name: str) -> ModelDef:
        try:
            return self.models[name]
        except KeyError as exc:
            raise ContractError(f"unknown model in contract: {name!r}") from exc


def _build_field(model_name: str, field_name: str, raw: dict, allowed_uom: tuple) -> FieldDef:
    ftype = raw.get("type")
    if ftype not in _VALID_TYPES:
        raise ContractError(f"{model_name}.{field_name}: unknown type {ftype!r}")
    if ftype == "many2one" and not raw.get("relation"):
        raise ContractError(f"{model_name}.{field_name}: many2one field needs 'relation'")

    allowed = raw.get("allowed")
    if allowed is None and ftype == "selection" and raw.get("allowed_ref") == "allowed_uom":
        allowed = allowed_uom

    return FieldDef(
        name=field_name,
        type=ftype,
        required=bool(raw.get("required", False)),
        relation=raw.get("relation", ""),
        allowed=tuple(allowed or ()),
    )


def load_contract(path: str) -> Contract:
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)

    required_top = {"company_currency", "allowed_uom", "models"}
    missing = required_top - raw.keys()
    if missing:
        raise ContractError(f"contract missing top-level keys: {sorted(missing)}")

    allowed_uom = tuple(raw["allowed_uom"])

    models = {}
    for model_name in sorted(raw["models"]):
        raw_model = raw["models"][model_name]
        for key in ("source_file", "key_field", "fields"):
            if key not in raw_model:
                raise ContractError(f"model {model_name!r} missing {key!r}")

        fields = {}
        for field_name in sorted(raw_model["fields"]):
            fields[field_name] = _build_field(
                model_name, field_name, raw_model["fields"][field_name], allowed_uom
            )

        key_field = raw_model["key_field"]
        if key_field not in fields:
            raise ContractError(f"model {model_name!r}: key_field {key_field!r} is not a declared field")

        models[model_name] = ModelDef(
            name=model_name,
            source_file=raw_model["source_file"],
            key_field=key_field,
            fields=fields,
        )

    return Contract(
        company_currency=raw["company_currency"],
        allowed_uom=allowed_uom,
        arithmetic_tolerance_bps=int(raw.get("arithmetic_tolerance_bps", 1)),
        models=models,
    )

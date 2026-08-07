"""Orchestrates the gate: load the contract, load every model's CSV, run
every check, and produce one verdict + work list.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checks.arithmetic import check_invoice_line_totals
from .checks.currency import check_currency_and_signs
from .checks.duplicates import check_duplicate_ids, check_near_duplicate_partners
from .checks.referential import check_referential_integrity
from .checks.required import check_required
from .checks.selection import check_selection
from .checks.types import check_types
from .contract import load_contract
from .io import load_csv
from .report import build_report, render_text

PARTNER_MODEL = "res.partner"
INVOICE_MODEL = "account.move"
INVOICE_LINE_MODEL = "account.move.line"


def run_gate(contract_path: str, data_dir: str) -> dict:
    contract = load_contract(contract_path)
    data_dir_path = Path(data_dir)

    rows_by_model = {}
    for name, model_def in contract.models.items():
        rows_by_model[name] = load_csv(str(data_dir_path / model_def.source_file), name)

    findings = []
    coerced_by_model = {}

    for name, model_def in contract.models.items():
        rows = rows_by_model[name]
        findings += check_required(rows, model_def)
        type_findings, coerced = check_types(rows, model_def)
        findings += type_findings
        coerced_by_model[name] = coerced
        findings += check_duplicate_ids(rows, model_def)
        findings += check_selection(rows, model_def, coerced)

    if PARTNER_MODEL in rows_by_model:
        findings += check_near_duplicate_partners(
            rows_by_model[PARTNER_MODEL], contract.model(PARTNER_MODEL)
        )

    targets = {
        name: {
            (row.data.get(model_def.key_field) or "").strip()
            for row in rows_by_model[name]
            if (row.data.get(model_def.key_field) or "").strip()
        }
        for name, model_def in contract.models.items()
    }
    for name, model_def in contract.models.items():
        findings += check_referential_integrity(rows_by_model[name], model_def, targets)

    if INVOICE_MODEL in rows_by_model:
        findings += check_currency_and_signs(
            rows_by_model[INVOICE_MODEL],
            contract.model(INVOICE_MODEL),
            coerced_by_model[INVOICE_MODEL],
            contract.company_currency,
        )

    if INVOICE_MODEL in rows_by_model and INVOICE_LINE_MODEL in rows_by_model:
        findings += check_invoice_line_totals(
            rows_by_model[INVOICE_MODEL],
            coerced_by_model[INVOICE_MODEL],
            rows_by_model[INVOICE_LINE_MODEL],
            coerced_by_model[INVOICE_LINE_MODEL],
            contract.arithmetic_tolerance_bps,
            contract.model(INVOICE_MODEL).key_field,
        )

    return build_report(findings)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m odoo_migration_gate.run",
        description="Validate a legacy CSV export against an Odoo model contract before import.",
    )
    parser.add_argument("--contract", default="data/contract.json", help="path to the model contract JSON")
    parser.add_argument("--data-dir", required=True, help="directory containing the legacy CSV export")
    parser.add_argument("--out", default=None, help="optional path to write the JSON report")
    parser.add_argument("--text-out", default=None, help="optional path to write the text report")
    parser.add_argument("--quiet", action="store_true", help="suppress the stdout report")
    args = parser.parse_args(argv)

    report = run_gate(args.contract, args.data_dir)
    text = render_text(report)

    if not args.quiet:
        sys.stdout.write(text)

    if args.text_out:
        out_path = Path(args.text_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

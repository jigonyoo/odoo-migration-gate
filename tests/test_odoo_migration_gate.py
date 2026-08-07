"""Tests for odoo_migration_gate.

Every test builds its own fixtures in setUp under a fresh
tempfile.mkdtemp() directory -- tests never read a fixture another test (or
the shipped demo data) wrote, and never write anywhere else.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from odoo_migration_gate.checks.duplicates import email_domain, normalize_name  # noqa: E402
from odoo_migration_gate.coerce import (  # noqa: E402
    CoercionError,
    coerce_boolean,
    coerce_date,
    coerce_float,
    coerce_integer,
)
from odoo_migration_gate.contract import ContractError, load_contract  # noqa: E402
from odoo_migration_gate.report import build_report, render_text  # noqa: E402
from odoo_migration_gate.run import run_gate  # noqa: E402

MINIMAL_CONTRACT = {
    "company_currency": "USD",
    "allowed_uom": ["Units", "Hours", "kg", "L"],
    "arithmetic_tolerance_bps": 1,
    "models": {
        "res.partner": {
            "source_file": "partners.csv",
            "key_field": "external_id",
            "fields": {
                "external_id": {"type": "string", "required": True},
                "name": {"type": "string", "required": True},
                "email": {"type": "string", "required": False},
                "is_company": {"type": "boolean", "required": False},
                "vat": {"type": "string", "required": False},
            },
        },
        "product.template": {
            "source_file": "products.csv",
            "key_field": "external_id",
            "fields": {
                "external_id": {"type": "string", "required": True},
                "name": {"type": "string", "required": True},
                "list_price": {"type": "float", "required": True},
                "uom": {"type": "selection", "required": True, "allowed_ref": "allowed_uom"},
            },
        },
        "account.move": {
            "source_file": "invoices.csv",
            "key_field": "external_id",
            "fields": {
                "external_id": {"type": "string", "required": True},
                "partner_ref": {"type": "many2one", "required": True, "relation": "res.partner"},
                "move_type": {
                    "type": "selection",
                    "required": True,
                    "allowed": ["out_invoice", "out_refund", "in_invoice", "in_refund"],
                },
                "invoice_date": {"type": "date", "required": True},
                "currency": {"type": "string", "required": True},
                "currency_rate": {"type": "float", "required": False},
                "amount_total": {"type": "float", "required": True},
            },
        },
        "account.move.line": {
            "source_file": "invoice_lines.csv",
            "key_field": "external_id",
            "fields": {
                "external_id": {"type": "string", "required": True},
                "invoice_ref": {"type": "many2one", "required": True, "relation": "account.move"},
                "quantity": {"type": "float", "required": True},
                "uom": {"type": "selection", "required": True, "allowed_ref": "allowed_uom"},
                "price_unit": {"type": "float", "required": True},
                "price_subtotal": {"type": "float", "required": True},
            },
        },
    },
}

DEFAULT_PARTNERS = [
    {"external_id": "p_acme", "name": "Acme Corp", "email": "billing@acme.com", "is_company": "true", "vat": "US1"},
    {"external_id": "p_beta", "name": "Beta Industries", "email": "contact@beta.io", "is_company": "false", "vat": ""},
]
DEFAULT_PRODUCTS = [
    {"external_id": "prod_widget", "name": "Widget", "list_price": "19.99", "uom": "Units"},
]
DEFAULT_INVOICES = [
    {
        "external_id": "inv_1",
        "partner_ref": "p_acme",
        "move_type": "out_invoice",
        "invoice_date": "2026-01-15",
        "currency": "USD",
        "currency_rate": "",
        "amount_total": "1200.00",
    },
]
DEFAULT_LINES = [
    {"external_id": "line_1", "invoice_ref": "inv_1", "quantity": "2", "uom": "Units", "price_unit": "300.00", "price_subtotal": "600.00"},
    {"external_id": "line_2", "invoice_ref": "inv_1", "quantity": "1", "uom": "Units", "price_unit": "600.00", "price_subtotal": "600.00"},
]

FILES = {
    "partners.csv": (
        ["external_id", "name", "email", "is_company", "vat"],
        "partners",
    ),
    "products.csv": (
        ["external_id", "name", "list_price", "uom"],
        "products",
    ),
    "invoices.csv": (
        ["external_id", "partner_ref", "move_type", "invoice_date", "currency", "currency_rate", "amount_total"],
        "invoices",
    ),
    "invoice_lines.csv": (
        ["external_id", "invoice_ref", "quantity", "uom", "price_unit", "price_subtotal"],
        "invoice_lines",
    ),
}


def _write_csv(path: Path, header: list, rows: list) -> None:
    import csv

    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for row in rows:
            writer.writerow([row.get(col, "") for col in header])


class GateFixture:
    """Builds a full contract + CSV set in a temp dir, with sane defaults
    that pass every check, so each test only has to override what it wants
    to break.
    """

    def __init__(self, tmpdir: Path, *, partners=None, products=None, invoices=None, lines=None, contract=None):
        self.tmpdir = tmpdir
        self.contract_dict = contract if contract is not None else json.loads(json.dumps(MINIMAL_CONTRACT))
        self.contract_path = tmpdir / "contract.json"
        self.contract_path.write_text(json.dumps(self.contract_dict), encoding="utf-8")

        data = {
            "partners.csv": partners if partners is not None else DEFAULT_PARTNERS,
            "products.csv": products if products is not None else DEFAULT_PRODUCTS,
            "invoices.csv": invoices if invoices is not None else DEFAULT_INVOICES,
            "invoice_lines.csv": lines if lines is not None else DEFAULT_LINES,
        }
        for filename, rows in data.items():
            header, _ = FILES[filename]
            _write_csv(tmpdir / filename, header, rows)

    def run(self) -> dict:
        return run_gate(str(self.contract_path), str(self.tmpdir))


class BaseGateTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix="odoo_migration_gate_test_"))
        self.addCleanup(shutil.rmtree, self.tmpdir, ignore_errors=True)


class CleanFixtureIsLoadableTest(BaseGateTest):
    def test_default_fixture_has_zero_findings(self):
        fixture = GateFixture(self.tmpdir)
        report = fixture.run()
        self.assertEqual(report["verdict"], "LOADABLE")
        self.assertEqual(report["finding_count"], 0)
        self.assertEqual(report["findings"], [])


class RequiredFieldTest(BaseGateTest):
    def test_missing_required_name_is_reported(self):
        partners = [dict(DEFAULT_PARTNERS[0], name="")]
        fixture = GateFixture(self.tmpdir, partners=partners, invoices=[], lines=[])
        # invoices/lines reference p_acme which still exists; keep default set
        fixture = GateFixture(self.tmpdir, partners=partners)
        report = fixture.run()
        checks = {f["check"] for f in report["findings"]}
        self.assertIn("REQUIRED", checks)
        matches = [f for f in report["findings"] if f["check"] == "REQUIRED"]
        self.assertEqual(matches[0]["record_key"], "p_acme")
        self.assertEqual(matches[0]["field"], "name")
        self.assertEqual(report["verdict"], "BLOCKED")


class TypeCoercionTest(BaseGateTest):
    def test_boolean_yn_is_rejected(self):
        partners = [dict(DEFAULT_PARTNERS[0], is_company="Y")]
        fixture = GateFixture(self.tmpdir, partners=partners)
        report = fixture.run()
        type_findings = [f for f in report["findings"] if f["check"] == "TYPE"]
        self.assertEqual(len(type_findings), 1)
        self.assertEqual(type_findings[0]["field"], "is_company")

    def test_ambiguous_date_is_rejected(self):
        invoices = [dict(DEFAULT_INVOICES[0], invoice_date="15/01/2026")]
        fixture = GateFixture(self.tmpdir, invoices=invoices)
        report = fixture.run()
        type_findings = [f for f in report["findings"] if f["check"] == "TYPE" and f["field"] == "invoice_date"]
        self.assertEqual(len(type_findings), 1)

    def test_thousands_separator_is_rejected(self):
        products = [dict(DEFAULT_PRODUCTS[0], list_price="1,299.00")]
        fixture = GateFixture(self.tmpdir, products=products)
        report = fixture.run()
        type_findings = [f for f in report["findings"] if f["check"] == "TYPE" and f["field"] == "list_price"]
        self.assertEqual(len(type_findings), 1)

    def test_currency_symbol_is_rejected(self):
        products = [dict(DEFAULT_PRODUCTS[0], list_price="$19.99")]
        fixture = GateFixture(self.tmpdir, products=products)
        report = fixture.run()
        type_findings = [f for f in report["findings"] if f["check"] == "TYPE" and f["field"] == "list_price"]
        self.assertEqual(len(type_findings), 1)

    def test_coerce_helpers_directly(self):
        self.assertEqual(coerce_integer("42"), 42)
        self.assertEqual(coerce_float("19.99"), 19.99)
        self.assertIs(coerce_boolean("true"), True)
        self.assertIs(coerce_boolean("0"), False)
        self.assertEqual(coerce_date("2026-01-15").isoformat(), "2026-01-15")
        with self.assertRaises(CoercionError):
            coerce_integer("1,000")
        with self.assertRaises(CoercionError):
            coerce_float("$5.00")
        with self.assertRaises(CoercionError):
            coerce_boolean("Y")
        with self.assertRaises(CoercionError):
            coerce_date("01/15/2026")


class ReferentialIntegrityTest(BaseGateTest):
    def test_dangling_partner_ref_is_reported_with_the_key(self):
        invoices = [dict(DEFAULT_INVOICES[0], partner_ref="p_ghost")]
        fixture = GateFixture(self.tmpdir, invoices=invoices)
        report = fixture.run()
        ref_findings = [f for f in report["findings"] if f["check"] == "REF_INTEGRITY"]
        self.assertEqual(len(ref_findings), 1)
        self.assertEqual(ref_findings[0]["detail"]["dangling_key"], "p_ghost")

    def test_dangling_invoice_ref_on_lines_is_reported(self):
        lines = [dict(DEFAULT_LINES[0], invoice_ref="inv_ghost")]
        fixture = GateFixture(self.tmpdir, lines=lines)
        report = fixture.run()
        ref_findings = [f for f in report["findings"] if f["check"] == "REF_INTEGRITY"]
        self.assertEqual(len(ref_findings), 1)
        self.assertEqual(ref_findings[0]["model"], "account.move.line")
        self.assertEqual(ref_findings[0]["detail"]["dangling_key"], "inv_ghost")


class DuplicateTest(BaseGateTest):
    def test_duplicate_external_id_is_reported_for_both_rows(self):
        partners = DEFAULT_PARTNERS + [dict(DEFAULT_PARTNERS[1], external_id="p_beta")]
        fixture = GateFixture(self.tmpdir, partners=partners)
        report = fixture.run()
        dup_findings = [f for f in report["findings"] if f["check"] == "DUPLICATE_ID"]
        self.assertEqual(len(dup_findings), 2)
        self.assertTrue(all(f["record_key"] == "p_beta" for f in dup_findings))

    def test_near_duplicate_partner_same_name_same_domain(self):
        partners = DEFAULT_PARTNERS + [
            {"external_id": "p_acme2", "name": "ACME CORP.", "email": "sales@acme.com", "is_company": "true", "vat": ""}
        ]
        fixture = GateFixture(self.tmpdir, partners=partners)
        report = fixture.run()
        near = [f for f in report["findings"] if f["check"] == "NEAR_DUPLICATE"]
        self.assertEqual(len(near), 2)
        self.assertEqual({f["record_key"] for f in near}, {"p_acme", "p_acme2"})

    def test_same_name_different_domain_is_not_flagged(self):
        partners = DEFAULT_PARTNERS + [
            {"external_id": "p_acme_other", "name": "Acme Corp", "email": "billing@acme-other.com", "is_company": "true", "vat": ""}
        ]
        fixture = GateFixture(self.tmpdir, partners=partners)
        report = fixture.run()
        near = [f for f in report["findings"] if f["check"] == "NEAR_DUPLICATE"]
        self.assertEqual(near, [])

    def test_normalize_name_and_email_domain_helpers(self):
        self.assertEqual(normalize_name("ACME, Corp."), normalize_name("acme corp"))
        self.assertEqual(email_domain("Sales@ACME.com"), "acme.com")
        self.assertEqual(email_domain("not-an-email"), "")


class SelectionTest(BaseGateTest):
    def test_move_type_outside_allowed_set(self):
        invoices = [dict(DEFAULT_INVOICES[0], move_type="weird_type")]
        fixture = GateFixture(self.tmpdir, invoices=invoices)
        report = fixture.run()
        sel = [f for f in report["findings"] if f["check"] == "SELECTION" and f["field"] == "move_type"]
        self.assertEqual(len(sel), 1)

    def test_uom_outside_allowed_list(self):
        lines = [dict(DEFAULT_LINES[0], uom="Pcs"), DEFAULT_LINES[1]]
        fixture = GateFixture(self.tmpdir, lines=lines)
        report = fixture.run()
        sel = [f for f in report["findings"] if f["check"] == "SELECTION" and f["field"] == "uom"]
        self.assertEqual(len(sel), 1)
        self.assertEqual(sel[0]["record_key"], "line_1")


class CurrencyAndSignTest(BaseGateTest):
    def test_foreign_currency_without_rate_is_flagged(self):
        invoices = [dict(DEFAULT_INVOICES[0], currency="EUR", currency_rate="")]
        fixture = GateFixture(self.tmpdir, invoices=invoices)
        report = fixture.run()
        cur = [f for f in report["findings"] if f["check"] == "CURRENCY"]
        self.assertEqual(len(cur), 1)

    def test_foreign_currency_with_rate_is_not_flagged(self):
        invoices = [dict(DEFAULT_INVOICES[0], currency="EUR", currency_rate="0.92")]
        fixture = GateFixture(self.tmpdir, invoices=invoices)
        report = fixture.run()
        cur = [f for f in report["findings"] if f["check"] == "CURRENCY"]
        self.assertEqual(cur, [])

    def test_credit_note_with_positive_amount_is_flagged(self):
        invoices = [dict(DEFAULT_INVOICES[0], move_type="out_refund", amount_total="1200.00")]
        lines = [dict(DEFAULT_LINES[0], price_subtotal="600.00"), dict(DEFAULT_LINES[1], price_subtotal="600.00")]
        fixture = GateFixture(self.tmpdir, invoices=invoices, lines=lines)
        report = fixture.run()
        sign = [f for f in report["findings"] if f["check"] == "SIGN_CONVENTION"]
        self.assertEqual(len(sign), 1)
        self.assertEqual(sign[0]["record_key"], "inv_1")

    def test_invoice_with_negative_amount_is_flagged(self):
        invoices = [dict(DEFAULT_INVOICES[0], move_type="out_invoice", amount_total="-1200.00")]
        lines = [dict(DEFAULT_LINES[0], price_subtotal="-600.00"), dict(DEFAULT_LINES[1], price_subtotal="-600.00")]
        fixture = GateFixture(self.tmpdir, invoices=invoices, lines=lines)
        report = fixture.run()
        sign = [f for f in report["findings"] if f["check"] == "SIGN_CONVENTION"]
        self.assertEqual(len(sign), 1)


class ArithmeticTest(BaseGateTest):
    def test_mismatched_total_is_reported_with_delta(self):
        invoices = [dict(DEFAULT_INVOICES[0], amount_total="999.00")]
        fixture = GateFixture(self.tmpdir, invoices=invoices)
        report = fixture.run()
        arith = [f for f in report["findings"] if f["check"] == "ARITHMETIC"]
        self.assertEqual(len(arith), 1)
        self.assertEqual(arith[0]["detail"]["delta"], "-201.0")

    def test_rounding_within_tolerance_is_not_reported(self):
        invoices = [dict(DEFAULT_INVOICES[0], amount_total="1200.004")]
        fixture = GateFixture(self.tmpdir, invoices=invoices)
        report = fixture.run()
        arith = [f for f in report["findings"] if f["check"] == "ARITHMETIC"]
        self.assertEqual(arith, [])

    def test_exact_match_is_not_reported(self):
        fixture = GateFixture(self.tmpdir)
        report = fixture.run()
        arith = [f for f in report["findings"] if f["check"] == "ARITHMETIC"]
        self.assertEqual(arith, [])


class ContractLoadingTest(BaseGateTest):
    def test_missing_top_level_key_raises(self):
        bad = {"models": {}}
        path = self.tmpdir / "bad_contract.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(ContractError):
            load_contract(str(path))

    def test_many2one_without_relation_raises(self):
        bad = json.loads(json.dumps(MINIMAL_CONTRACT))
        bad["models"]["account.move"]["fields"]["partner_ref"] = {"type": "many2one", "required": True}
        path = self.tmpdir / "bad_contract.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(ContractError):
            load_contract(str(path))

    def test_valid_contract_loads(self):
        path = self.tmpdir / "contract.json"
        path.write_text(json.dumps(MINIMAL_CONTRACT), encoding="utf-8")
        contract = load_contract(str(path))
        self.assertEqual(contract.company_currency, "USD")
        self.assertIn("res.partner", contract.models)
        partner_model = contract.model("res.partner")
        self.assertEqual(partner_model.key_field, "external_id")

    def test_unknown_model_raises(self):
        path = self.tmpdir / "contract.json"
        path.write_text(json.dumps(MINIMAL_CONTRACT), encoding="utf-8")
        contract = load_contract(str(path))
        with self.assertRaises(ContractError):
            contract.model("does.not.exist")


class ReportDeterminismTest(BaseGateTest):
    def test_report_ordering_is_stable_regardless_of_finding_order(self):
        from odoo_migration_gate.findings import make_finding

        f1 = make_finding("res.partner", "b", "REQUIRED", "name", "msg b")
        f2 = make_finding("res.partner", "a", "REQUIRED", "name", "msg a")
        f3 = make_finding("account.move", "z", "TYPE", "amount_total", "msg z")

        report1 = build_report([f1, f2, f3])
        report2 = build_report([f3, f2, f1])
        self.assertEqual(report1, report2)
        self.assertEqual([f["record_key"] for f in report1["findings"]], ["z", "a", "b"])

    def test_render_text_is_deterministic(self):
        fixture = GateFixture(
            self.tmpdir,
            partners=[dict(DEFAULT_PARTNERS[0], is_company="Y")],
        )
        report1 = fixture.run()
        report2 = fixture.run()
        self.assertEqual(render_text(report1), render_text(report2))


class ExitCodeAndCliTest(BaseGateTest):
    def _run_module(self, data_dir: Path, contract_path: Path):
        env = dict(os.environ)
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "odoo_migration_gate.run",
                "--contract",
                str(contract_path),
                "--data-dir",
                str(data_dir),
                "--quiet",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
        )

    def test_clean_export_exits_zero(self):
        fixture = GateFixture(self.tmpdir)
        result = self._run_module(self.tmpdir, fixture.contract_path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_broken_export_exits_nonzero(self):
        fixture = GateFixture(self.tmpdir, partners=[dict(DEFAULT_PARTNERS[0], name="")])
        result = self._run_module(self.tmpdir, fixture.contract_path)
        self.assertNotEqual(result.returncode, 0)

    def test_shipped_broken_fixture_is_blocked(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "odoo_migration_gate.run",
                "--contract",
                str(REPO_ROOT / "data" / "contract.json"),
                "--data-dir",
                str(REPO_ROOT / "data" / "legacy_broken"),
                "--quiet",
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)

    def test_shipped_clean_fixture_passes(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "odoo_migration_gate.run",
                "--contract",
                str(REPO_ROOT / "data" / "contract.json"),
                "--data-dir",
                str(REPO_ROOT / "data" / "legacy_clean"),
                "--quiet",
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()

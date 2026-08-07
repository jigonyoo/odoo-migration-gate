# odoo-migration-gate

[![CI](https://github.com/jigonyoo/odoo-migration-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/jigonyoo/odoo-migration-gate/actions/workflows/ci.yml)

**A pre-load validation gate for ERP data migrations into Odoo: it checks legacy CSV exports against a declared model contract before any import runs, and blocks with a per-record work list instead of letting bad data land silently.**

Runs offline. Python 3 standard library only. Zero runtime dependencies.

## The problem

"The import ran without errors" is not the same claim as "the data is right." Odoo's `load()` / `create()` calls are permissive by design: they will happily create a `res.partner` from a blank name, accept an invoice line that references an invoice that doesn't exist yet (or never will), create two partner records for the same company because nobody normalized "Acme Corp" and "ACME CORP.", or post an invoice whose line total is off by 99.00 because a header field was hand-typed. None of that raises an exception. All of it becomes a support ticket three weeks after go-live, usually from Finance, usually about a number that doesn't reconcile.

A migration script that only checks "did the API call succeed" is checking the wrong thing. It needs to check the data *against the shape the target system expects* before a single record is created — required fields, types, foreign keys, uniqueness, allowed values, currency handling, and cross-file totals. That is what this gate does: it is a schema-and-integrity check that runs against the CSV export directly, so the blocked list exists before the import, not after.

## Quickstart

```
make demo        # run the gate against both fixtures, write reports to data/out/
make test         # run the test suite
make gate         # run against the broken fixture -- exits non-zero (blocked)
make gate-clean   # run against the clean fixture -- exits 0 (loadable)
```

Or directly:

```
python -m odoo_migration_gate.run --contract data/contract.json --data-dir data/legacy_broken
```

Docker (fully offline — `network_mode: none`):

```
docker compose up gate         # broken fixture, exits non-zero
docker compose up gate-clean   # clean fixture, exits 0
docker compose up test
docker compose up demo
```

## What it catches (before → after)

| | naive check | this gate |
|---|---|---|
| what it verifies | the import API call returned success | every field, reference, and cross-file total matches the declared contract |
| a blank required field | silently creates an empty record | blocked, with the record key and field name |
| a dangling `partner_ref` | creates an orphaned invoice, or fails deep in Odoo's own constraint layer with a stack trace | blocked before load, reporting the exact missing external_id |
| two rows for the same company | both get created — you now have two `res.partner` records | flagged as a near-duplicate, by name + email domain, before either is created |
| a line total that doesn't foot to the header | invoice posts anyway, at the wrong number | blocked, with the delta reported in currency units |
| `Y`/`N` in a boolean column | Odoo's CSV loader may coerce it wrong depending on locale, or reject the whole batch with no per-row detail | blocked per-row, naming the exact value and field |

Real findings from the shipped broken fixture (`data/legacy_broken/`, 6 partners / 3 products / 7 invoices / 10 invoice lines in, 16 findings out):

```
VERDICT: BLOCKED
findings: 16
by check:
  ARITHMETIC: 1
  CURRENCY: 1
  DUPLICATE_ID: 2
  NEAR_DUPLICATE: 2
  REF_INTEGRITY: 2
  REQUIRED: 1
  SELECTION: 3
  SIGN_CONVENTION: 1
  TYPE: 3

  1. [ARITHMETIC] account.move inv_1006 field=amount_total: amount_total 999.0 does not match the sum of 2 line(s) (900.0); delta 99.0
  2. [CURRENCY] account.move inv_1002 field=currency: invoice currency 'EUR' differs from the company currency 'USD' and no currency_rate was supplied
  3. [REF_INTEGRITY] account.move inv_1003 field=partner_ref: 'partner_ref' points at res.partner external_id 'p_ghost' which does not exist in the export
  4. [SELECTION] account.move inv_1007 field=move_type: value 'weird_type' is not in the allowed set for 'move_type'
  5. [SIGN_CONVENTION] account.move inv_1004 field=amount_total: move_type 'out_refund' is a credit note and should carry a non-positive amount_total, found 250.0
  6. [TYPE] account.move inv_1005 field=invoice_date: '15/01/2026' is not an ISO date (expected YYYY-MM-DD)
  7. [REF_INTEGRITY] account.move.line line_10 field=invoice_ref: 'invoice_ref' points at account.move external_id 'inv_ghost' which does not exist in the export
  8. [SELECTION] account.move.line line_5 field=uom: value 'Pcs' is not in the allowed set for 'uom'
  9. [SELECTION] product.template prod_hours field=uom: value 'Hrs' is not in the allowed set for 'uom'
 10. [TYPE] product.template prod_bad_price field=list_price: '1,299.00' is not a valid decimal number
 11. [DUPLICATE_ID] res.partner p_dup field=external_id: external_id 'p_dup' appears 2 times in the export (rows [4, 5])
 12. [DUPLICATE_ID] res.partner p_dup field=external_id: external_id 'p_dup' appears 2 times in the export (rows [4, 5])
 13. [NEAR_DUPLICATE] res.partner p_acme field=name: looks like the same company as p_acme2 (normalized name 'acme corp', email domain 'acme.com')
 14. [NEAR_DUPLICATE] res.partner p_acme2 field=name: looks like the same company as p_acme (normalized name 'acme corp', email domain 'acme.com')
 15. [REQUIRED] res.partner p_missing_name field=name: required field 'name' is missing or blank
 16. [TYPE] res.partner p_acme field=is_company: 'Y' is not a valid boolean (use true/false or 1/0, not Y/N)
```

The clean fixture (`data/legacy_clean/`) passes the same checks with **0 findings** — the gate does not cry wolf on data that is actually fine, which matters as much as catching what's broken.

## The layers

Each layer catches a failure mode that is invisible to "the import didn't throw":

1. **Required / null** — a contract field marked required that is missing or blank. Odoo will create the record anyway with a blank value unless a server-side constraint happens to catch it, and not every field has one.
2. **Type coercion** — values that look plausible as text but won't coerce to the declared type: non-ISO dates (`15/01/2026`), numbers with thousands separators or currency symbols (`1,299.00`, `$19.99`), booleans spelled `Y`/`N`. CSV has no type system, so a spreadsheet export can carry a column that *looks* numeric or boolean and isn't, and nothing about reading the file will tell you that.
3. **Referential integrity (many2one)** — a `partner_ref` or `invoice_ref` pointing at an external_id that doesn't exist anywhere in the export. This is invisible at import time if the target system creates records progressively and the reference happens to resolve to *something* (e.g. an unrelated existing record with a colliding id) — you get a wrong link, not an error.
4. **Duplicate external ids, and near-duplicate partners** — the same external_id appearing twice (a straightforward loader hazard: whichever row loads second wins, silently), and two partner rows that are the same company in every way that matters (normalized name + email domain) but weren't deduplicated upstream. Odoo's `create()` has no idea these are the same company; it will make two.
5. **Selection field violations** — a `move_type` or unit of measure outside the contract's declared allowed set. A selection field with an unrecognized value either gets rejected with a generic error deep in the stack, or (depending on the loader) silently drops to a default — neither tells you which row.
6. **Currency / unit mismatch** — an invoice in a currency other than the company currency with no conversion rate on record (the amount is then ambiguous — is 500 EUR or 500 already-converted-to-USD?), and credit notes/invoices whose amount sign doesn't match the accounting convention for their `move_type`. Both are silent until someone reconciles the books.
7. **Cross-file arithmetic** — invoice header `amount_total` vs. the sum of its lines, with a basis-point tolerance floored at one cent so real rounding is absorbed but a real mismatch (like the 99.00 delta above) is not. This is the check that catches a hand-edited header value that nobody re-summed.

## ⛔ Limits

**No Odoo instance is involved.** This validates the export against a **declared schema contract** (`data/contract.json`), not a live Odoo database. It cannot check:

- Odoo access rights / record rules
- server-side model constraints (SQL constraints, Python `@api.constrains`)
- automated actions, server actions, or workflow transitions triggered on create
- module-specific business rules not captured in the contract (fiscal position logic, stock valuation, multi-company routing, and so on)

It is a **pre-flight check**, not a substitute for a staging import. Run this first to catch the mechanical and structural problems cheaply; still do a staging import against a real Odoo instance before touching production.

## Layout

```
odoo_migration_gate/     package: contract.py, io.py, coerce.py, findings.py, report.py, run.py, checks/
data/contract.json       the model contract (required fields, types, selections, many2one relations, currency, UoM)
data/legacy_broken/      fixture that trips every check (16 findings)
data/legacy_clean/       fixture that passes cleanly (0 findings)
data/out/                demo reports, written by run_demo.py / make demo
scripts/                 check_no_network.sh, verify_determinism.sh
tests/                   unittest suite, all fixtures built in setUp under tempfile.mkdtemp()
run_demo.py              runs both fixtures, writes data/out/*_report.{txt,json}
```

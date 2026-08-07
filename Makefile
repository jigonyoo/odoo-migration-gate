.PHONY: demo test gate gate-clean lint clean

PYTHON ?= python3

## Run the gate against both fixtures and write reports to data/out/
demo:
	$(PYTHON) run_demo.py

## Run the test suite
test:
	$(PYTHON) -m pytest -q

## Run the gate against the broken export -- expected to exit non-zero (blocked)
gate:
	$(PYTHON) -m odoo_migration_gate.run --contract data/contract.json --data-dir data/legacy_broken

## Run the gate against the clean export -- expected to exit 0 (loadable)
gate-clean:
	$(PYTHON) -m odoo_migration_gate.run --contract data/contract.json --data-dir data/legacy_clean

## Confirm the package makes no network calls
lint:
	! grep -rE "import (requests|urllib|http|socket)" odoo_migration_gate

## Remove generated report files only (never touches shipped fixtures/scripts)
clean:
	rm -f data/out/*.txt data/out/*.json

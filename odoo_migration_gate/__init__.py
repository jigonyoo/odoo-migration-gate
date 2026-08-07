"""odoo_migration_gate: pre-load validation gate for ERP-to-Odoo data migrations.

Checks legacy CSV exports against a declared Odoo model contract before any
import runs, and blocks with a per-record work list when the data would not
load cleanly. Standard library only, fully offline, deterministic.
"""

__version__ = "1.0.0"

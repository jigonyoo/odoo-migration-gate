#!/usr/bin/env python3
"""Run the migration gate against both shipped fixtures and write reports to
data/out/. Overwrites files under data/out/ on every run -- it never deletes
data/out/ itself or any other shipped file. Given the same fixtures, running
this twice produces byte-identical output.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from odoo_migration_gate.report import render_text  # noqa: E402
from odoo_migration_gate.run import run_gate  # noqa: E402

CONTRACT = ROOT / "data" / "contract.json"
OUT_DIR = ROOT / "data" / "out"

FIXTURES = {
    "broken": ROOT / "data" / "legacy_broken",
    "clean": ROOT / "data" / "legacy_clean",
}


def run_one(name: str, data_dir: Path) -> dict:
    report = run_gate(str(CONTRACT), str(data_dir))
    text = render_text(report)
    (OUT_DIR / f"{name}_report.txt").write_text(text, encoding="utf-8")
    (OUT_DIR / f"{name}_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    exit_code = 0
    for name, data_dir in FIXTURES.items():
        report = run_one(name, data_dir)
        print(f"== {name} export: {report['verdict']} ({report['finding_count']} findings) ==")
        if name == "broken" and report["finding_count"] == 0:
            print("expected the broken fixture to produce findings but it did not", file=sys.stderr)
            exit_code = 1
        if name == "clean" and report["finding_count"] != 0:
            print("expected the clean fixture to pass with zero findings but it did not", file=sys.stderr)
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

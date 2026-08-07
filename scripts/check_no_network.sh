#!/usr/bin/env bash
# Fails if the package imports anything that could reach the network.
# Used by CI and by `make lint`.
set -euo pipefail

cd "$(dirname "$0")/.."

if grep -rEn "import (requests|urllib|http|socket)" odoo_migration_gate; then
    echo "found a network-capable import in odoo_migration_gate/ -- this package must stay offline" >&2
    exit 1
fi

echo "no network-capable imports found"

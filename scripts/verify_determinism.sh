#!/usr/bin/env bash
# Runs the demo twice and confirms the reports are byte-identical, i.e. the
# gate is deterministic given the same input.
set -euo pipefail

cd "$(dirname "$0")/.."

python3 run_demo.py > /dev/null
md5sum data/out/broken_report.txt data/out/broken_report.json \
       data/out/clean_report.txt data/out/clean_report.json > /tmp/gate_run1.md5

python3 run_demo.py > /dev/null
md5sum data/out/broken_report.txt data/out/broken_report.json \
       data/out/clean_report.txt data/out/clean_report.json > /tmp/gate_run2.md5

if ! diff -u /tmp/gate_run1.md5 /tmp/gate_run2.md5; then
    echo "demo output is not deterministic" >&2
    exit 1
fi

echo "demo output is byte-identical across two runs"
cat /tmp/gate_run2.md5

"""Turns a flat list of Finding objects into a deterministic verdict + work
list, and renders it as text or JSON. Everything is sorted before it is
emitted so repeated runs on the same input are byte-identical.
"""
from __future__ import annotations

from collections import Counter


def build_report(findings) -> dict:
    sorted_findings = sorted(findings, key=lambda f: f.sort_key())
    counts = Counter(f.check for f in sorted_findings)
    return {
        "verdict": "BLOCKED" if sorted_findings else "LOADABLE",
        "finding_count": len(sorted_findings),
        "counts_by_check": dict(sorted(counts.items())),
        "findings": [f.to_dict() for f in sorted_findings],
    }


def render_text(report: dict) -> str:
    lines = []
    lines.append(f"VERDICT: {report['verdict']}")
    lines.append(f"findings: {report['finding_count']}")
    if report["counts_by_check"]:
        lines.append("by check:")
        for check, count in report["counts_by_check"].items():
            lines.append(f"  {check}: {count}")
    lines.append("")
    for i, f in enumerate(report["findings"], start=1):
        detail = ""
        if f.get("detail"):
            detail = " (" + ", ".join(f"{k}={v}" for k, v in sorted(f["detail"].items())) + ")"
        lines.append(f"{i:>3}. [{f['check']}] {f['model']} {f['record_key']} field={f['field']}: {f['message']}{detail}")
    lines.append("")
    return "\n".join(lines)

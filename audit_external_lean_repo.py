"""
UNA External Lean 4 Repository Signature Extractor & Comparator (V0.1)
======================================================================
Authorship Provenance: EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA
Purpose: Extract all public `theorem`/`def`/`structure` statement headers from
         any local Lean 4 repository (such as a local clone of `openai/math`
         Family 386 or our 6 Clay Millennium labs) and run a combined static +
         optional live Lean 4 kernel audit with SHA-256 receipt output.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Dict, List

from lean4_proof_auditor import (
    AUTHORSHIP_PROVENANCE,
    audit_lean_directory,
    strip_lean_comments,
)

_THEOREM_HEADER_RE = re.compile(
    r"(?m)^\s*(theorem|lemma|def|abbrev|structure)\s+([A-Za-z0-9_'.]+)\s*([^\n]*)"
)


def extract_declaration_headers(path: Path) -> List[Dict[str, str]]:
    """Extract normalized declaration headers from a Lean 4 file (comments stripped)."""
    cleaned = strip_lean_comments(path.read_text(encoding="utf-8"))
    headers: List[Dict[str, str]] = []
    for m in _THEOREM_HEADER_RE.finditer(cleaned):
        headers.append({
            "kind": m.group(1),
            "name": m.group(2),
            "signature_line": re.sub(r"\s+", " ", m.group(3)).strip()[:160],
        })
    return headers


def audit_and_index_external_repo(root: Path, run_kernel: bool = False, lean_bin: str = "lean") -> Dict[str, object]:
    """Run full static (+ optional kernel) audit and build a human-auditable signature index."""
    base_audit = audit_lean_directory(root, run_kernel=run_kernel, lean_bin=lean_bin)
    index: Dict[str, List[Dict[str, str]]] = {}
    total_decls = 0
    for lf in sorted(root.rglob("*.lean")):
        rel = str(lf.relative_to(root))
        hdrs = extract_declaration_headers(lf)
        index[rel] = hdrs
        total_decls += len(hdrs)

    kernel_failures = []
    if run_kernel:
        for fentry in base_audit["files"]:
            k = fentry.get("kernel", {})
            if not k.get("kernel_passed", False):
                kernel_failures.append({
                    "file": fentry["relative_path"],
                    "exit_code": k.get("exit_code"),
                    "stderr": k.get("stderr", ""),
                    "non_standard_axioms": k.get("axiom_audit", {}).get("non_standard_axioms", {}),
                })

    report = {
        "schema": "UNA_LEAN4_EXTERNAL_REPO_AUDIT_RECEIPT_V0_1",
        "authorship_provenance": AUTHORSHIP_PROVENANCE,
        "root": str(root),
        "verdict": base_audit["verdict"],
        "files_audited": base_audit["files_audited"],
        "total_declarations_indexed": total_decls,
        "all_static_clean": base_audit["all_static_clean"],
        "all_kernel_clean": base_audit["all_kernel_clean"],
        "kernel_failures": kernel_failures,
        "declaration_index": index,
        "base_audit_receipt_sha256": base_audit["receipt_sha256"],
    }
    report["combined_receipt_sha256"] = hashlib.sha256(
        json.dumps(report, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return report


if __name__ == "__main__":
    import sys
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    do_kernel = "--kernel" in sys.argv
    lbin = "lean"
    for arg in sys.argv:
        if arg.startswith("--lean="):
            lbin = arg.split("=", 1)[1]
    print(json.dumps(audit_and_index_external_repo(target, run_kernel=do_kernel, lean_bin=lbin), indent=2))

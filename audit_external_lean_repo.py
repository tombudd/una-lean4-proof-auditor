"""
UNA External Lean 4 Repository Signature Extractor & Comparator (V0.5)
======================================================================
Authorship Provenance: EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA
Reuses single-pass comment-stripped results from `audit_lean_directory` (no double I/O).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, List

from lean4_proof_auditor import (
    AUTHORSHIP_PROVENANCE,
    audit_lean_directory,
)


def audit_and_index_external_repo(
    root: Path,
    run_kernel: bool = False,
    lean_bin: str = "lean",
    timeout_s: int = 120,
    use_lake: bool = False,
    lake_bin: str = "lake",
) -> Dict[str, object]:
    """Run static lint (+ optional kernel / lake) audit and build a portable signature index."""
    base_audit = audit_lean_directory(
        root,
        run_kernel=run_kernel,
        lean_bin=lean_bin,
        timeout_s=timeout_s,
        use_lake=use_lake,
        lake_bin=lake_bin,
    )
    full_reports = base_audit.pop("_full_file_reports", [])

    index: Dict[str, List[Dict[str, str]]] = {}
    total_decls = 0
    kernel_failures = []

    for fentry in full_reports:
        rel = fentry["relative_path"]
        hdrs = fentry["static"].get("declaration_headers", [])
        index[rel] = hdrs
        total_decls += len(hdrs)
        if run_kernel:
            k = fentry.get("kernel", {})
            if not k.get("kernel_passed", False):
                kernel_failures.append({
                    "file": rel,
                    "exit_code": k.get("exit_code"),
                    "stderr": k.get("stderr", ""),
                    "stdout_excerpt": k.get("stdout_excerpt", ""),
                    "missing_print_axioms": k.get("missing_print_axioms", False),
                    "unaudited_theorems": k.get("unaudited_theorems", []),
                    "non_standard_axioms": k.get("axiom_audit", {}).get("non_standard_axioms", {}),
                })

    report = {
        "schema": "UNA_LEAN4_EXTERNAL_REPO_AUDIT_RECEIPT_V0_6",
        "authorship_provenance": AUTHORSHIP_PROVENANCE,
        "verdict": base_audit["verdict"],
        "use_lake": use_lake,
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

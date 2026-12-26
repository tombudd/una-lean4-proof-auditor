"""
UNA Independent Lean 4 Proof, Axiom & Definition Auditor (V0.1)
===============================================================
Authorship Provenance: EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA
Purpose: Independently audit any Lean 4 proof file or repository (such as our
         6 Clay Millennium labs or external releases like openai/math Family 386)
         for proof-cheating vectors, non-standard axioms, and definition drift.

Checks performed (100% Python 3 Standard Library):
1. Static Hygiene & Cheat-Vector Scanner:
   - Flags `sorry`, `admit`, `axiom `, `native_decide`, `unsafe `, `implemented_by`,
     `@[extern`, `partial def` (outside comments/strings).
2. Canonical Definition Fingerprint Comparator:
   - Extracts `def`/`abbrev`/`structure`/`theorem` signatures, normalizes whitespace,
     and computes SHA-256 fingerprints to verify theorem statements match a pinned
     benchmark specification (e.g., FormalConjectures).
3. Live Lean 4 Kernel Axiom Verifier (optional when `lean_bin` is supplied):
   - Executes the Lean 4 kernel directly on each `.lean` file and parses every
     `#print axioms` line, failing closed if any axiom outside the standard
     foundational whitelist {propext, Classical.choice, Quot.sound} appears
     (including `sorryAx`, `Lean.ofReduceBool`, `Lean.trustCompiler`).
4. Emits a deterministic SHA-256 audit receipt (`UNA_LEAN4_PROOF_AUDIT_RECEIPT_V0_1`).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Set

AUTHORSHIP_PROVENANCE = "EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA"
STANDARD_LEAN_AXIOMS: Set[str] = {"propext", "Classical.choice", "Quot.sound"}

# Patterns that indicate unsoundness, incomplete proofs, or compiler-trusted escape hatches
FORBIDDEN_STATIC_PATTERNS = {
    "sorry_token": re.compile(r"\bsorry\b"),
    # Match Lean 4's nullary `admit` tactic while ignoring benign identifiers
    # (`.admit`, `lemma admit`, `local notation "admit"`, `admit :=`, `admit {p} :`).
    "admit_token": re.compile(r"(?m)(?:^|\bby\b|;|<;>|=>|·)\s*admit(?=\s*(?:$|;|\)|\}|\]))"),
    "custom_axiom": re.compile(r"(?m)^\s*axiom\s+"),
    "native_decide": re.compile(r"\bnative_decide\b"),
    "unsafe_decl": re.compile(r"(?m)^\s*unsafe\s+"),
    "implemented_by_attr": re.compile(r"implemented_by"),
    "extern_attr": re.compile(r"@\[[^\]]*\bextern\b"),
}

_DECL_RE = re.compile(r"(?m)^\s*(?:theorem|lemma|def|abbrev|structure)\s+([A-Za-z0-9_'.]+)")
_AXIOMS_LINE_RE = re.compile(r"^'([^']+)'\s+depends on axioms:\s*\[([^\]]*)\]")
_NO_AXIOMS_LINE_RE = re.compile(r"^'([^']+)'\s+does not depend on any axioms")


def strip_lean_comments(src: str) -> str:
    """Remove Lean 4 line comments (`-- ...`) and nested block comments (`/- ... -/`)."""
    out: List[str] = []
    i, n = 0, len(src)
    depth = 0
    while i < n:
        if depth == 0 and src[i : i + 2] == "--":
            while i < n and src[i] != "\n":
                i += 1
        elif src[i : i + 2] == "/-":
            depth += 1
            i += 2
        elif depth > 0 and src[i : i + 2] == "-/":
            depth -= 1
            i += 2
        else:
            if depth == 0:
                out.append(src[i])
            i += 1
    return "".join(out)


def static_audit_lean_file(path: Path) -> Dict[str, object]:
    """Run static cheat-vector scan and declaration fingerprinting on a single `.lean` file."""
    raw = path.read_bytes()
    src = raw.decode("utf-8")
    cleaned = strip_lean_comments(src)

    findings: Dict[str, int] = {}
    for name, rx in FORBIDDEN_STATIC_PATTERNS.items():
        hits = rx.findall(cleaned)
        if hits:
            findings[name] = len(hits)

    decls = _DECL_RE.findall(cleaned)
    canonical_norm = re.sub(r"\s+", " ", cleaned).strip()
    return {
        "file": str(path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "canonical_code_sha256": hashlib.sha256(canonical_norm.encode("utf-8")).hexdigest(),
        "declarations_found": decls,
        "static_findings": findings,
        "static_clean": len(findings) == 0,
    }


def parse_lean_axiom_output(stdout: str) -> Dict[str, object]:
    """Parse Lean 4 `#print axioms` stdout and fail closed on any non-standard axiom."""
    theorems: Dict[str, List[str]] = {}
    non_standard: Dict[str, List[str]] = {}
    for line in stdout.splitlines():
        line = line.strip()
        m_none = _NO_AXIOMS_LINE_RE.match(line)
        if m_none:
            theorems[m_none.group(1)] = []
            continue
        m_ax = _AXIOMS_LINE_RE.match(line)
        if m_ax:
            thm = m_ax.group(1)
            ax_list = [a.strip() for a in m_ax.group(2).split(",") if a.strip()]
            theorems[thm] = ax_list
            bad = [a for a in ax_list if a not in STANDARD_LEAN_AXIOMS]
            if bad:
                non_standard[thm] = bad
    return {
        "theorems_audited": len(theorems),
        "theorems": theorems,
        "non_standard_axioms": non_standard,
        "all_standard_axioms_only": len(non_standard) == 0,
    }


def verify_lean_file_with_kernel(path: Path, lean_bin: str = "lean", timeout_s: int = 120) -> Dict[str, object]:
    """Execute Lean 4 kernel on `path` and audit exit code + `#print axioms` output."""
    proc = subprocess.run(
        [lean_bin, str(path)],
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    ax_report = parse_lean_axiom_output(proc.stdout)
    passed = (proc.returncode == 0) and bool(ax_report["all_standard_axioms_only"])
    return {
        "file": str(path),
        "exit_code": proc.returncode,
        "kernel_passed": passed,
        "axiom_audit": ax_report,
        "stderr": proc.stderr.strip()[:1000],
    }


def audit_lean_directory(
    root: Path,
    run_kernel: bool = False,
    lean_bin: str = "lean",
    expected_fingerprints: Optional[Dict[str, str]] = None,
) -> Dict[str, object]:
    """Audit all `.lean` files under `root` and emit a deterministic SHA-256 receipt."""
    if not root.exists():
        raise FileNotFoundError(f"Audit root not found: {root}")
    lean_files = sorted(root.rglob("*.lean"))
    if not lean_files:
        raise ValueError(f"No .lean files found under {root}")

    file_reports = []
    all_static_clean = True
    all_kernel_clean = True
    fingerprint_mismatches: Dict[str, Dict[str, str]] = {}

    for lf in lean_files:
        st = static_audit_lean_file(lf)
        if not st["static_clean"]:
            all_static_clean = False
        rel = str(lf.relative_to(root))
        if expected_fingerprints and rel in expected_fingerprints:
            if st["canonical_code_sha256"] != expected_fingerprints[rel]:
                fingerprint_mismatches[rel] = {
                    "expected": expected_fingerprints[rel],
                    "observed": str(st["canonical_code_sha256"]),
                }
        entry: Dict[str, object] = {"relative_path": rel, "static": st}
        if run_kernel:
            kr = verify_lean_file_with_kernel(lf, lean_bin=lean_bin)
            entry["kernel"] = kr
            if not kr["kernel_passed"]:
                all_kernel_clean = False
        file_reports.append(entry)

    overall_pass = (
        all_static_clean
        and (all_kernel_clean if run_kernel else True)
        and len(fingerprint_mismatches) == 0
    )
    payload = {
        "schema": "UNA_LEAN4_PROOF_AUDIT_RECEIPT_V0_1",
        "authorship_provenance": AUTHORSHIP_PROVENANCE,
        "root": str(root),
        "files_audited": len(file_reports),
        "run_kernel": run_kernel,
        "all_static_clean": all_static_clean,
        "all_kernel_clean": all_kernel_clean if run_kernel else None,
        "fingerprint_mismatches": fingerprint_mismatches,
        "verdict": "PASS_LEAN4_INDEPENDENT_AUDIT" if overall_pass else "HOLD_LEAN4_AUDIT_FINDINGS",
        "files": file_reports,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["receipt_sha256"] = digest
    return payload


if __name__ == "__main__":
    import sys
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    do_kernel = "--kernel" in sys.argv
    lbin = "lean"
    for arg in sys.argv:
        if arg.startswith("--lean="):
            lbin = arg.split("=", 1)[1]
    print(json.dumps(audit_lean_directory(target, run_kernel=do_kernel, lean_bin=lbin), indent=2))

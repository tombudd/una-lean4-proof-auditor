"""
UNA Lean 4 Static Lint & Kernel Axiom Auditor — CLI Entrypoint (V0.5)
=====================================================================
Authorship Provenance: EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA

Exit codes:
  0 = PASS_STATIC_SCAN_ONLY or PASS_LEAN4_KERNEL_AUDIT
  1 = HOLD_LEAN4_AUDIT_FINDINGS (cheat vectors, non-standard axioms, or kernel error)
  2 = Usage / target / empty-directory / invalid option error
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from audit_external_lean_repo import audit_and_index_external_repo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="una-lean4-audit",
        description="Static Lean 4 cheat-vector lint and optional Lean 4 kernel #print axioms auditor.",
    )
    parser.add_argument("target", type=Path, help="Path to a .lean file or directory containing .lean files")
    parser.add_argument("--kernel", action="store_true", help="Also execute Lean 4 kernel & audit #print axioms (sandbox untrusted repos!)")
    parser.add_argument("--lake", action="store_true", help="Run kernel via `lake env lean` from nearest lakefile.toml/lakefile.lean")
    parser.add_argument("--lean", default="lean", help="Path to lean binary (default: lean on PATH)")
    parser.add_argument("--lake-bin", default="lake", help="Path to lake binary (default: lake on PATH)")
    parser.add_argument("--timeout", type=int, default=120, help="Per-file Lean kernel timeout in seconds (default: 120)")
    parser.add_argument("--out-receipt", type=Path, default=None, help="Optional path to write JSON SHA-256 receipt")
    parser.add_argument("--summary-only", action="store_true", help="Print compact summary without full declaration index")
    args = parser.parse_args(argv)

    if args.timeout <= 0:
        print("ERROR: --timeout must be a positive integer", file=sys.stderr)
        return 2
    if not args.target.exists():
        print(f"ERROR: target path does not exist: {args.target}", file=sys.stderr)
        return 2
    if args.out_receipt and args.out_receipt.is_symlink():
        print(f"ERROR: refusing to write receipt through symlink: {args.out_receipt}", file=sys.stderr)
        return 2

    try:
        report = audit_and_index_external_repo(
            args.target,
            run_kernel=args.kernel,
            lean_bin=args.lean,
            timeout_s=args.timeout,
            use_lake=args.lake,
            lake_bin=args.lake_bin,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.out_receipt:
        args.out_receipt.parent.mkdir(parents=True, exist_ok=True)
        args.out_receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.summary_only:
        summary = {k: v for k, v in report.items() if k != "declaration_index"}
        print(json.dumps(summary, indent=2))
    else:
        print(json.dumps(report, indent=2))

    return 0 if report["verdict"] in ("PASS_STATIC_SCAN_ONLY", "PASS_LEAN4_KERNEL_AUDIT") else 1


if __name__ == "__main__":
    raise SystemExit(main())

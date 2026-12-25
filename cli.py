"""
UNA Lean 4 Proof Auditor — Production CLI Entrypoint (V0.2)
===========================================================
Exit codes:
  0 = PASS_LEAN4_INDEPENDENT_AUDIT
  1 = HOLD_LEAN4_AUDIT_FINDINGS (cheat vectors, non-standard axioms, or kernel error)
  2 = Usage / path error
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
        description="Independent Lean 4 proof, axiom whitelist, and declaration signature auditor.",
    )
    parser.add_argument("target", type=Path, help="Path to directory containing .lean files")
    parser.add_argument("--kernel", action="store_true", help="Also execute Lean 4 kernel & audit #print axioms")
    parser.add_argument("--lean", default="lean", help="Path to lean binary (default: lean on PATH)")
    parser.add_argument("--out-receipt", type=Path, default=None, help="Optional path to write JSON SHA-256 receipt")
    parser.add_argument("--summary-only", action="store_true", help="Print compact summary without full declaration index")
    args = parser.parse_args(argv)

    if not args.target.exists():
        print(f"ERROR: target path does not exist: {args.target}", file=sys.stderr)
        return 2

    report = audit_and_index_external_repo(args.target, run_kernel=args.kernel, lean_bin=args.lean)
    if args.out_receipt:
        args.out_receipt.parent.mkdir(parents=True, exist_ok=True)
        args.out_receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.summary_only:
        summary = {k: v for k, v in report.items() if k != "declaration_index"}
        print(json.dumps(summary, indent=2))
    else:
        print(json.dumps(report, indent=2))

    return 0 if report["verdict"] == "PASS_LEAN4_INDEPENDENT_AUDIT" else 1


if __name__ == "__main__":
    raise SystemExit(main())

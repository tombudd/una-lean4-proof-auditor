# UNA Independent Lean 4 Proof, Axiom & Definition Auditor

> **Authorship Provenance:** `EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA`

A zero-dependency Python 3 standard-library auditor for independently inspecting any Lean 4 proof repository (including our 6 Clay Millennium labs or external releases like `openai/math` Family 386) on local hardware.

## What It Checks
1. **Static Cheat-Vector Scan (comment-stripped):** Flags `sorry`, `admit`, custom `axiom`, `native_decide`, `unsafe`, `implemented_by`, and `@[extern]`.
2. **Canonical Definition Fingerprints:** Computes normalized SHA-256 hashes of declarations to detect subtle definition drift against pinned specs (e.g., `FormalConjectures`).
3. **Live Lean 4 Kernel & `#print axioms` Audit (`--kernel`):** Runs the Lean 4 kernel directly and fails closed on any axiom outside `{propext, Classical.choice, Quot.sound}` (catching `sorryAx`, `Lean.ofReduceBool`, `Lean.trustCompiler`).
4. **Deterministic SHA-256 Receipt (`UNA_LEAN4_PROOF_AUDIT_RECEIPT_V0_1`).**

## Usage

```bash
# Run unit tests (4/4 passing)
python3 test_lean4_proof_auditor.py

# Production CLI: static audit with summary receipt
python3 cli.py /path/to/lean/repo --summary-only

# Production CLI: static + live Lean 4 kernel audit with JSON receipt output
python3 cli.py /path/to/lean/repo --kernel --lean=/Users/tomstudio/UNA/.toolchains/elan/bin/lean --out audit_receipt.json
```

## GitHub Action (CI Gate)

Drop this into `.github/workflows/lean4-audit.yml` in any Lean 4 repository to fail closed on `sorry`, `admit`, custom axioms, `native_decide`, `unsafe`, or non-standard kernel axioms:

```yaml
name: Lean 4 Proof Audit
on: [push, pull_request]
jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: tombudd/una-lean4-proof-auditor@main
        with:
          target: "."
          summary-only: "true"
```

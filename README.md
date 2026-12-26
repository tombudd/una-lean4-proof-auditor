# UNA Lean 4 Static Lint & Kernel Axiom Auditor (V0.5)

> **Authorship Provenance:** `EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA`

A zero-dependency Python 3 standard-library **static lint** and optional **Lean 4 kernel `#print axioms` auditor** for Lean 4 proof repositories, with portable SHA-256 receipts.

## Scope & Limitations
- **Static mode (default, `PASS_STATIC_SCAN_ONLY`):** Fast text-level lint over comment-stripped, string-aware Lean 4 source (supporting plain, raw `r#"..."#`, prefixed `s!"..."`, and unprefixed `throwError "..."` interpolated strings). Flags `sorry`, `sorryAx`, `stop`, `admit`, `axiom`, `native_decide` / `+native` / `native :=`, `ofReduceBool`, `ofReduceNat`, `trustCompiler`, `unsafe`, `implemented_by`, `extern` (both `@[extern]` and `attribute [extern]`), `debug.skipKernelTC`, `warn.sorry`, `#print` overrides, and metaprogramming escape hatches (`import Lean`, `elab`, `addDecl`, `#eval`). Because Lean 4's syntax is extensible, static scanning catches known escape hatches but **cannot mathematically certify their absence** on arbitrary metaprogrammed files.
- **Kernel mode (`--kernel`, `PASS_LEAN4_KERNEL_AUDIT`):** Invokes `lean` in a scrubbed environment (stripping CI secrets like `GITHUB_TOKEN`) and fails closed on non-zero exit, non-standard axioms, `sorry` warnings, unparsed axiom reports, empty axiom lists, zero audited theorems, OR any declared `theorem`/`lemma` omitted from `#print axioms` output. **Security warning:** Running `lean` executes elaboration code — always run `--kernel` on untrusted repos inside a sandbox.
- **Trusted-statement verification on Lake projects:** For full Lake builds and external statement-equivalence checking, pair this tool with Lean's official [`leanprover/comparator`](https://github.com/leanprover/comparator).

## Usage

```bash
# Run unit & adversarial regression tests (6/6 passing)
python3 test_lean4_proof_auditor.py

# Static lint on a file or directory (returns PASS_STATIC_SCAN_ONLY or HOLD_LEAN4_AUDIT_FINDINGS)
python3 cli.py /path/to/lean/repo --summary-only

# Static lint + live Lean 4 kernel audit with portable SHA-256 JSON receipt
python3 cli.py /path/to/lean/repo --kernel --lean="$(which lean)" --out-receipt audit_receipt.json
```

## GitHub Action (Static Lint Gate)

```yaml
name: Lean 4 Static Lint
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
          run-kernel: "false"
          receipt-path: "lean4_audit_receipt.json"
```

## Attribution & License
- **Architect / Maintainer:** Tom Budd (alongside the local-first **UNA** verification system).
- **External AI Assistance:** Developed with **Google Antigravity** assistance and hardened with **Claude**'s adversarial red-team review and lexer/parser fixes.
- **License:** [MIT License](LICENSE).

# Static Lean 4 Lint Report — `openai/math` Multi-Domain Survey

> **Authorship Provenance:** `EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA`  
> **Tool:** `tombudd/una-lean4-proof-auditor` (`cli.py`, zero-dependency Python 3 stdlib)  
> **Total Audited:** `149,878` `.lean` files · `2,496,998` indexed declarations across 8 `openai/math` domains (`lean/OAI/*`).  
> **Epistemic Note:** This survey ran in **static lint mode** (`PASS_STATIC_SCAN_ONLY`, without `--kernel`), checking comment-stripped source for common static cheat-vector patterns (`sorry`, `admit`, custom `axiom`, `native_decide`, `unsafe`, `implemented_by`, `@[extern]`). Static scanning is a fast hygiene lint and **not** a substitute for sandboxed Lean 4 kernel compilation, Mathlib compatibility checking, or independent human peer review.

| Domain (`lean/OAI/...`) | Historical Static Verdict (v0.1/v0.2) | V0.5 Equivalent | `.lean` Files | Declarations | Static Clean | Receipt SHA-256 (prefix) |
|---|---|---|---:|---:|---|---|
| `NumberTheory` | `HOLD_LEAN4_AUDIT_FINDINGS` | `HOLD_LEAN4_AUDIT_FINDINGS` | 65141 | 680292 | `False` | `18bc4ad2c40961c6...` |
| `AlgebraicGeometry` | `HOLD_LEAN4_AUDIT_FINDINGS` | `HOLD_LEAN4_AUDIT_FINDINGS` | 28454 | 147742 | `False` | `00687a23566ad13f...` |
| `MathematicalPhysics` | `PASS_LEAN4_INDEPENDENT_AUDIT` | `PASS_STATIC_SCAN_ONLY` | 6736 | 323160 | `True` | `fa1366a6bf4186ca...` |
| `Computability` | `HOLD_LEAN4_AUDIT_FINDINGS` | `HOLD_LEAN4_AUDIT_FINDINGS` | 16254 | 186467 | `False` | `aa95773807137a6a...` |
| `Analysis` | `PASS_LEAN4_INDEPENDENT_AUDIT` | `PASS_STATIC_SCAN_ONLY` | 29523 | 1126668 | `True` | `c0f3f4fdb79d761e...` |
| `LieTheory` | `PASS_LEAN4_INDEPENDENT_AUDIT` | `PASS_STATIC_SCAN_ONLY` | 6 | 20 | `True` | `d9bc24e0d8bc0f76...` |
| `Yamabe` | `PASS_LEAN4_INDEPENDENT_AUDIT` | `PASS_STATIC_SCAN_ONLY` | 2081 | 21408 | `True` | `fb150aa68075da10...` |
| `ThreeFlat` | `HOLD_LEAN4_AUDIT_FINDINGS` | `HOLD_LEAN4_AUDIT_FINDINGS` | 1683 | 11241 | `False` | `8f22ae152a499e0e...` |

## Forensic Triage of Initial `HOLD_LEAN4_AUDIT_FINDINGS` (`v0.1` $\to$ `v0.2`)

Forensic inspection of all 40 initially flagged files (`109` total hits across `ThreeFlat`, `Computability`, `AlgebraicGeometry`, and `NumberTheory`) confirmed:
- **0** `sorry` tokens
- **0** custom `axiom` declarations
- **0** `native_decide`, `unsafe`, `implemented_by`, or `@[extern]` occurrences
- **0** real Lean 4 `admit` tactics — every single hit was a benign identifier named `admit` (`NavigationPass.admit`, `local notation "admit"`, `lemma admit`, `admit := admissible`, `admit {p} :`).

`lean4_proof_auditor.py` was hardened to match Lean 4's nullary `admit` tactic context specifically while ignoring benign identifiers (`test_03_admit_tactic_caught_while_benign_identifiers_ignored`), and in V0.3–V0.5 the static verdict was renamed from `PASS_LEAN4_INDEPENDENT_AUDIT` to `PASS_STATIC_SCAN_ONLY` so static scans are never conflated with kernel verification.

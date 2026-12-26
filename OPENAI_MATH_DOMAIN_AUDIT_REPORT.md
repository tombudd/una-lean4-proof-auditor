# Independent Static Lean 4 Audit Report — `openai/math` Multi-Domain Survey

> **Authorship Provenance:** `EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA`  
> **Tool:** `tombudd/una-lean4-proof-auditor` (`cli.py`, zero-dependency Python 3 stdlib)  
> **Total Audited:** `149878` `.lean` files · `2496998` indexed declarations across 8 `openai/math` domains (`lean/OAI/*`).  
> **Epistemic Note:** Static cheat-vector auditing verifies zero `sorry`, `admit`, custom `axiom`, `native_decide`, `unsafe`, `implemented_by`, or `@[extern]` occurrences in comment-stripped source. Full mathematical acceptance still requires Lean 4 kernel compilation + Mathlib compatibility + human peer review.

| Domain (`lean/OAI/...`) | Verdict | `.lean` Files | Declarations | Static Clean | Receipt SHA-256 (prefix) |
|---|---|---:|---:|---|---|
| `NumberTheory` | `HOLD_LEAN4_AUDIT_FINDINGS` | 65141 | 680292 | `False` | `18bc4ad2c40961c6...` |
| `AlgebraicGeometry` | `HOLD_LEAN4_AUDIT_FINDINGS` | 28454 | 147742 | `False` | `00687a23566ad13f...` |
| `MathematicalPhysics` | `PASS_LEAN4_INDEPENDENT_AUDIT` | 6736 | 323160 | `True` | `fa1366a6bf4186ca...` |
| `Computability` | `HOLD_LEAN4_AUDIT_FINDINGS` | 16254 | 186467 | `False` | `aa95773807137a6a...` |
| `Analysis` | `PASS_LEAN4_INDEPENDENT_AUDIT` | 29523 | 1126668 | `True` | `c0f3f4fdb79d761e...` |
| `LieTheory` | `PASS_LEAN4_INDEPENDENT_AUDIT` | 6 | 20 | `True` | `d9bc24e0d8bc0f76...` |
| `Yamabe` | `PASS_LEAN4_INDEPENDENT_AUDIT` | 2081 | 21408 | `True` | `fb150aa68075da10...` |
| `ThreeFlat` | `HOLD_LEAN4_AUDIT_FINDINGS` | 1683 | 11241 | `False` | `8f22ae152a499e0e...` |

## Forensic Triage of Initial `HOLD_LEAN4_AUDIT_FINDINGS` (`v0.1` $\to$ `v0.2`)

Forensic inspection of all 40 initially flagged files (`109` total hits across `ThreeFlat`, `Computability`, `AlgebraicGeometry`, and `NumberTheory`) confirmed:
- **0** `sorry` tokens
- **0** custom `axiom` declarations
- **0** `native_decide`, `unsafe`, `implemented_by`, or `@[extern]` occurrences
- **0** real Lean 4 `admit` tactics — every single hit was a benign identifier named `admit` (`NavigationPass.admit`, `local notation "admit"`, `lemma admit`, `admit := admissible`, `admit {p} :`).

`lean4_proof_auditor.py` was hardened (`v0.2`) to match Lean 4's nullary `admit` tactic context specifically while ignoring benign identifiers, verified by `test_05_admit_tactic_caught_while_benign_identifiers_ignored`.

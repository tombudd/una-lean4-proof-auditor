"""Unit tests for the UNA Independent Lean 4 Proof, Axiom & Definition Auditor."""

import tempfile
import unittest
from pathlib import Path

from lean4_proof_auditor import (
    audit_lean_directory,
    parse_lean_axiom_output,
    static_audit_lean_file,
    strip_lean_comments,
)


class TestLean4ProofAuditor(unittest.TestCase):
    def test_01_comment_stripping_ignores_sorry_in_comments(self):
        src = """
        /- nested /- sorry axiom native_decide -/ comment -/
        -- another sorry in line comment
        theorem ok : 1 + 1 = 2 := by decide
        """
        cleaned = strip_lean_comments(src)
        self.assertNotIn("sorry", cleaned)
        self.assertNotIn("native_decide", cleaned)
        self.assertIn("theorem ok", cleaned)

    def test_02_static_scanner_catches_cheat_vectors(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "cheat.lean"
            bad.write_text(
                "axiom fake_bsd : True\n"
                "theorem t1 : True := by sorry\n"
                "theorem t2 : 1 = 1 := by native_decide\n",
                encoding="utf-8",
            )
            res = static_audit_lean_file(bad)
            self.assertFalse(res["static_clean"])
            self.assertEqual(res["static_findings"]["custom_axiom"], 1)
            self.assertEqual(res["static_findings"]["sorry_token"], 1)
            self.assertEqual(res["static_findings"]["native_decide"], 1)

    def test_03_axiom_parser_flags_sorryax_and_compiler_trust(self):
        good_out = (
            "'A.t1' does not depend on any axioms\n"
            "'A.t2' depends on axioms: [propext, Classical.choice, Quot.sound]\n"
        )
        r_good = parse_lean_axiom_output(good_out)
        self.assertTrue(r_good["all_standard_axioms_only"])
        self.assertEqual(r_good["theorems_audited"], 2)

        bad_out = (
            "'A.t3' depends on axioms: [propext, sorryAx]\n"
            "'A.t4' depends on axioms: [Lean.ofReduceBool, Lean.trustCompiler]\n"
        )
        r_bad = parse_lean_axiom_output(bad_out)
        self.assertFalse(r_bad["all_standard_axioms_only"])
        self.assertIn("A.t3", r_bad["non_standard_axioms"])
        self.assertIn("A.t4", r_bad["non_standard_axioms"])

    def test_04_static_audit_passes_clean_fixture_directory(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "clean_arith.lean").write_text(
                "/- Nested /- sorry axiom native_decide -/ comment -/\n"
                "theorem add_comm_nat (a b : Nat) : a + b = b + a := Nat.add_comm a b\n",
                encoding="utf-8",
            )
            sub = root / "sub"
            sub.mkdir()
            (sub / "clean_logic.lean").write_text(
                "-- Line comment mentioning sorry and unsafe\n"
                "theorem id_eq (n : Nat) : n = n := rfl\n",
                encoding="utf-8",
            )
            rep = audit_lean_directory(root, run_kernel=False)
            self.assertEqual(rep["verdict"], "PASS_LEAN4_INDEPENDENT_AUDIT", f"Failed on fixture: {rep}")
            self.assertTrue(rep["all_static_clean"])
            self.assertEqual(len(rep["receipt_sha256"]), 64)

    def test_05_admit_tactic_caught_while_benign_identifiers_ignored(self):
        with tempfile.TemporaryDirectory() as td:
            benign = Path(td) / "benign_admit.lean"
            benign.write_text(
                'local notation "admit" => True\n'
                "structure S where\n"
                "  admit : Nat\n"
                "def s : S := { admit := 1 }\n"
                "lemma admit (n : Nat) : n = n := rfl\n"
                "def useDot := s.admit\n",
                encoding="utf-8",
            )
            r_benign = static_audit_lean_file(benign)
            self.assertTrue(r_benign["static_clean"], f"False positive on benign identifiers: {r_benign}")

            cheat = Path(td) / "cheat_admit.lean"
            cheat.write_text(
                "theorem t1 : False := by admit\n"
                "theorem t2 : False := by\n"
                "  admit\n"
                "theorem t3 : True → False := by\n"
                "  intro h; admit\n",
                encoding="utf-8",
            )
            r_cheat = static_audit_lean_file(cheat)
            self.assertFalse(r_cheat["static_clean"])
            self.assertEqual(r_cheat["static_findings"]["admit_token"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)

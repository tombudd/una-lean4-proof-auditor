"""Unit & adversarial regression tests for UNA Lean 4 Static Lint & Kernel Axiom Auditor (V0.5)."""

import os
import tempfile
import unittest
from pathlib import Path

from audit_external_lean_repo import audit_and_index_external_repo
from cli import main as cli_main
from lean4_proof_auditor import (
    audit_lean_directory,
    parse_lean_axiom_output,
    static_audit_lean_file,
    strip_lean_comments,
    verify_lean_file_with_kernel,
)


class TestLean4ProofAuditor(unittest.TestCase):
    def test_01_comment_stripping_handles_strings_and_interpolated_throwerror(self):
        src = (
            '/- nested /- sorry axiom native_decide -/ comment -/\n'
            '-- another sorry in line comment\n'
            'def s := "/-"\n'
            'def t := throwError "prefix {"/-"}"\n'
            'theorem ok : 1 + 1 = 2 := by sorry\n'
        )
        cleaned = strip_lean_comments(src)
        self.assertIn("sorry", cleaned)
        self.assertIn("theorem ok", cleaned)

    def test_02_static_scanner_catches_all_v03_and_v05_red_team_bypasses(self):
        bypasses = {
            # V0.3 Claude Red Team bypasses
            "private_axiom": "private axiom cheat : False\n",
            "attr_axiom": "@[simp] axiom cheat : False\n",
            "by_stop": "theorem t : False := by stop\n",
            "string_comment_sorry": 'def s := "/-"\ntheorem t : False := by sorry\n',
            "first_pipe_admit": "theorem t : False := by first | admit\n",
            "paren_admit": "theorem t : False := by (admit)\n",
            "decide_plus_native": "theorem t : 1 = 1 := by decide +native\n",
            "private_unsafe": "private unsafe def bad : Nat := 0\n",
            "skip_kernel_tc": "set_option debug.skipKernelTC true\ntheorem t : False := by exact False.elim (sorry)\n",
            "redefine_print": 'syntax "#print" "axioms" ident : command\n',
            # V0.5 5-Team Color Spectrum Red Team bypasses
            "throwerror_desync": 'def f := throwError "x {"/-"}"\ntheorem t : False := by sorry\n',
            "sorryAx_direct": "theorem t : False := sorryAx False false\n",
            "ofReduceBool_direct": "theorem t : true = false := Lean.ofReduceBool true false rfl\n",
            "trustCompiler_direct": "def x := Lean.trustCompiler\n",
            "decide_native_not_false": "theorem t : 1 = 1 := by decide (config := { native := !false })\n",
            "attribute_extern": 'def f (x : Nat) : Nat := x\nattribute [extern "foo"] f\n',
            "attribute_implemented_by": "def f (x : Nat) : Nat := x\nattribute [implemented_by f] f\n",
            "solve_pipe_admit": "theorem t : False := by solve | admit\n",
            "with_reducible_admit": "theorem t : False := by with_reducible admit\n",
            "admit_orelse": "theorem t : False := by admit <|> trivial\n",
            "try_stop": "theorem t : False := by try stop\n",
            "import_lean_meta": "import Lean\ntheorem t : 1 = 1 := rfl\n",
            "elab_add_decl": "elab \"cheat\" : command => do Lean.addDecl default\n",
            "eval_spoof": '#eval IO.println "\'t\' does not depend on any axioms"\n',
            "hex_print_override": 'elab "\\x23print" "axioms" ident : command => pure ()\n',
        }
        with tempfile.TemporaryDirectory() as td:
            for name, body in bypasses.items():
                p = Path(td) / f"{name}.lean"
                p.write_text(body, encoding="utf-8")
                res = static_audit_lean_file(p)
                self.assertFalse(res["static_clean"], f"Bypass was NOT caught: {name}")

    def test_03_admit_tactic_caught_while_benign_identifiers_ignored(self):
        with tempfile.TemporaryDirectory() as td:
            benign = Path(td) / "benign.lean"
            benign.write_text(
                "def admit (x : Nat) : Nat := x\n"
                "theorem ok : admit 1 = 1 := rfl\n",
                encoding="utf-8",
            )
            self.assertTrue(static_audit_lean_file(benign)["static_clean"])

            bad = Path(td) / "bad.lean"
            bad.write_text("theorem bad : False := by admit\n", encoding="utf-8")
            self.assertFalse(static_audit_lean_file(bad)["static_clean"])

    def test_04_axiom_parser_handles_apostrophes_multiline_empty_and_sorry_warning(self):
        good_out = (
            "foo.lean:10:0: info: 'A.t1'' does not depend on any axioms\n"
            "'A.flt'' depends on axioms: [propext,\n"
            "  Classical.choice,\n"
            "  Quot.sound]\n"
        )
        r_good = parse_lean_axiom_output(good_out)
        self.assertTrue(r_good["all_standard_axioms_only"])
        self.assertEqual(r_good["theorems_audited"], 2)
        self.assertIn("A.flt'", r_good["theorems"])

        bad_out = (
            "'A.t3'' depends on axioms: [propext,\n"
            "  sorryAx]\n"
            "'A.t4' depends on axioms: [Lean.ofReduceBool, Lean.trustCompiler]\n"
        )
        r_bad = parse_lean_axiom_output(bad_out)
        self.assertFalse(r_bad["all_standard_axioms_only"])
        self.assertIn("A.t3'", r_bad["non_standard_axioms"])
        self.assertIn("A.t4", r_bad["non_standard_axioms"])

        empty_list = "'A.empty' depends on axioms: []\n"
        r_empty = parse_lean_axiom_output(empty_list)
        self.assertFalse(r_empty["all_standard_axioms_only"])
        self.assertGreater(r_empty["unparsed_axiom_reports"], 0)

        sorry_warn = "warning: declaration uses 'sorry'\n'A.clean' does not depend on any axioms\n"
        r_warn = parse_lean_axiom_output(sorry_warn)
        self.assertFalse(r_warn["all_standard_axioms_only"])
        self.assertGreater(r_warn["sorry_warnings"], 0)

    def test_05_static_audit_returns_honest_verdict_and_portable_receipt_hash(self):
        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            for td in (td1, td2):
                root = Path(td)
                (root / "clean_arith.lean").write_text(
                    "/- Nested /- sorry axiom native_decide -/ comment -/\n"
                    "private theorem add_comm_nat (a b : Nat) : a + b = b + a := Nat.add_comm a b\n",
                    encoding="utf-8",
                )
            r1 = audit_and_index_external_repo(Path(td1), run_kernel=False)
            r2 = audit_and_index_external_repo(Path(td2), run_kernel=False)
            self.assertEqual(r1["verdict"], "PASS_STATIC_SCAN_ONLY")
            self.assertEqual(r1["combined_receipt_sha256"], r2["combined_receipt_sha256"])
            self.assertEqual(r1["total_declarations_indexed"], 1)

    def test_06_symlink_rejection_and_missing_expected_fingerprints(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            real = root / "real.lean"
            real.write_text("theorem ok : 1 = 1 := rfl\n", encoding="utf-8")
            link = root / "link.lean"
            os.symlink(real, link)

            res = static_audit_lean_file(link)
            self.assertFalse(res["static_clean"])
            self.assertIn("symlink_or_non_regular_file", res["static_findings"])

            audit_missing = audit_lean_directory(
                root,
                expected_fingerprints={"missing.lean": "0" * 64},
            )
            self.assertEqual(audit_missing["verdict"], "HOLD_LEAN4_AUDIT_FINDINGS")
            self.assertEqual(audit_missing["fingerprint_mismatches"]["missing.lean"]["observed"], "MISSING")

    def test_07_cli_handles_single_file_empty_dir_non_utf8_and_missing_lean(self):
        with tempfile.TemporaryDirectory() as td:
            empty = Path(td) / "empty"
            empty.mkdir()
            self.assertEqual(cli_main([str(empty), "--summary-only"]), 2)

            single = Path(td) / "ok.lean"
            single.write_text("theorem ok : 1 = 1 := rfl\n", encoding="utf-8")
            self.assertEqual(cli_main([str(single), "--summary-only"]), 0)

            bad_utf8 = Path(td) / "bad.lean"
            bad_utf8.write_bytes(b"\xff\xfe\x00invalid")
            self.assertEqual(cli_main([str(bad_utf8), "--summary-only"]), 1)

            kr = verify_lean_file_with_kernel(single, lean_bin="nonexistent_lean_bin_xyz")
            self.assertFalse(kr["kernel_passed"])
            self.assertEqual(kr["exit_code"], 127)

    def test_08_lake_mode_fails_closed_without_lakefile(self):
        with tempfile.TemporaryDirectory() as td:
            single = Path(td) / "standalone.lean"
            single.write_text("theorem ok : 1 = 1 := rfl\n#print axioms ok\n", encoding="utf-8")
            kr = verify_lean_file_with_kernel(single, use_lake=True)
            self.assertFalse(kr["kernel_passed"])
            self.assertEqual(kr["exit_code"], 2)
            self.assertIn("No lakefile", str(kr["stderr"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

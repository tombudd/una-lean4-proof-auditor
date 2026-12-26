"""
UNA Lean 4 Static Lint & Kernel Axiom Auditor (V0.5)
====================================================
Authorship Provenance: EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA
Architected by Tom Budd alongside UNA; developed with Google Antigravity assistance
and hardened with Claude's adversarial lexer/parser review and 5-team Color Spectrum audit.

Honest Scope & Limitations:
- Static mode (`run_kernel=False`) is a **static lint** (`PASS_STATIC_SCAN_ONLY`):
  catches known cheat vectors and metaprogramming escape hatches (`sorry`, `sorryAx`,
  `stop`, `admit`, `axiom`, `native_decide`/`+native`/`native :=`, `ofReduceBool`,
  `ofReduceNat`, `trustCompiler`, `unsafe`, `implemented_by`, `extern`, `skipKernelTC`,
  `warn.sorry`, `#print` overrides, `import Lean`, `elab`, `addDecl`, `#eval`), but
  text scanning cannot mathematically certify absence on arbitrary syntax extensions.
- Kernel mode (`run_kernel=True`) invokes `lean` in a scrubbed environment (stripping
  secrets like `GITHUB_TOKEN`) and fails closed on non-zero exit, non-standard axioms,
  `sorry` warnings, unparsed axiom reports, zero audited theorems, OR any declared
  `theorem`/`lemma` omitted from `#print axioms` output.
  **Security warning:** Running `lean` executes elaboration code — always run `--kernel`
  on untrusted repositories inside a sandbox.
- For full trusted-statement verification on Lake projects, pair with Lean's official
  `leanprover/comparator`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

AUTHORSHIP_PROVENANCE = "EXTERNALLY_ASSISTED_RESEARCH_PROTOTYPE_NOT_NATIVE_UNA"
STANDARD_LEAN_AXIOMS: Set[str] = {"propext", "Classical.choice", "Quot.sound"}
MAX_FILE_BYTES = 32 * 1024 * 1024  # 32 MiB safety cap

_WORD_START = r"(?<![\w.'«])"
_WORD_END = r"(?![\w'!?»])"
_TACTIC_COMBINATORS = r"try|repeat'?|all_goals|any_goals|focus|first|solve|with_reducible(?:_and_instances)?|then|else"

FORBIDDEN_STATIC_PATTERNS = {
    "sorry_token": re.compile(r"\bsorry\b|\bsorryAx\b"),
    "compiler_trust_axiom": re.compile(r"\bofReduceBool\b|\bofReduceNat\b|\btrustCompiler\b"),
    "admit_token": re.compile(
        rf"{_WORD_START}by[ \t]+admit{_WORD_END}"
        r"|(?m:^[ \t]*|;|<;>|<\|\>|=>|·|\(|\{|" + rf"{_WORD_START}(?:{_TACTIC_COMBINATORS})[ \t]+)"
        r"[ \t]*admit(?=[ \t]*(?m:$|;|<;>|<\|\>|\)|\}|\]|⟩))"
        rf"|{_WORD_START}(?:first|solve){_WORD_END}"
        r"[^\n]{0,256}(?:\n[ \t]*[^\n]{0,256}){0,8}?"
        r"\|[ \t]*admit(?=[ \t]*(?m:$|;|<;>|<\|\>|\||\)|\}|\]|⟩))"
    ),
    "stop_tactic": re.compile(
        rf"(?:{_WORD_START}by[ \t]+|;|<;>|<\|\>|·|{_WORD_START}(?:{_TACTIC_COMBINATORS})[ \t]+)[ \t]*stop{_WORD_END}(?![ \t]*:)"
        r"|(?m:^[ \t]*|=>|\()[ \t]*stop(?=[ \t]*(?m:$|;|<;>|<\|\>|\)))"
    ),
    "custom_axiom": re.compile(rf"{_WORD_START}axiom{_WORD_END}"),
    "native_decide": re.compile(
        rf"\bnative_decide\b|\+native(?![\w.'])|{_WORD_START}native[ \t]*:="
    ),
    "unsafe_decl": re.compile(rf"{_WORD_START}unsafe{_WORD_END}"),
    "implemented_by_attr": re.compile(r"\bimplemented_by\b"),
    "extern_attr": re.compile(r"(?:@\[|attribute[ \t]*\[)[^\]]*\bextern\b"),
    "skip_kernel_tc": re.compile(r"\bskipKernelTC\b"),
    "sorry_warning_disabled": re.compile(r"\bwarn\.sorry\b"),
    "print_axioms_override": re.compile(
        r"`\([ \t]*(?:command[ \t]*\|)?[ \t]*#print\b|\"(?:#|\\x23)print\b|\b(?:elabP|p)rintAxioms\b"
    ),
    "metaprogramming_escape": re.compile(
        r"^[ \t]*import[ \t]+Lean\b"
        r"|\baddDecl\b"
        r"|^[ \t]*(?:@\[[^\]]*\][ \t]*)*(?:(?:private|protected|local|scoped)[ \t]+)*elab\b"
        r"|^[ \t]*#eval\b",
        re.MULTILINE,
    ),
}

_IDENT_PART = r"(?:«[^»]+»|[^\W\d][\w'!?]*)"
_FULL_IDENT = rf"({_IDENT_PART}(?:\.{_IDENT_PART})*)"
_DECL_HEADER_RE = re.compile(
    r"(?m)^[ \t]*(?:@\[[^\]]*\][ \t]*)*(?:(?:private|protected|noncomputable|partial|unsafe|local|scoped)[ \t]+)*"
    rf"(theorem|lemma|def|abbrev|structure|class|inductive|instance|axiom)[ \t]+{_FULL_IDENT}[ \t]*([^\n]*)"
)

_DIAG_PREFIX = r"(?:[^\n:]+:\d+:\d+:[ \t]*info:[ \t]*)?"
_AXIOMS_RE = re.compile(rf"(?m)^{_DIAG_PREFIX}[ \t]*'([^\n]+?)'[ \t]+depends on axioms:[ \t]*\[([^\]]*)\][ \t]*$")
_AXIOMS_REPORT_RE = re.compile(r"depends on axioms:")
_NO_AXIOMS_RE = re.compile(rf"(?m)^{_DIAG_PREFIX}[ \t]*'([^\n]+?)'[ \t]+does not depend on any axioms[ \t]*$")
_SORRY_WARNING_RE = re.compile(r"declaration uses [`']?sorry")

_LEAN_TOKEN_RE = re.compile(
    r"""(?P<line>--[^\n]*)
      | (?P<block>/-)
      | (?P<raw>r(?P<hashes>\#*)"[\s\S]*?"(?P=hashes))
      | (?P<quoted>«[^»]*»)
      | (?P<interp>\w[\w'!?]*!")
      | (?P<unprefixed_interp>\b(?:throwError|throwErrorAt|logInfo|logError|logWarning|logInfoAt|logErrorAt|logWarningAt)[ \t]+")
      | (?P<ident>\w[\w'!?]*)
      | (?P<char>'(?:\\[^\n][^'\n]*|[^\\'])')
      | (?P<string>"(?:\\[\s\S]|[^"\\])*")
      | (?P<open>\{)
      | (?P<close>\})""",
    re.VERBOSE,
)
_BLOCK_DELIM_RE = re.compile(r"/-|-/")
_INTERP_TEXT_RE = re.compile(r'(?:\\[\s\S]|[^"\\{])*["{]')


def _skip_block_comment(src: str, i: int) -> int:
    depth = 1
    while depth:
        m = _BLOCK_DELIM_RE.search(src, i)
        if m is None:
            return len(src)
        depth += 1 if m.group() == "/-" else -1
        i = m.end()
    return i


def strip_lean_comments(src: str) -> str:
    """Remove Lean 4 comments, respecting plain, raw (`r#\"...\"#`), prefixed interpolated
    (`s!\"..{code}..\"`), and unprefixed message-data interpolated (`throwError \"..{code}..\"`) strings."""
    out: List[str] = []
    i = 0
    brace_depth = 0
    enclosing: List[int] = []

    def copy_interpolated_text(pos: int) -> int:
        nonlocal brace_depth
        m = _INTERP_TEXT_RE.match(src, pos)
        end = m.end() if m else len(src)
        out.append(src[pos:end])
        if m and src[end - 1] == "{":
            enclosing.append(brace_depth)
            brace_depth = 0
        return end

    while True:
        m = _LEAN_TOKEN_RE.search(src, i)
        if m is None:
            out.append(src[i:])
            return "".join(out)
        out.append(src[i : m.start()])
        i = m.end()
        kind = m.lastgroup
        if kind == "line":
            continue
        if kind == "block":
            i = _skip_block_comment(src, i)
            out.append(" ")
            continue
        out.append(m.group())
        if kind in ("interp", "unprefixed_interp"):
            i = copy_interpolated_text(i)
        elif kind == "open":
            brace_depth += 1
        elif kind == "close":
            if brace_depth == 0 and enclosing:
                brace_depth = enclosing.pop()
                i = copy_interpolated_text(i)
            else:
                brace_depth = max(0, brace_depth - 1)


def _extract_headers_from_cleaned(cleaned: str) -> Tuple[List[Dict[str, str]], List[str]]:
    headers: List[Dict[str, str]] = []
    theorem_names: List[str] = []
    for m in _DECL_HEADER_RE.finditer(cleaned):
        kind, name, sig = m.group(1), m.group(2), m.group(3)
        headers.append({
            "kind": kind,
            "name": name,
            "signature_line": re.sub(r"\s+", " ", sig).strip()[:160],
        })
        if kind in ("theorem", "lemma"):
            theorem_names.append(name)
    return headers, theorem_names


def static_audit_lean_file(path: Path, rel_label: Optional[str] = None) -> Dict[str, object]:
    """Run static cheat-vector scan and declaration extraction on a single `.lean` file."""
    label = rel_label or path.name
    if path.is_symlink():
        return {
            "file": label,
            "sha256": "",
            "canonical_code_sha256": "",
            "declarations_found": [],
            "declaration_headers": [],
            "theorem_names": [],
            "static_findings": {"symlink_or_non_regular_file": 1},
            "static_clean": False,
        }
    try:
        st_info = path.lstat()
        if not stat.S_ISREG(st_info.st_mode) or st_info.st_size > MAX_FILE_BYTES:
            return {
                "file": label,
                "sha256": "",
                "canonical_code_sha256": "",
                "declarations_found": [],
                "declaration_headers": [],
                "theorem_names": [],
                "static_findings": {"symlink_or_non_regular_file": 1},
                "static_clean": False,
            }
        raw = path.read_bytes()
    except OSError:
        return {
            "file": label,
            "sha256": "",
            "canonical_code_sha256": "",
            "declarations_found": [],
            "declaration_headers": [],
            "theorem_names": [],
            "static_findings": {"unreadable_file": 1},
            "static_clean": False,
        }

    try:
        src = raw.decode("utf-8")
    except UnicodeDecodeError:
        return {
            "file": label,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "canonical_code_sha256": "",
            "declarations_found": [],
            "declaration_headers": [],
            "theorem_names": [],
            "static_findings": {"non_utf8_file": 1},
            "static_clean": False,
        }

    cleaned = strip_lean_comments(src)

    findings: Dict[str, int] = {}
    for name, rx in FORBIDDEN_STATIC_PATTERNS.items():
        hits = rx.findall(cleaned)
        if hits:
            findings[name] = len(hits)

    headers, theorem_names = _extract_headers_from_cleaned(cleaned)
    decls = [h["name"] for h in headers]
    canonical_norm = re.sub(r"\s+", " ", cleaned).strip()
    return {
        "file": label,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "canonical_code_sha256": hashlib.sha256(canonical_norm.encode("utf-8")).hexdigest(),
        "declarations_found": decls,
        "declaration_headers": headers,
        "theorem_names": theorem_names,
        "static_findings": findings,
        "static_clean": len(findings) == 0,
    }


def parse_lean_axiom_output(stdout: str) -> Dict[str, object]:
    """Parse Lean 4 stdout, failing closed on non-standard axioms, `sorry` warnings,
    empty axiom brackets, and any `#print axioms` report that cannot be read."""
    theorems: Dict[str, List[str]] = {}
    non_standard: Dict[str, List[str]] = {}

    for m in _NO_AXIOMS_RE.finditer(stdout):
        theorems.setdefault(m.group(1), [])

    reports = list(_AXIOMS_RE.finditer(stdout))
    empty_bracket_reports = 0
    for m in reports:
        thm = m.group(1)
        ax_list = [a.strip() for a in m.group(2).split(",") if a.strip()]
        if not ax_list:
            empty_bracket_reports += 1
            continue
        existing = theorems.setdefault(thm, [])
        for a in ax_list:
            if a not in existing:
                existing.append(a)
        bad = [a for a in ax_list if a not in STANDARD_LEAN_AXIOMS]
        if bad:
            bad_existing = non_standard.setdefault(thm, [])
            for b in bad:
                if b not in bad_existing:
                    bad_existing.append(b)

    unparsed = (len(_AXIOMS_REPORT_RE.findall(stdout)) - len(reports)) + empty_bracket_reports
    sorry_warnings = len(_SORRY_WARNING_RE.findall(stdout))
    return {
        "theorems_audited": len(theorems),
        "theorems": theorems,
        "non_standard_axioms": non_standard,
        "unparsed_axiom_reports": unparsed,
        "sorry_warnings": sorry_warnings,
        "all_standard_axioms_only": (not non_standard) and unparsed == 0 and sorry_warnings == 0,
    }


def _scrubbed_lean_env(offline_lake: bool = False) -> Dict[str, str]:
    """Build a minimal environment for `lean`/`lake` so CI secrets (e.g., GITHUB_TOKEN) are never exposed."""
    allowed = ("PATH", "HOME", "USER", "TMPDIR", "ELAN_HOME", "LEAN_PATH", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    if offline_lake:
        env["LAKE_NO_NETWORK"] = "1"
    return env


def _find_lake_root(path: Path) -> Optional[Path]:
    """Locate the nearest ancestor directory containing lakefile.toml or lakefile.lean."""
    cur = path.resolve()
    if cur.is_file():
        cur = cur.parent
    for parent in [cur, *cur.parents]:
        if (parent / "lakefile.toml").is_file() or (parent / "lakefile.lean").is_file():
            return parent
    return None


def verify_lean_file_with_kernel(
    path: Path,
    lean_bin: str = "lean",
    timeout_s: int = 120,
    rel_label: Optional[str] = None,
    require_printed_axioms: bool = True,
    declared_theorems: Optional[List[str]] = None,
    use_lake: bool = False,
    lake_bin: str = "lake",
) -> Dict[str, object]:
    """Execute Lean 4 kernel (optionally via `lake env lean`) on `path` in a scrubbed env and
    verify exit code, `sorry` warnings, and full theorem coverage in `#print axioms`."""
    label = rel_label or path.name
    cmd = [lean_bin, str(path.resolve())]
    run_cwd: Optional[str] = None
    if use_lake:
        lake_root = _find_lake_root(path)
        if lake_root is None:
            return {
                "file": label,
                "exit_code": 2,
                "kernel_passed": False,
                "axiom_audit": {
                    "theorems_audited": 0,
                    "theorems": {},
                    "non_standard_axioms": {},
                    "unparsed_axiom_reports": 0,
                    "sorry_warnings": 0,
                    "all_standard_axioms_only": False,
                },
                "missing_print_axioms": True,
                "unaudited_theorems": list(declared_theorems or []),
                "stderr": "No lakefile.toml or lakefile.lean found for --lake mode",
                "stdout_excerpt": "",
            }
        cmd = [lake_bin, "env", lean_bin, str(path.resolve())]
        run_cwd = str(lake_root)
    try:
        proc = subprocess.run(
            cmd,
            cwd=run_cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
            env=_scrubbed_lean_env(offline_lake=use_lake),
        )
    except FileNotFoundError:
        return {
            "file": label,
            "exit_code": 127,
            "kernel_passed": False,
            "axiom_audit": {
                "theorems_audited": 0,
                "theorems": {},
                "non_standard_axioms": {},
                "unparsed_axiom_reports": 0,
                "sorry_warnings": 0,
                "all_standard_axioms_only": False,
            },
            "missing_print_axioms": True,
            "unaudited_theorems": list(declared_theorems or []),
            "stderr": f"Lean binary not found: {lean_bin}",
            "stdout_excerpt": "",
        }
    except subprocess.TimeoutExpired:
        return {
            "file": label,
            "exit_code": 124,
            "kernel_passed": False,
            "axiom_audit": {
                "theorems_audited": 0,
                "theorems": {},
                "non_standard_axioms": {},
                "unparsed_axiom_reports": 0,
                "sorry_warnings": 0,
                "all_standard_axioms_only": False,
            },
            "missing_print_axioms": True,
            "unaudited_theorems": list(declared_theorems or []),
            "stderr": f"Lean kernel timed out after {timeout_s}s",
            "stdout_excerpt": "",
        }
    except OSError as exc:
        return {
            "file": label,
            "exit_code": 126,
            "kernel_passed": False,
            "axiom_audit": {
                "theorems_audited": 0,
                "theorems": {},
                "non_standard_axioms": {},
                "unparsed_axiom_reports": 0,
                "sorry_warnings": 0,
                "all_standard_axioms_only": False,
            },
            "missing_print_axioms": True,
            "unaudited_theorems": list(declared_theorems or []),
            "stderr": str(exc)[:1000],
            "stdout_excerpt": "",
        }

    ax_report = parse_lean_axiom_output(proc.stdout)
    stderr_sorry = len(_SORRY_WARNING_RE.findall(proc.stderr))
    if stderr_sorry > 0:
        ax_report["sorry_warnings"] = int(ax_report["sorry_warnings"]) + stderr_sorry
        ax_report["all_standard_axioms_only"] = False

    # Check that every declared theorem/lemma in the file was audited by `#print axioms`
    audited_names = set(ax_report["theorems"].keys())
    unaudited: List[str] = []
    if declared_theorems:
        for tname in declared_theorems:
            # Match either exact name or namespace-qualified suffix `.tname`
            if tname not in audited_names and not any(a.endswith("." + tname) for a in audited_names):
                unaudited.append(tname)

    has_axioms_checked = (not require_printed_axioms) or (int(ax_report["theorems_audited"]) > 0)
    passed = (
        proc.returncode == 0
        and bool(ax_report["all_standard_axioms_only"])
        and has_axioms_checked
        and len(unaudited) == 0
    )
    return {
        "file": label,
        "exit_code": proc.returncode,
        "kernel_passed": passed,
        "axiom_audit": ax_report,
        "missing_print_axioms": require_printed_axioms and int(ax_report["theorems_audited"]) == 0,
        "unaudited_theorems": unaudited,
        "stderr": proc.stderr.strip()[:1000],
        "stdout_excerpt": proc.stdout.strip()[:1000] if proc.returncode != 0 else "",
    }


def audit_lean_directory(
    root: Path,
    run_kernel: bool = False,
    lean_bin: str = "lean",
    expected_fingerprints: Optional[Dict[str, str]] = None,
    timeout_s: int = 120,
    use_lake: bool = False,
    lake_bin: str = "lake",
) -> Dict[str, object]:
    """Audit all `.lean` files under `root` (or a single `.lean` file) and emit a portable SHA-256 receipt."""
    if not root.exists():
        raise FileNotFoundError(f"Audit root not found: {root}")

    if root.is_file():
        lean_files = [root]
        base_dir = root.parent
    else:
        lean_files = [p for p in sorted(root.rglob("*.lean")) if ".lake" not in p.parts]
        base_dir = root

    if not lean_files:
        raise ValueError(f"No .lean files found under {root}")

    file_reports = []
    all_static_clean = True
    all_kernel_clean = True
    fingerprint_mismatches: Dict[str, Dict[str, str]] = {}
    seen_rels: Set[str] = set()

    for lf in lean_files:
        rel = str(lf.relative_to(base_dir))
        seen_rels.add(rel)
        st = static_audit_lean_file(lf, rel_label=rel)
        if not st["static_clean"]:
            all_static_clean = False
        if expected_fingerprints and rel in expected_fingerprints:
            if st["canonical_code_sha256"] != expected_fingerprints[rel]:
                fingerprint_mismatches[rel] = {
                    "expected": expected_fingerprints[rel],
                    "observed": str(st["canonical_code_sha256"]),
                }
        entry: Dict[str, object] = {"relative_path": rel, "static": st}
        if run_kernel:
            kr = verify_lean_file_with_kernel(
                lf,
                lean_bin=lean_bin,
                timeout_s=timeout_s,
                rel_label=rel,
                declared_theorems=st.get("theorem_names", []),
                use_lake=use_lake,
                lake_bin=lake_bin,
            )
            entry["kernel"] = kr
            if not kr["kernel_passed"]:
                all_kernel_clean = False
        file_reports.append(entry)

    if expected_fingerprints:
        for exp_rel, exp_hash in expected_fingerprints.items():
            if exp_rel not in seen_rels:
                fingerprint_mismatches[exp_rel] = {"expected": exp_hash, "observed": "MISSING"}

    overall_pass = (
        all_static_clean
        and (all_kernel_clean if run_kernel else True)
        and len(fingerprint_mismatches) == 0
    )
    if overall_pass:
        verdict = "PASS_LEAN4_KERNEL_AUDIT" if run_kernel else "PASS_STATIC_SCAN_ONLY"
    else:
        verdict = "HOLD_LEAN4_AUDIT_FINDINGS"

    # Strip internal helper keys from hashed file entries to keep receipts clean & portable
    hashed_files = []
    for entry in file_reports:
        st_clean = {k: v for k, v in entry["static"].items() if k not in ("declaration_headers", "theorem_names")}
        h_entry: Dict[str, object] = {"relative_path": entry["relative_path"], "static": st_clean}
        if "kernel" in entry:
            h_entry["kernel"] = entry["kernel"]
        hashed_files.append(h_entry)

    payload = {
        "schema": "UNA_LEAN4_PROOF_AUDIT_RECEIPT_V0_6",
        "authorship_provenance": AUTHORSHIP_PROVENANCE,
        "files_audited": len(hashed_files),
        "run_kernel": run_kernel,
        "use_lake": use_lake,
        "all_static_clean": all_static_clean,
        "all_kernel_clean": all_kernel_clean if run_kernel else None,
        "fingerprint_mismatches": fingerprint_mismatches,
        "verdict": verdict,
        "files": hashed_files,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["receipt_sha256"] = digest
    payload["_full_file_reports"] = file_reports
    return payload


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="UNA Lean 4 Static Lint & Kernel Axiom Auditor (V0.5)")
    p.add_argument("target", nargs="?", default=".", type=Path)
    p.add_argument("--kernel", action="store_true")
    p.add_argument("--lean", default="lean")
    p.add_argument("--timeout", type=int, default=120)
    a = p.parse_args()
    rep = audit_lean_directory(a.target, run_kernel=a.kernel, lean_bin=a.lean, timeout_s=max(1, a.timeout))
    rep.pop("_full_file_reports", None)
    print(json.dumps(rep, indent=2))

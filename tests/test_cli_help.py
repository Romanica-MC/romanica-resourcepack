#!/usr/bin/env python3
"""--help/-h and bad-argument tests for every entry point in scripts/.

Issue #238: each entry point documents itself in its module docstring (or
header comment), but --help was treated as a file path or an argument count,
so the tools exited 1 (validate_packs.py even walked the tree first, and
release_manifest.py printed a raw WinError for a nonexistent path).

The target behaviour: --help/-h prints that script's own usage text (its
docstring/header usage line - no second copy to drift) to stdout and exits 0;
a bad-argument invocation still exits non-zero with usage on stderr. For
validate_packs.py, --help must never start a scan. local-check.sh prints its
header usage line to stdout and exits 0.

Run: python -m unittest tests.test_cli_help -v
"""
import ast
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

PYTHON_SCRIPTS = ["build_pack.py", "validate_packs.py", "fix_effects_pack.py",
                  "release_manifest.py"]


def find_bash():
    # Windows: System32's WSL bash stub answers before Git Bash on PATH
    # (the same workaround tests/test_local_check.py uses).
    if os.name == "nt":
        program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        for candidate in (program_files / "Git" / "bin" / "bash.exe",
                          program_files / "Git" / "usr" / "bin" / "bash.exe"):
            if candidate.exists():
                return str(candidate)
    return shutil.which("bash")


BASH = find_bash()


def run_script(script, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True, text=True, cwd=str(ROOT))


def run_local_check(*args):
    return subprocess.run(
        [BASH, str(SCRIPTS / "local-check.sh"), *args],
        capture_output=True, text=True, cwd=str(ROOT))


@unittest.skipUnless(BASH, "bash not available")
class LocalCheckHelpTests(unittest.TestCase):
    """--help/-h prints the header usage to stdout and exits 0."""

    def test_local_check_help(self):
        result = run_local_check("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scripts/local-check.sh [--with-tests]", result.stdout)

    def test_local_check_h(self):
        result = run_local_check("-h")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scripts/local-check.sh [--with-tests]", result.stdout)


class HelpExitZeroTests(unittest.TestCase):
    """--help/-h prints usage to stdout and exits 0 on every entry point."""

    def test_python_scripts_help(self):
        for script in PYTHON_SCRIPTS:
            for flag in ("--help", "-h"):
                with self.subTest(script=script, flag=flag):
                    result = run_script(script, flag)
                    self.assertEqual(result.returncode, 0,
                                     f"{script} {flag}: {result.stderr}")
                    self.assertTrue(result.stdout.strip(),
                                    f"{script} {flag}: no stdout usage text")
                    self.assertNotIn("Traceback", result.stderr)

    def test_validate_packs_help_does_not_scan(self):
        # --help must not walk the tree: no size report, no "no *.zip
        # found" error, no per-file checking summary.
        result = run_script("validate_packs.py", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("no *.zip found", result.stdout)
        self.assertNotIn("zip(s),", result.stdout)
        self.assertNotIn("loose json/mcmeta/png/ogg files checked",
                         result.stdout)

    def test_help_usage_matches_docstring(self):
        # No second copy of the usage text: each script's --help output
        # must be exactly its own module docstring.
        for script in PYTHON_SCRIPTS:
            with self.subTest(script=script):
                module = ast.parse((SCRIPTS / script).read_text(encoding="utf-8"))
                doc = ast.get_docstring(module).strip()
                result = run_script(script, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, doc + "\n")


class BadArgumentTests(unittest.TestCase):
    """Bad arguments still exit non-zero with usage on stderr."""

    def test_build_pack_one_path(self):
        result = run_script("build_pack.py", "only-one-argument")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip(), "usage expected on stderr")
        self.assertNotIn("Traceback", result.stderr)

    def test_release_manifest_verify_one_path(self):
        result = run_script("release_manifest.py", "--verify", "only-one.zip")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip(), "usage expected on stderr")
        self.assertNotIn("Traceback", result.stderr)

    def test_release_manifest_no_args(self):
        result = run_script("release_manifest.py")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip(), "usage expected on stderr")

    def test_release_manifest_nonexistent_path_is_named(self):
        # Issue #238: a raw "[WinError 2]" line must not be the whole
        # message; the unreadable path is reported in the tool's own words.
        result = run_script("release_manifest.py", "/nonexistent.zip")
        self.assertNotEqual(result.returncode, 0)
        combined = result.stdout + result.stderr
        self.assertIn("/nonexistent.zip", combined)
        self.assertNotIn("WinError", combined)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

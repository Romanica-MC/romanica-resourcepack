#!/usr/bin/env python3
"""Regression tests for scripts/local-check.sh (issue #23).

The local gate must run both checks even when the first one fails, exit
non-zero if either fails, and never leave the scratch rebuild zip in the
tree: a leftover rebuilt-local.zip is walked by the next validate_packs.py
run as a phantom second pack.

Each test plants stub validate_packs.py / build_pack.py / release_manifest.py
scripts in a temp tree and runs the real local-check.sh against them, so no
45 MB rebuild is needed. Run: python -m unittest tests.test_local_check -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "local-check.sh"

VALIDATE_STUB = """\
import os, sys
from pathlib import Path
Path("calls.log").open("a").write("validate\\n")
Path("zips.seen").write_text(
    "\\n".join(sorted(p.name for p in Path(".").glob("*.zip"))) + "\\n")
if os.environ.get("VALIDATE_FAILS") == "1":
    print("ERROR: planted validation failure")
    sys.exit(1)
print("validation ok")
"""

BUILD_STUB = """\
import os, shutil, sys, zipfile
from pathlib import Path
Path("calls.log").open("a").write("build\\n")
src, dst = sys.argv[1], sys.argv[2]
Path("dst.path").write_text(str(Path(dst).resolve()))
mode = os.environ.get("BUILD_MODE", "copy")
if mode == "fail":
    print("planted rebuild failure", file=sys.stderr)
    sys.exit(1)
if mode == "copy":
    shutil.copyfile(src, dst)
else:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename == "pack.mcmeta":
                data += b" "
            zout.writestr(info, data)
"""

MANIFEST_STUB = """\
import sys, zipfile
from pathlib import Path
Path("calls.log").open("a").write("manifest\\n")
Path("manifest.args").open("a").write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] != "--verify":
    for path in sys.argv[1:]:
        with zipfile.ZipFile(path) as zf:
            infos = [info for info in zf.infolist() if not info.is_dir()]
        print(f"file: {Path(path).name}")
        print(f"entries: {len(infos)}")
        print(f"zip bytes: {sum(info.compress_size for info in infos)}")
        print(f"unpacked bytes: {sum(info.file_size for info in infos)}")
        print("sha1: " + "0" * 40)
        print("sha256: " + "0" * 64)
    sys.exit(0)
expected, actual = sys.argv[2], sys.argv[3]
with zipfile.ZipFile(expected) as a, zipfile.ZipFile(actual) as b:
    na, nb = sorted(a.namelist()), sorted(b.namelist())
    diffs = [n for n in na if n not in nb or a.read(n) != b.read(n)]
    diffs += [n for n in nb if n not in na]
for name in diffs:
    print(f"changed: {name}")
if diffs:
    print(f"entries: {len(na)} expected, {len(nb)} actual")
    print(f"differences: {len(diffs)}")
    sys.exit(1)
print(f"entries: {len(na)}")
print("differences: 0")
"""


def find_bash():
    if os.name == "nt":
        program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        for candidate in (program_files / "Git" / "bin" / "bash.exe",
                          program_files / "Git" / "usr" / "bin" / "bash.exe"):
            if candidate.exists():
                return str(candidate)
    return shutil.which("bash")


BASH = find_bash()


@unittest.skipUnless(BASH, "bash not available")
class LocalCheckTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        scripts = self.root / "scripts"
        scripts.mkdir()
        # Normalize CRLF: a Windows checkout must not decide whether this test
        # exercises the script logic or fails on a trailing carriage return.
        text = SCRIPT.read_text(encoding="utf-8").replace("\r\n", "\n")
        (scripts / "local-check.sh").write_text(text, encoding="utf-8", newline="\n")
        (scripts / "validate_packs.py").write_text(VALIDATE_STUB, encoding="utf-8")
        (scripts / "build_pack.py").write_text(BUILD_STUB, encoding="utf-8")
        (scripts / "release_manifest.py").write_text(MANIFEST_STUB, encoding="utf-8")
        with zipfile.ZipFile(self.root / "resourcepack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", b'{"pack": {}}')
            zf.writestr("assets/minecraft/test.txt", b"content")

    def tearDown(self):
        self._tmp.cleanup()

    def run_check(self, **env_overrides):
        env = os.environ.copy()
        env.update(env_overrides)
        return subprocess.run(
            [BASH, "scripts/local-check.sh"], cwd=self.root,
            capture_output=True, text=True, timeout=120, env=env)

    def calls(self):
        log = self.root / "calls.log"
        return log.read_text().split() if log.exists() else []

    def manifest_calls(self):
        log = self.root / "manifest.args"
        return log.read_text().splitlines() if log.exists() else []

    def assert_no_scratch(self):
        self.assertFalse(
            (self.root / "rebuilt-local.zip").exists(),
            "scratch rebuild zip survived in the tree")

    def assert_scratch_outside_tree(self):
        dst = Path((self.root / "dst.path").read_text())
        self.assertNotIn(self.root.resolve(), dst.parents,
                         f"scratch rebuild was built inside the tree: {dst}")

    def test_validation_failure_still_runs_both_checks_and_cleans_scratch(self):
        result = self.run_check(VALIDATE_FAILS="1")
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls(), ["validate", "build", "manifest"],
                         f"rebuild check did not run after validation failed:\n{output}")
        self.assertIn("ERROR: planted validation failure", output,
                      "validation error text was swallowed")
        self.assertIn("rebuild content-identical: 2 entries, 0 differences", output)
        self.assertNotIn("LOCAL CHECK: ALL GREEN", output)
        self.assert_no_scratch()
        self.assert_scratch_outside_tree()

    def test_rebuild_content_diff_fails_and_cleans_scratch(self):
        result = self.run_check(BUILD_MODE="differ")
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed: pack.mcmeta", output)
        self.assertIn("LOCAL CHECK: REBUILD CONTENT COMPARE FAILED", output)
        self.assertNotIn("rebuild content-identical", output)
        self.assertNotIn("LOCAL CHECK: ALL GREEN", output)
        self.assert_no_scratch()

    def test_rebuild_failure_skips_compare_and_cleans_scratch(self):
        result = self.run_check(BUILD_MODE="fail")
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls(), ["validate", "build"])
        self.assertIn("planted rebuild failure", output)
        self.assertIn("LOCAL CHECK: REBUILD FAILED", output)
        self.assertNotIn("LOCAL CHECK: ALL GREEN", output)
        self.assert_no_scratch()

    def test_success_all_green_and_cleans_scratch(self):
        result = self.run_check()
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertEqual(self.calls(), ["validate", "build", "manifest", "manifest"],
                         "green run: validate, rebuild-verify, then the tree manifest")
        self.assertIn("rebuild content-identical: 2 entries, 0 differences", output)
        self.assertIn("LOCAL CHECK: ALL GREEN", output)
        self.assert_no_scratch()

    def test_success_prints_manifest_of_the_tree_zip(self):
        result = self.run_check()
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("resourcepack.zip", self.manifest_calls(),
                      "a green run did not print the tree zip's release manifest")
        for field in ("entries:", "sha1:", "sha256:"):
            self.assertIn(field, output,
                          f"manifest field {field!r} missing from a green run")
        self.assertTrue(output.rstrip().splitlines()[-1].startswith("sha256:"),
                        f"green run does not end with the manifest block:\n{output[-300:]}")

    def test_failed_run_prints_no_manifest(self):
        result = self.run_check(VALIDATE_FAILS="1")
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output)
        self.assertNotIn("resourcepack.zip", self.manifest_calls(),
                         "a failed run printed the tree zip's release manifest")
        self.assertNotIn("sha1:", output)
        self.assertNotIn("sha256:", output)

    def test_failed_run_leaves_no_phantom_pack_for_the_next_validation(self):
        self.run_check(BUILD_MODE="differ")
        self.run_check()
        seen = (self.root / "zips.seen").read_text().splitlines()
        self.assertEqual(seen, ["resourcepack.zip"],
                         f"scratch zip validated as a phantom pack: {seen}")


if __name__ == "__main__":
    unittest.main(verbosity=2)

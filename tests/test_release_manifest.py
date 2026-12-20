#!/usr/bin/env python3
"""Planted-fixture tests for scripts/release_manifest.py.

Every fixture is a temp zip generated here - no binary fixtures committed.
Manifest output is checked field by field against hashlib/os.path.getsize;
verify is checked to accept content-identical zips with different bytes
(the zlib-build lesson in scripts/local-check.sh) and to name missing,
extra, changed and reordered-duplicate entries.

Run: python -m unittest tests.test_release_manifest -v
"""
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_manifest  # noqa: E402

SCRIPT = ROOT / "scripts" / "release_manifest.py"


def write_zip(path, entries, compression=zipfile.ZIP_DEFLATED,
              date_time=(1980, 1, 1, 0, 0, 0)):
    """entries: [(name, bytes)]; a name ending in '/' is a directory entry."""
    with warnings.catch_warnings():
        # Deliberate duplicate names are a fixture, not a mistake.
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(path, "w", compression) as zf:
            for name, data in entries:
                info = zipfile.ZipInfo(name, date_time=date_time)
                if not name.endswith("/"):
                    info.compress_type = compression
                zf.writestr(info, data)


def captured(fn, *args):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = fn(*args)
    return rc, out.getvalue()


def corrupt_entry_data(path, out, mode="deflate"):
    """Flip a byte inside the first entry's data, keeping the zip structure.

    mode 'deflate' breaks the compressed stream (zlib.error on read);
    mode 'stored' changes the payload so its CRC no longer matches.
    """
    raw = bytearray(path.read_bytes())
    namelen, extralen = struct.unpack("<HH", raw[26:30])
    start = 30 + namelen + extralen
    if mode == "deflate":
        compressed = struct.unpack("<I", raw[18:22])[0]
        offset = start + compressed // 2
    else:
        offset = start
    raw[offset] ^= 0xFF
    out.write_bytes(bytes(raw))
    return out


class TempZips(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.dir = Path(self._td.name)

    def zip(self, name, entries, **kw):
        path = self.dir / name
        write_zip(path, entries, **kw)
        return path


class ManifestTest(TempZips):
    def test_fields_match_the_file(self):
        path = self.zip("pack.zip", [("b.txt", b"two"), ("a.bin", b"xxxx")])
        _, out = captured(release_manifest.manifest, str(path))
        raw = path.read_bytes()
        self.assertEqual(out.splitlines(), [
            "file: pack.zip",
            "entries: 2",
            f"zip bytes: {len(raw)}",
            "unpacked bytes: 7",
            f"sha1: {hashlib.sha1(raw).hexdigest()}",
            f"sha256: {hashlib.sha256(raw).hexdigest()}",
        ])

    def test_output_is_stable(self):
        path = self.zip("pack.zip", [("a.txt", b"a" * 100)])
        first = captured(release_manifest.manifest, str(path))[1]
        second = captured(release_manifest.manifest, str(path))[1]
        self.assertEqual(first, second)

    def test_directory_entries_are_not_counted(self):
        path = self.zip("pack.zip", [("dir/", b""), ("dir/a.txt", b"abc")])
        _, out = captured(release_manifest.manifest, str(path))
        self.assertIn("entries: 1\n", out)
        self.assertIn("unpacked bytes: 3\n", out)

    def test_duplicate_names_count_per_occurrence(self):
        path = self.zip("pack.zip", [("dup.txt", b"AA"), ("dup.txt", b"BBB")])
        _, out = captured(release_manifest.manifest, str(path))
        self.assertIn("entries: 2\n", out)
        self.assertIn("unpacked bytes: 5\n", out)

    def test_multiple_zips_print_blocks_in_argv_order(self):
        first = self.zip("first.zip", [("a.txt", b"a")])
        second = self.zip("second.zip", [("b.txt", b"bb")])
        rc, out = captured(release_manifest.main, [str(first), str(second)])
        self.assertEqual(rc, 0)
        blocks = out.split("\n\n")
        self.assertEqual(len(blocks), 2)
        self.assertTrue(blocks[0].startswith("file: first.zip\n"))
        self.assertTrue(blocks[1].startswith("file: second.zip\n"))
        self.assertTrue(out.endswith("\n"))


class VerifyTest(TempZips):
    def test_content_identical_despite_different_bytes(self):
        expected = self.zip("expected.zip",
                            [("a.txt", b"alpha"), ("b.bin", b"\x00\x01")])
        actual = self.zip("actual.zip",
                          [("b.bin", b"\x00\x01"), ("a.txt", b"alpha")],
                          compression=zipfile.ZIP_STORED,
                          date_time=(2001, 2, 3, 4, 5, 6))
        self.assertNotEqual(expected.read_bytes(), actual.read_bytes())
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 0)
        self.assertIn("entries: 2\n", out)
        self.assertIn("differences: 0\n", out)

    def test_missing_entry_is_named(self):
        expected = self.zip("expected.zip",
                            [("a.txt", b"a"), ("gone.txt", b"g")])
        actual = self.zip("actual.zip", [("a.txt", b"a")])
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 1)
        self.assertIn("missing: gone.txt\n", out)
        self.assertIn("differences: 1\n", out)

    def test_extra_entry_is_named(self):
        expected = self.zip("expected.zip", [("a.txt", b"a")])
        actual = self.zip("actual.zip", [("a.txt", b"a"), ("new.txt", b"n")])
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 1)
        self.assertIn("extra: new.txt\n", out)
        self.assertIn("differences: 1\n", out)

    def test_changed_entry_is_named(self):
        expected = self.zip("expected.zip", [("x.txt", b"old")])
        actual = self.zip("actual.zip", [("x.txt", b"new")])
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 1)
        self.assertIn("changed: x.txt\n", out)
        self.assertIn("differences: 1\n", out)

    def test_all_categories_together(self):
        expected = self.zip("expected.zip",
                            [("same.txt", b"s"), ("gone.txt", b"g"),
                             ("edit.txt", b"old")])
        actual = self.zip("actual.zip",
                          [("same.txt", b"s"), ("new.txt", b"n"),
                           ("edit.txt", b"new")])
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 1)
        self.assertIn("missing: gone.txt\n", out)
        self.assertIn("extra: new.txt\n", out)
        self.assertIn("changed: edit.txt\n", out)
        self.assertIn("entries: 3 expected, 3 actual\n", out)
        self.assertIn("differences: 3\n", out)

    def test_duplicate_content_order_change_is_changed(self):
        expected = self.zip("expected.zip",
                            [("dup.txt", b"A"), ("dup.txt", b"B")])
        actual = self.zip("actual.zip",
                          [("dup.txt", b"B"), ("dup.txt", b"A")])
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 1)
        self.assertIn("changed: dup.txt\n", out)

    def test_identical_duplicates_pass(self):
        entries = [("dup.txt", b"A"), ("dup.txt", b"B")]
        expected = self.zip("expected.zip", entries)
        actual = self.zip("actual.zip", entries, compression=zipfile.ZIP_STORED)
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 0)
        self.assertIn("entries: 2\n", out)
        self.assertIn("differences: 0\n", out)

    def test_directory_entries_ignored(self):
        expected = self.zip("expected.zip",
                            [("dir/", b""), ("dir/a.txt", b"x")])
        actual = self.zip("actual.zip", [("dir/a.txt", b"x")])
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 0)
        self.assertIn("differences: 0\n", out)

    def test_not_a_zip_names_the_path(self):
        bad = self.dir / "not-a-zip.bin"
        bad.write_bytes(b"not a zip")
        good = self.zip("good.zip", [("a.txt", b"a")])
        with self.assertRaises(SystemExit) as cm:
            release_manifest.main(["--verify", str(bad), str(good)])
        self.assertTrue(str(cm.exception).startswith(str(bad)))

    def test_corrupt_deflate_entry_is_a_clean_error(self):
        good = self.zip("good.zip", [("a.txt", b"romanica " * 200)])
        bad = corrupt_entry_data(good, self.dir / "bad-deflate.zip")
        with self.assertRaises(SystemExit) as cm:
            release_manifest.main(["--verify", str(good), str(bad)])
        message = str(cm.exception)
        self.assertTrue(message.startswith(str(bad)), message)
        self.assertNotIn("Traceback", message)
        self.assertIn("Error -3", message)

    def test_bad_crc_is_a_clean_error(self):
        good = self.zip("good.zip", [("a.txt", b"payload")],
                        compression=zipfile.ZIP_STORED)
        bad = corrupt_entry_data(good, self.dir / "bad-crc.zip", mode="stored")
        with self.assertRaises(SystemExit) as cm:
            release_manifest.main(["--verify", str(good), str(bad)])
        message = str(cm.exception)
        self.assertTrue(message.startswith(str(bad)), message)
        self.assertIn("Bad CRC-32", message)

    def test_non_zip_with_non_ascii_path_does_not_crash_cp1252(self):
        bad = self.dir / "f\u00e4ke-\u2588.zip"
        bad.write_bytes(b"not a zip")
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(bad)],
            capture_output=True, timeout=60, env=env)
        out = proc.stdout.decode("cp1252", errors="replace")
        err = proc.stderr.decode("cp1252", errors="replace")
        self.assertEqual(proc.returncode, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        shown = str(bad).encode("cp1252", "backslashreplace").decode("cp1252")
        self.assertIn(shown, err)

    def test_hostile_entry_name_does_not_crash_cp1252(self):
        expected = self.zip("expected.zip", [("\u2588.txt", b"old")])
        actual = self.zip("actual.zip", [("\u2588.txt", b"new")])
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--verify", str(expected), str(actual)],
            capture_output=True, timeout=60, env=env)
        out = proc.stdout.decode("cp1252", errors="replace")
        err = proc.stderr.decode("cp1252", errors="replace")
        self.assertEqual(proc.returncode, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("changed:", out)


class AssetNameCheckTest(TempZips):
    """Issue #159: a Romanica asset name must agree with its description."""

    def mcmeta(self, description):
        return json.dumps({"pack": {"pack_format": 46,
                                    "description": description}}).encode("utf-8")

    def asset(self, name, description):
        return self.zip(name, [("pack.mcmeta", self.mcmeta(description))])

    def run_manifest(self, path):
        return captured(release_manifest.main, [str(path)])

    def test_matching_base_name_passes(self):
        path = self.asset("Romanica_TexturePack_v2.0.11_26.4_BASE.zip",
                          "Romanica Texture Pack v2.0.11")
        rc, out = self.run_manifest(path)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"file: {path.name}\n", out)
        self.assertIn("sha256: ", out)
        self.assertNotIn("name check", out)

    def test_matching_effects_name_passes(self):
        path = self.asset("Romanica_TexturePack_v2.0.2_26.4_EFFECTS.zip",
                          "Romanica EFFECTS Pack v2.0.2")
        rc, out = self.run_manifest(path)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("name check", out)

    def test_version_mismatch_names_both_values(self):
        path = self.asset("Romanica_TexturePack_v2.0.10_26.4_BASE.zip",
                          "Romanica Texture Pack v2.0.11")
        rc, out = self.run_manifest(path)
        self.assertEqual(rc, 1)
        self.assertIn(f"file: {path.name}\n", out)  # manifest still prints
        self.assertIn("version mismatch", out)
        self.assertIn("v2.0.10", out)
        self.assertIn("v2.0.11", out)
        self.assertIn("Romanica Texture Pack v2.0.11", out)

    def test_edition_mismatch_names_both_values(self):
        path = self.asset("Romanica_TexturePack_v2.0.11_26.4_EFFECTS.zip",
                          "Romanica Texture Pack v2.0.11")
        rc, out = self.run_manifest(path)
        self.assertEqual(rc, 1)
        self.assertIn(f"file: {path.name}\n", out)
        self.assertIn("edition mismatch", out)
        self.assertIn("EFFECTS", out)
        self.assertIn("BASE", out)
        self.assertIn("Romanica Texture Pack v2.0.11", out)

    def test_malformed_names_are_reported(self):
        names = [
            "Romanica_TexturePack_v2.0.11_26.4.zip",           # no edition
            "Romanica_TexturePack_v2.0.11_26.4_effects.zip",   # lowercase edition
            "Romanica_TexturePack_v2.0.11_26.4_BASE.zip.bak",  # trailing junk
            "Romanica_TexturePack_v2.0_26.4_BASE.zip",         # short version
        ]
        for name in names:
            with self.subTest(name=name):
                path = self.asset(name, "Romanica Texture Pack v2.0.11")
                rc, out = self.run_manifest(path)
                self.assertEqual(rc, 1, out)
                self.assertIn("malformed Romanica asset name", out)
                self.assertIn(name, out)
                self.assertIn(f"file: {name}\n", out)

    def test_non_romanica_names_are_accepted(self):
        names = [
            "pack.zip",
            "MINARECRAFTORVM_v2.0.1_26.2_EFFECTS.zip",
            "Romanica_Bedrock_v2.0.11.zip",
        ]
        for name in names:
            with self.subTest(name=name):
                path = self.zip(name, [("a.txt", b"a")])
                rc, out = self.run_manifest(path)
                self.assertEqual(rc, 0, out)
                self.assertNotIn("name check", out)

    def test_romanica_name_without_pack_mcmeta_fails(self):
        path = self.zip("Romanica_TexturePack_v2.0.11_26.4_BASE.zip",
                        [("a.txt", b"a")])
        rc, out = self.run_manifest(path)
        self.assertEqual(rc, 1)
        self.assertIn(f"file: {path.name}\n", out)
        self.assertIn("pack.mcmeta is missing", out)

    def test_unrecognized_description_fails(self):
        path = self.asset("Romanica_TexturePack_v2.0.11_26.4_BASE.zip",
                          "ImperiumMC Texture Pack v2.0.7")
        rc, out = self.run_manifest(path)
        self.assertEqual(rc, 1)
        self.assertIn("ImperiumMC Texture Pack v2.0.7", out)
        self.assertIn("not a Romanica brand/version", out)

    def test_text_component_description_is_read(self):
        for description in ({"text": "Romanica Texture Pack v2.0.11"},
                            ["Romanica Texture ", {"text": "Pack v2.0.11"}]):
            with self.subTest(description=description):
                path = self.asset("Romanica_TexturePack_v2.0.11_26.4_BASE.zip",
                                  description)
                rc, out = self.run_manifest(path)
                self.assertEqual(rc, 0, out)

    def test_invalid_json_mcmeta_fails(self):
        path = self.zip("Romanica_TexturePack_v2.0.11_26.4_BASE.zip",
                        [("pack.mcmeta", b"{not json")])
        rc, out = self.run_manifest(path)
        self.assertEqual(rc, 1)
        self.assertIn("not valid JSON", out)

    def test_one_bad_zip_makes_the_run_exit_1(self):
        good = self.asset("Romanica_TexturePack_v2.0.11_26.4_BASE.zip",
                          "Romanica Texture Pack v2.0.11")
        bad = self.asset("Romanica_TexturePack_v2.0.10_26.4_BASE.zip",
                         "Romanica Texture Pack v2.0.11")
        rc, out = captured(release_manifest.main, [str(good), str(bad)])
        self.assertEqual(rc, 1)
        self.assertEqual(out.count("file: "), 2)
        self.assertIn("version mismatch", out)

    def test_verify_mode_is_unchanged(self):
        entries = [("pack.mcmeta",
                    self.mcmeta("Romanica Texture Pack v2.0.11")),
                   ("a.txt", b"a")]
        expected = self.zip("Romanica_TexturePack_v2.0.10_26.4_BASE.zip", entries)
        actual = self.zip("actual.zip", entries)
        rc, out = captured(release_manifest.verify, str(expected), str(actual))
        self.assertEqual(rc, 0, out)
        self.assertNotIn("name check", out)


class UsageTest(TempZips):
    def test_no_arguments_shows_usage(self):
        with self.assertRaises(SystemExit) as cm:
            release_manifest.main([])
        self.assertIn("release_manifest.py", str(cm.exception))

    def test_verify_needs_two_zips(self):
        with self.assertRaises(SystemExit):
            release_manifest.main(["--verify", "only-one.zip"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

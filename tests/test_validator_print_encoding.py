#!/usr/bin/env python3
"""Report-stage encoding tests for scripts/validate_packs.py (issue #84).

Pack-controlled strings (sounds.json references, zip entry names) must not
crash the validator's stdout printing when the stdout encoding cannot
represent them: a lone surrogate (unencodable even under strict UTF-8),
a block character or an emoji under a cp1252 stdout. The expected
behaviour is rc=1 with every warning/error line and the summary printed
and no traceback -- never a UnicodeEncodeError mid-report.

Fixtures run the validator as a subprocess with PYTHONIOENCODING forced,
capturing raw bytes so the test itself does not depend on the host locale.
Run: python -m unittest tests.test_validator_print_encoding -v
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VALIDATOR = REPO / "scripts" / "validate_packs.py"

PACK_MCMETA = json.dumps({"pack": {
    "description": "test",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()


def filler_entries(count=10):
    """Incompressible ASCII-named entries larger than the hostile fixture,
    so the size-budget 'largest entries' top-10 does not print the hostile
    name before the warnings/errors stage under test."""
    out = []
    for i in range(count):
        block = hashlib.sha256(f"filler-{i}".encode()).digest()
        # Deterministic, poorly compressible: re-stepped hash outputs.
        data = b"".join(hashlib.sha256(block + bytes([j])).digest()
                        for j in range(128))
        out.append((f"filler{i}.bin", data))
    return out


def run_validator(entries, encoding="cp1252"):
    """entries: list of (zip-name, bytes). Returns (rc, stdout, stderr)
    decoded with replacement so assertions see the ASCII report even if
    the validator emitted escaped forms."""
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in entries:
                zf.writestr(name, data)
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = encoding
        env["PYTHONUTF8"] = "0"
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, timeout=60, env=env,
        )
    out = proc.stdout.decode(encoding, errors="replace")
    err = proc.stderr.decode(encoding, errors="replace")
    return proc.returncode, out, err


class PrintEncodingTest(unittest.TestCase):
    def assertReportCompletes(self, entries, encoding="cp1252"):
        rc, out, err = run_validator(entries, encoding=encoding)
        combined = out + err
        self.assertNotIn("Traceback", combined, combined)
        self.assertNotIn("UnicodeEncodeError", combined, combined)
        self.assertEqual(rc, 1, combined)
        self.assertRegex(out, r"1 zip\(s\), \d+ error\(s\), \d+ warning\(s\)",
                         out)
        return out

    def test_lone_surrogate_sounds_ref(self):
        # "\ud800" in sounds.json: the unresolved-sound error embeds the
        # raw expected path assets/minecraft/sounds/<surrogate>.ogg.
        # Lone surrogates are unencodable under cp1252 and strict UTF-8.
        sounds = json.dumps(
            {"ev": {"sounds": ["\ud800"]}}, ensure_ascii=True).encode("ascii")
        bad_mcmeta = json.dumps(
            {"animation": {"frametime": 0}}).encode()
        entries = [
            ("pack.mcmeta", PACK_MCMETA),
            ("assets/minecraft/sounds.json", sounds),
            # Error recorded after the sounds error (png.mcmeta check runs
            # after sounds check): it must still print.
            ("bad.png.mcmeta", bad_mcmeta),
        ]
        for encoding in ("cp1252", "utf-8"):
            with self.subTest(encoding=encoding):
                out = self.assertReportCompletes(entries, encoding)
                self.assertIn("unresolved sound", out)
                self.assertIn("animation.frametime", out)

    def test_block_char_entry_name(self):
        entries = ([("pack.mcmeta", PACK_MCMETA),
                    ("█.txt", b"hi")]
                   + filler_entries())
        out = self.assertReportCompletes(entries)
        self.assertIn("invalid zip entry name", out)

    def test_emoji_json_entry_bom_warning(self):
        entries = ([("pack.mcmeta", PACK_MCMETA),
                    ("😀.json", b"\xef\xbb\xbf{}")]
                   + filler_entries())
        out = self.assertReportCompletes(entries)
        self.assertIn("warning:", out)
        self.assertIn("starts with a UTF-8 BOM", out)
        self.assertIn("invalid zip entry name", out)

    def test_block_char_name_in_size_budget(self):
        # No fillers: the hostile name lands in the size-budget "largest
        # entries" list, which prints before warnings/errors. Encoding
        # proofing must cover that print too, not just the error loop.
        entries = [("pack.mcmeta", PACK_MCMETA), ("█.txt", b"hi")]
        out = self.assertReportCompletes(entries)
        self.assertIn("invalid zip entry name", out)
        self.assertIn("largest entries by compressed size:", out)

    def test_valid_pack_still_passes_cp1252(self):
        rc, out, err = run_validator(
            [("pack.mcmeta", PACK_MCMETA)] + filler_entries())
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("Traceback", out + err)


if __name__ == "__main__":
    unittest.main()

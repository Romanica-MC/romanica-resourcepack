#!/usr/bin/env python3
"""Regression tests for scripts/fix_effects_pack.py, the EFFECTS pack patcher.

The real EFFECTS zip is a release-only asset and is never committed, so every
fixture here is a synthetic zip built in a temp dir. MAX_FORMAT is the single
format knob: the post-fix self-check must prove admission of the configured
target, not of a hardcoded major.

Run: python -m unittest tests.test_fix_effects_pack
"""
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import fix_effects_pack  # noqa: E402
import validate_packs  # noqa: E402

MCMETA = json.dumps({"pack": {
    "pack_format": 88,
    "description": "MINARECRAFTORVM v2.0.1",
    "min_format": [88, 0],
    "max_format": [88, 0],
}}).encode()

FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def mcmeta(pack, **top):
    return json.dumps({"pack": pack, **top}).encode()


def quiet_build(src, dst):
    out = io.StringIO()
    with redirect_stdout(out):
        fix_effects_pack.build(str(src), str(dst))
    return out.getvalue()


def write_zip(path, entries, duplicates=()):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in entries:
            zf.writestr(name, data)
        for name, data in duplicates:
            zf.writestr(name, data)


class MajorTest(unittest.TestCase):
    def test_int_format_is_its_own_major(self):
        self.assertEqual(fix_effects_pack._major(97), 97)

    def test_pair_format_uses_the_major_component(self):
        self.assertEqual(fix_effects_pack._major([97, 1]), 97)
        self.assertEqual(fix_effects_pack._major([46, 0]), 46)


class DroppedTest(unittest.TestCase):
    def test_exact_and_prefix_drops(self):
        self.assertTrue(fix_effects_pack.dropped("pack.credits.txt"))
        self.assertTrue(fix_effects_pack.dropped("assets/minecraft/.packsmc/x"))
        self.assertTrue(fix_effects_pack.dropped("assets/minecraft/font/old font/x.png"))
        self.assertTrue(fix_effects_pack.dropped(
            "assets/minecraft/textures/entity/endercrystal/y.png"))

    def test_regular_asset_is_kept(self):
        self.assertFalse(fix_effects_pack.dropped("assets/minecraft/textures/block/stone.png"))


class FixMcmetaTest(unittest.TestCase):
    def test_rewrites_description_and_max_format(self):
        out = json.loads(fix_effects_pack.fix_mcmeta(MCMETA))["pack"]
        self.assertEqual(out["description"], fix_effects_pack.DESCRIPTION)
        self.assertEqual(out["max_format"], fix_effects_pack.MAX_FORMAT)
        self.assertEqual(out["min_format"], [88, 0])
        self.assertNotIn("supported_formats", out)

    def test_removes_supported_formats_at_or_above_legacy_floor(self):
        raw = mcmeta({
            "description": "old",
            "min_format": [fix_effects_pack.LEGACY_FLOOR, 0],
            "max_format": [88, 0],
            "supported_formats": {"min_inclusive": 46, "max_inclusive": 88},
        })
        out = json.loads(fix_effects_pack.fix_mcmeta(raw))["pack"]
        self.assertNotIn("supported_formats", out)

    def test_writes_supported_formats_below_legacy_floor(self):
        raw = mcmeta({"description": "old", "min_format": [46, 0], "max_format": [88, 0]})
        out = json.loads(fix_effects_pack.fix_mcmeta(raw))["pack"]
        self.assertEqual(out["supported_formats"], {
            "min_inclusive": 46,
            "max_inclusive": fix_effects_pack._major(fix_effects_pack.MAX_FORMAT),
        })

    def test_int_min_format_is_treated_as_a_major(self):
        raw = mcmeta({"description": "old", "min_format": 46, "max_format": 88})
        out = json.loads(fix_effects_pack.fix_mcmeta(raw))["pack"]
        self.assertEqual(out["supported_formats"]["min_inclusive"], 46)

    def test_preserves_unrelated_fields(self):
        raw = mcmeta(
            {"description": "old", "min_format": [88, 0], "max_format": [88, 0],
             "pack_format": 88, "custom": "keep"},
            custom_top="keep")
        out = json.loads(fix_effects_pack.fix_mcmeta(raw))
        self.assertEqual(out["pack"]["pack_format"], 88)
        self.assertEqual(out["pack"]["custom"], "keep")
        self.assertEqual(out["custom_top"], "keep")

    def test_accepts_utf8_bom(self):
        raw = b"\xef\xbb\xbf" + MCMETA
        self.assertEqual(json.loads(fix_effects_pack.fix_mcmeta(raw))["pack"]["description"],
                         fix_effects_pack.DESCRIPTION)

    def test_refuses_missing_pack_object(self):
        for raw in (b"{}", b'{"pack": "nope"}', b'{"pack": null}'):
            with self.subTest(raw=raw):
                with self.assertRaises(SystemExit):
                    fix_effects_pack.fix_mcmeta(raw)

    def test_refuses_non_object_root(self):
        for raw in (b'[{"pack": {"description": "x", "min_format": [88, 0]}}]',
                    b'"not an object"', b"42", b"null", b"true"):
            with self.subTest(raw=raw):
                with self.assertRaises(SystemExit) as cm:
                    fix_effects_pack.fix_mcmeta(raw)
                self.assertIn("pack.mcmeta", str(cm.exception))

    def test_refuses_unparseable_json(self):
        for raw in (b"{not json", b"", b"\xff\xfe{bad"):
            with self.subTest(raw=raw):
                with self.assertRaises(SystemExit) as cm:
                    fix_effects_pack.fix_mcmeta(raw)
                self.assertIn("pack.mcmeta", str(cm.exception))

    def test_refuses_missing_or_non_string_description(self):
        for pack in ({"min_format": [88, 0]},
                     {"description": None, "min_format": [88, 0]},
                     {"description": 7, "min_format": [88, 0]}):
            with self.subTest(pack=pack):
                with self.assertRaises(SystemExit):
                    fix_effects_pack.fix_mcmeta(mcmeta(pack))

    def test_refuses_missing_min_format(self):
        with self.assertRaises(SystemExit):
            fix_effects_pack.fix_mcmeta(mcmeta({"description": "old", "max_format": [88, 0]}))

    def test_refuses_malformed_min_format(self):
        for value in ("88", {"major": 88}, None, [], ["88", 0],
                      88.0, True, [88.0, 0], [True, 0], [88, "0"], [88, 0.0]):
            with self.subTest(min_format=value):
                with self.assertRaises(SystemExit) as cm:
                    fix_effects_pack.fix_mcmeta(
                        mcmeta({"description": "old", "min_format": value}))
                self.assertIn("min_format", str(cm.exception))

    def test_refuses_three_element_and_negative_min_format(self):
        for value in ([88, 0, 5], [-1, 0]):
            with self.subTest(min_format=value):
                with self.assertRaises(SystemExit) as cm:
                    fix_effects_pack.fix_mcmeta(
                        mcmeta({"description": "old", "min_format": value}))
                self.assertIn("min_format", str(cm.exception))

    def test_single_element_list_min_format_is_treated_as_a_major(self):
        raw = mcmeta({"description": "old", "min_format": [46], "max_format": [88, 0]})
        out = json.loads(fix_effects_pack.fix_mcmeta(raw))["pack"]
        self.assertEqual(out["supported_formats"]["min_inclusive"], 46)


class ConfiguredTargetTest(unittest.TestCase):
    def test_max_format_is_the_validator_known_ceiling(self):
        # One target: the patcher's ceiling and validate_packs' KNOWN_MAX_*
        # move together, so the patcher can never silently lag the validator.
        self.assertEqual(fix_effects_pack.MAX_FORMAT,
                         [validate_packs.KNOWN_MAX_MAJOR, validate_packs.KNOWN_MAX_MINOR])


class PostFixCheckTest(unittest.TestCase):
    def test_check_proves_admission_of_max_format_not_a_hardcoded_target(self):
        # MAX_FORMAT is the single knob. A future target above the current one
        # with a floor at that target must still pass the self-check: a
        # hardcoded `min <= <old target> <= max` would reject admissible
        # metadata.
        target = [fix_effects_pack._major(fix_effects_pack.MAX_FORMAT) + 7, 0]
        raw = mcmeta({"description": "old", "min_format": target, "max_format": [97, 1]})
        with mock.patch.object(fix_effects_pack, "MAX_FORMAT", target):
            out = fix_effects_pack.fix_mcmeta(raw)
        self.assertEqual(json.loads(out)["pack"]["max_format"], target)

    def test_check_still_rejects_a_floor_above_max_format(self):
        above = fix_effects_pack._major(fix_effects_pack.MAX_FORMAT) + 1
        raw = mcmeta({"description": "old", "min_format": [above, 0], "max_format": [97, 1]})
        with self.assertRaises(SystemExit) as cm:
            fix_effects_pack.fix_mcmeta(raw)
        self.assertIn("min_format", str(cm.exception))
        self.assertIn("max_format", str(cm.exception))

    def test_check_rejects_a_floor_above_max_format_at_equal_major(self):
        # Same major as MAX_FORMAT but a higher minor: a major-only
        # comparison accepted it and wrote min > max (issue #177), which
        # validate_packs.check_pack_mcmeta treats as an inconsistent range.
        floor = [fix_effects_pack.MAX_FORMAT[0], fix_effects_pack.MAX_FORMAT[1] + 5]
        raw = mcmeta({"description": "old", "min_format": floor, "max_format": [97, 1]})
        with self.assertRaises(SystemExit) as cm:
            fix_effects_pack.fix_mcmeta(raw)
        self.assertIn("min_format", str(cm.exception))
        self.assertIn("max_format", str(cm.exception))


class BuildTest(unittest.TestCase):
    ENTRIES = [
        ("pack.mcmeta", MCMETA),
        ("assets/minecraft/textures/b.png", b"png-b"),
        ("assets/minecraft/textures/a.png", b"png-a"),
        ("pack.credits.txt", b"credits"),
        ("assets/minecraft/.packsmc/junk", b"junk"),
        ("assets/minecraft/font/old font/x.png", b"old"),
        ("assets/minecraft/textures/entity/endercrystal/y.png", b"crystal"),
    ]
    KEPT = ["assets/minecraft/textures/a.png",
            "assets/minecraft/textures/b.png",
            "pack.mcmeta"]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_drops_sorts_and_rewrites(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, self.ENTRIES)
        output = quiet_build(src, dst)
        with zipfile.ZipFile(dst) as zf:
            self.assertEqual(zf.namelist(), self.KEPT)
            self.assertEqual(zf.read("assets/minecraft/textures/a.png"), b"png-a")
            self.assertEqual(json.loads(zf.read("pack.mcmeta"))["pack"]["description"],
                             fix_effects_pack.DESCRIPTION)
        for dropped in ("pack.credits.txt", "assets/minecraft/.packsmc/junk",
                        "assets/minecraft/font/old font/x.png",
                        "assets/minecraft/textures/entity/endercrystal/y.png"):
            self.assertIn(f"dropped: {dropped}", output)

    def test_directory_entries_are_not_written(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [*self.ENTRIES, ("assets/minecraft/", b"")])
        quiet_build(src, dst)
        with zipfile.ZipFile(dst) as zf:
            self.assertEqual(zf.namelist(), self.KEPT)

    def test_entries_are_deflated_with_fixed_time_and_mode(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, self.ENTRIES)
        quiet_build(src, dst)
        with zipfile.ZipFile(dst) as zf:
            for info in zf.infolist():
                with self.subTest(name=info.filename):
                    self.assertEqual(info.date_time, FIXED_TIME)
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr, fix_effects_pack.FILE_MODE << 16)
                    self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)

    def test_output_is_deterministic(self):
        src = self.dir / "in.zip"
        write_zip(src, self.ENTRIES)
        first, second = self.dir / "one.zip", self.dir / "two.zip"
        quiet_build(src, first)
        quiet_build(src, second)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_refuses_duplicate_entries(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [("pack.mcmeta", MCMETA), ("assets/x.png", b"one")],
                  duplicates=[("assets/x.png", b"two")])
        with self.assertRaises(SystemExit):
            quiet_build(src, dst)

    def test_refuses_missing_root_pack_mcmeta(self):
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        write_zip(src, [("assets/minecraft/pack.mcmeta", MCMETA)])
        with self.assertRaises(SystemExit):
            quiet_build(src, dst)

    def test_inconsistent_range_writes_no_output(self):
        # min_format [104, 5] is above MAX_FORMAT [104, 0] (issue #177):
        # the refusal must happen before any output file is written.
        src, dst = self.dir / "in.zip", self.dir / "out.zip"
        floor = [fix_effects_pack.MAX_FORMAT[0], fix_effects_pack.MAX_FORMAT[1] + 5]
        write_zip(src, [("pack.mcmeta",
                        mcmeta({"description": "old", "min_format": floor}))])
        with self.assertRaises(SystemExit) as cm:
            quiet_build(src, dst)
        self.assertIn("min_format", str(cm.exception))
        self.assertFalse(dst.exists())

    def test_unwritable_output_is_a_clean_cli_error(self):
        # Issue #260: missing output directory must be one clean line naming
        # the output path, not a traceback, and must leave nothing at dst.
        src = self.dir / "in.zip"
        write_zip(src, [("pack.mcmeta", MCMETA), ("assets/x.png", b"one")])
        dst = self.dir / "missing" / "out.zip"
        with self.assertRaises(SystemExit) as cm:
            quiet_build(src, dst)
        self.assertTrue(str(cm.exception).startswith(str(dst)))
        self.assertFalse(dst.exists())
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "fix_effects_pack.py"),
             str(src), str(dst)],
            capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(len(result.stderr.strip().splitlines()), 1, result.stderr)
        self.assertIn(str(dst), result.stderr)
        self.assertFalse(dst.exists())


class NrmDropTest(unittest.TestCase):
    PATHS = [
        "assets/minecraft/optifine/ctm/z_relieve2/circulo2_NRM.png",
        "assets/minecraft/optifine/ctm/z_relieve3/0big_NRM.png",
        "assets/minecraft/optifine/ctm/z_relieve3/1big_NRM.png",
        "assets/minecraft/optifine/ctm/z_relieve3/2big_NRM.png",
        "assets/minecraft/optifine/ctm/z_relieve3/3big_NRM.png",
        "assets/minecraft/optifine/ctm/z_relieve3/4big_NRM.png",
    ]

    def test_each_uppercase_nrm_is_dropped(self):
        for p in self.PATHS:
            with self.subTest(path=p):
                self.assertTrue(fix_effects_pack.dropped(p))

    def test_lowercase_n_map_is_kept(self):
        self.assertFalse(fix_effects_pack.dropped(
            "assets/minecraft/optifine/ctm/z_relieve3/0big_n.png"))

    def test_build_drops_the_six_entries(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        entries = [("pack.mcmeta", MCMETA)] + [(p, b"x") for p in self.PATHS] + [
            ("assets/minecraft/textures/block/stone.png", b"stone"),
        ]
        src, dst = d / "in.zip", d / "out.zip"
        write_zip(src, entries)
        output = quiet_build(src, dst)
        with zipfile.ZipFile(dst) as zf:
            for p in self.PATHS:
                self.assertNotIn(p, zf.namelist())
            self.assertIn("assets/minecraft/textures/block/stone.png", zf.namelist())
        for p in self.PATHS:
            self.assertIn(f"dropped: {p}", output)

    def test_patched_fixture_has_no_validator_entry_name_error(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        entries = [("pack.mcmeta", MCMETA)] + [(p, b"x") for p in self.PATHS]
        src, dst = d / "in.zip", d / "out.zip"
        subdir = d / "packdir"
        subdir.mkdir()
        write_zip(src, entries)
        quiet_build(src, dst)
        # place patched zip in a dir and run validator
        import shutil
        shutil.copy(dst, subdir / "Romanica_TexturePack_v2.0.2_26.4_EFFECTS.zip")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_packs.py"), str(subdir)],
            capture_output=True, text=True)
        self.assertNotIn("invalid zip entry name", result.stdout + result.stderr)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

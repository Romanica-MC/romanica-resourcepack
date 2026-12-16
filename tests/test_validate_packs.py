#!/usr/bin/env python3
"""Planted-fixture tests for scripts/validate_packs.py (stdlib only).

Every fixture is a temp zip generated here — no binary fixtures committed.
Run: python -m unittest discover -s tests -v

Spec referenced (checked 2026-12-13):
- Minecraft Wiki "pack.mcmeta": min_format/max_format are Int or Int Array
  (scalar = [major, 0] for min; scalar/[major] for max = any minor);
  supported_formats is Int, Int Array, or {min_inclusive, max_inclusive}
  and must match the min/max majors. Footnotes: the deprecated
  pack_format/supported_formats fields must be present when the pack
  supports old versions (resource pack format < 65) and supported_formats
  must be absent when it does not.
  https://minecraft.wiki/w/Pack.mcmeta
- Pack format: Java Edition 26.4 resource pack format 104.0 (official 26.4
  client jar version.json; 26.3 is 97.1, still inside the pack's range).
  https://piston-meta.mojang.com/mc/game/version_manifest_v2.json
- Minecraft Wiki "sounds.json": file lives at assets/<namespace>/sounds.json;
  sound names are paths under "<namespace>/sounds" without the .ogg
  extension (namespace defaults to minecraft, "ns:path" overrides);
  {"name": ..., "type": "event"} names another sound event, not a file.
  https://minecraft.wiki/w/Sounds.json
- PNG structure (issue #31): signature, chunk lengths within the data,
  per-chunk CRCs, IHDR first with non-zero width/height, IDAT present,
  IEND terminating the file with no trailing data.
- Ogg structure (issue #33): page walk with OggS capture pattern per page,
  version byte 0, segment-table lengths within the data, per-page CRC-32
  (Ogg polynomial 0x04c11db7, CRC field zeroed), no truncation/trailing data.
- PNG texture metadata (issue #37): a .png.mcmeta "animation" object checked
  against its sibling PNG — width/height/frametime positive ints, effective
  frame size (wiki defaults: width defaults to the image height if height is
  defined, or the smaller dimension; height defaults to the image width if
  width is defined, or the smaller dimension) divides the image, frames are
  ints or {index, time} objects (missing index defaults to the entry's
  position, missing time to frametime) with indices in range and times
  positive ints. https://minecraft.wiki/w/Resource_pack#Texture_animation
"""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VALIDATOR = REPO / "scripts" / "validate_packs.py"


def _ogg_crc_table():
    table = []
    for i in range(256):
        crc = i << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else crc << 1
            crc &= 0xFFFFFFFF
        table.append(crc)
    return table


_OGG_CRC_TABLE = _ogg_crc_table()


def ogg_crc(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _OGG_CRC_TABLE[((crc >> 24) ^ byte) & 0xFF]
    return crc


def make_ogg_page(body=b"test", *, version=0, header_type=2, serial=1, seq=0,
                  segments=None):
    """One well-formed Ogg page: 27-byte header + segment table + body, CRC set."""
    if segments is None:
        segments = [len(body)] if body else []
    header = (b"OggS" + bytes([version, header_type])
              + struct.pack("<q", 0) + struct.pack("<I", serial)
              + struct.pack("<I", seq) + struct.pack("<I", 0)
              + bytes([len(segments)]) + bytes(segments))
    page = bytearray(header + body)
    page[22:26] = struct.pack("<I", ogg_crc(bytes(page)))
    return bytes(page)


def make_ogg(*pages):
    return b"".join(pages)


OGG = make_ogg_page(b"\x01vorbis fake header payload")


def valid_pack(**overrides):
    pack = {
        "description": "Romanica Texture Pack v2.0.10",
        "pack_format": 97,
        "min_format": [46, 0],
        "max_format": [97, 1],
        "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
    }
    pack.update(overrides)
    return {"pack": pack}


def run_validator(entries):
    """entries: dict zip-name -> bytes/str/dict. Returns (rc, stdout)."""
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            for name, data in entries.items():
                if isinstance(data, (dict, list)):
                    data = json.dumps(data)
                if isinstance(data, str):
                    data = data.encode()
                zf.writestr(name, data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout + proc.stderr


def run_validator_loose(loose):
    """loose: dict relpath -> bytes/str/dict, plus a minimal valid zip so
    the validator has a zip to check."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with zipfile.ZipFile(root / "pack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", json.dumps(valid_pack()))
        for rel, data in loose.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, (dict, list)):
                data = json.dumps(data)
            if isinstance(data, str):
                data = data.encode()
            p.write_bytes(data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout + proc.stderr


class PackMcmetaTests(unittest.TestCase):
    def assertFailsWith(self, entries, *needles):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        for n in needles:
            self.assertIn(n, out)

    def assertPasses(self, entries):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")

    def test_valid_wiki_consistent_passes(self):
        self.assertPasses({"pack.mcmeta": valid_pack()})

    def test_valid_scalar_and_single_element_forms_pass(self):
        # Scalar min = [major, 0]; scalar max = any minor. Supported as
        # two-element array range.
        self.assertPasses({"pack.mcmeta": valid_pack(
            min_format=46, max_format=97, supported_formats=[46, 97])})
        # Single-element arrays are equivalent to the scalar.
        self.assertPasses({"pack.mcmeta": valid_pack(
            min_format=[46], max_format=[97], supported_formats=[46, 97])})
        # Scalar supported_formats when min/max majors are equal (old-format
        # support, so the deprecated fields are required and present).
        self.assertPasses({"pack.mcmeta": valid_pack(
            min_format=[46, 0], max_format=[46, 1],
            supported_formats=46, pack_format=46)})

    def test_valid_modern_only_passes_without_deprecated_fields(self):
        # Min major >= 65: supported_formats must be absent and
        # pack_format is optional (wiki footnotes, 1.21.9 scheme).
        modern = {"pack": {"description": "x", "min_format": 88, "max_format": 88}}
        self.assertPasses({"pack.mcmeta": modern})
        self.assertPasses({"pack.mcmeta": {"pack": {
            "description": "x", "min_format": [88], "max_format": [88, 0]}}})

    def test_shipped_shape_fails(self):
        shipped = {"pack": {
            "pack_format": 88, "description": "Romanica Texture Pack v2.0.8",
            "min_format": [46, 0], "max_format": [100, 0]}}
        self.assertFailsWith({"pack.mcmeta": shipped}, "supported_formats")

    def test_missing_supported_formats_where_required_fails(self):
        pack = valid_pack()
        del pack["pack"]["supported_formats"]
        self.assertFailsWith({"pack.mcmeta": pack}, "supported_formats")

    def test_missing_pack_format_where_required_fails(self):
        # Min major 46 < 65 supports old versions: pack_format required.
        pack = valid_pack()
        del pack["pack"]["pack_format"]
        self.assertFailsWith({"pack.mcmeta": pack}, "pack_format")

    def test_supported_inconsistent_with_min_max_fails(self):
        self.assertFailsWith({"pack.mcmeta": valid_pack(
            supported_formats={"min_inclusive": 46, "max_inclusive": 88})},
            "supported_formats")
        self.assertFailsWith({"pack.mcmeta": valid_pack(
            supported_formats=[47, 97])}, "supported_formats")

    def test_supported_present_when_not_supported_old_fails(self):
        # Min major >= 65: supported_formats must be absent per wiki.
        pack = {"pack": {
            "description": "x", "pack_format": 88,
            "min_format": 88, "max_format": 88, "supported_formats": 88}}
        self.assertFailsWith({"pack.mcmeta": pack}, "supported_formats")

    def test_min_greater_than_max_fails(self):
        self.assertFailsWith({"pack.mcmeta": valid_pack(
            min_format=[46, 1], max_format=[46, 0],
            supported_formats=46, pack_format=46)},
            "min_format", "max_format")

    def test_type_wrong_format_values_fail(self):
        for bad in ({"min_format": "46"}, {"min_format": [46, "0"]},
                    {"max_format": "97"}, {"max_format": [97.0, 1]},
                    {"min_format": True}, {"pack_format": "97"},
                    {"supported_formats": "46-97"}):
            with self.subTest(bad=bad):
                self.assertFailsWith({"pack.mcmeta": valid_pack(**bad)})

    def test_missing_min_or_max_fails(self):
        pack = valid_pack()
        del pack["pack"]["min_format"]
        self.assertFailsWith({"pack.mcmeta": pack}, "min_format")
        pack = valid_pack()
        del pack["pack"]["max_format"]
        self.assertFailsWith({"pack.mcmeta": pack}, "max_format")

    def test_over_promising_ceiling_fails(self):
        rc, out = run_validator({"pack.mcmeta": valid_pack(
            max_format=[999, 0],
            supported_formats={"min_inclusive": 46, "max_inclusive": 999})})
        self.assertEqual(rc, 1, out)
        self.assertTrue(
            any(w in out.lower() for w in
                ("999", "ceiling", "over-promis", "known")),
            f"error should name the over-promising ceiling:\n{out}")

    def test_known_ceiling_is_26_4(self):
        # 104.0 is the 26.4 resource pack format (official 26.4 client jar
        # version.json: resource_major 104, resource_minor 0).
        self.assertPasses({"pack.mcmeta": valid_pack(
            max_format=[104, 0], supported_formats=[46, 104])})
        self.assertFailsWith({"pack.mcmeta": valid_pack(
            max_format=[104, 1], supported_formats=[46, 104])}, "ceiling")

    def test_min_format_below_feature_floor_warns(self):
        # items/ needs 1.21.4 (format 46); min_format 22 advertises 1.19.3.
        rc, out = run_validator({
            "pack.mcmeta": valid_pack(
                min_format=[22, 0], supported_formats=[22, 97], pack_format=46),
            "assets/minecraft/items/foo.json": {"model": {}},
        })
        self.assertEqual(rc, 0, out)
        self.assertIn("feature floor", out)

    def test_min_format_at_feature_floor_does_not_warn(self):
        rc, out = run_validator({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/items/foo.json": {"model": {}},
        })
        self.assertEqual(rc, 0, out)
        self.assertNotIn("feature floor", out)


class SoundTests(unittest.TestCase):
    def assertFailsWith(self, entries, *needles):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}:\n{out}")
        for n in needles:
            self.assertIn(n, out)

    def assertPasses(self, entries):
        rc, out = run_validator(entries)
        self.assertEqual(rc, 0, f"expected exit 0, got {rc}:\n{out}")

    def test_missing_ogg_string_form_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json":
                {"custom.test": {"sounds": ["custom/missing"]}},
        }, "custom/missing")

    def test_missing_ogg_dict_form_fails(self):
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json":
                {"custom.test": {"sounds": [{"name": "custom/missing2"}]}},
        }, "custom/missing2")

    def test_present_oggs_pass(self):
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                "custom/present", {"name": "custom/present2"}]}},
            "assets/minecraft/sounds/custom/present.ogg": OGG,
            "assets/minecraft/sounds/custom/present2.ogg": OGG,
        })

    def test_namespaced_reference_resolves(self):
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json":
                {"custom.test": {"sounds": ["mymod:custom/foo"]}},
            "assets/mymod/sounds/custom/foo.ogg": OGG,
        })
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json":
                {"custom.test": {"sounds": ["mymod:custom/foo"]}},
        }, "custom/foo")

    def test_event_type_entry_is_not_a_file_reference(self):
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                {"name": "minecraft:entity.zombie.say", "type": "event"}]}},
        })

    def test_trap_path_fails_even_when_oggs_exist(self):
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds/sounds.json":
                {"custom.test": {"sounds": ["custom/present"]}},
            "assets/minecraft/sounds/custom/present.ogg": OGG,
        }, "assets/minecraft/sounds/sounds.json")

    def test_corrupt_and_empty_ogg_fail(self):
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds/custom/bad.ogg": b"not an ogg",
        }, "bad.ogg", "OggS")
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds/custom/empty.ogg": b"",
        }, "empty.ogg", "OggS")

    def test_valid_oggs_without_sounds_json_pass(self):
        # Mirrors current BASE shape: valid OggS files, no sounds.json.
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds/mob/zombie/say1.ogg": OGG,
            "assets/minecraft/sounds/records/13.ogg": OGG,
        })

    def test_loose_corrupt_ogg_fails(self):
        rc, out = run_validator_loose({
            "assets/minecraft/sounds/custom/loose_bad.ogg": b"nope"})
        self.assertEqual(rc, 1, out)
        self.assertIn("loose_bad.ogg", out)
        self.assertIn("OggS", out)

    def test_loose_valid_ogg_passes(self):
        rc, out = run_validator_loose({
            "assets/minecraft/sounds/custom/loose_ok.ogg": OGG})
        self.assertEqual(rc, 0, out)


# --- Size-budget report tests (issue #7 / PR #11) ---
import zlib

PACK_MCMETA = json.dumps(valid_pack()).encode()


def make_png(w, h, rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(
            ">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = (b"\x00" + bytes(rgb) * w) * h
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))



def write_zip(path, entries):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)



def run_validator_dir(root):
    return subprocess.run([sys.executable, str(VALIDATOR), str(root)],
                          capture_output=True, text=True)



class SizeBudgetReportTest(unittest.TestCase):
    def test_report_on_planted_fixture(self):
        red = make_png(16, 16, (255, 0, 0))
        entries = [
            ("pack.mcmeta", PACK_MCMETA),
            ("a.png", red),                                    # duplicate of b.png
            ("b.png", red),
            ("c.png", make_png(16, 16, (0, 0, 255))),          # same size, different content
            ("wide.png", make_png(1024, 16, (0, 255, 0))),     # oversize static (width)
            ("tall.png", make_png(16, 1024, (128, 0, 128))),   # oversize, mcmeta without "animation"
            ("tall.png.mcmeta", b'{"texture":{}}'),
            ("strip.png", make_png(16, 1024, (255, 165, 0))),  # oversize animated
            ("strip.png.mcmeta", b'{"animation":{"frametime":1}}'),
            ("under.png", make_png(1023, 1023, (0, 128, 128))),  # under threshold
            ("thing_n.png", make_png(8, 8, (255, 255, 0))),    # PBR map
            ("thing_s.png.mcmeta", b'{"texture":{}}'),         # PBR companion
        ]
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "fixture.zip"
            write_zip(zpath, entries)
            result = run_validator_dir(td)
            infos = {i.filename: i for i in zipfile.ZipFile(zpath).infolist()}

        out = result.stdout
        self.assertEqual(result.returncode, 0, out + result.stderr)
        self.assertNotIn("Traceback", result.stderr)

        # Duplicates: exactly one group (a.png + b.png), waste = one copy's compressed size.
        self.assertIn("duplicate PNGs: 1 groups, 1 extra files", out)
        dup_line = next(l for l in out.splitlines() if l.strip().startswith("x2 waste"))
        self.assertIn("a.png", dup_line)
        self.assertIn("b.png", dup_line)
        self.assertNotIn("c.png", dup_line)
        self.assertIn(f"waste {infos['a.png'].compress_size:,} compressed bytes", dup_line)

        # Oversize: wide + tall (static) and strip (animated); 1023x1023 excluded.
        total = sum(infos[n].compress_size for n in ("wide.png", "tall.png", "strip.png"))
        self.assertIn(f"oversize PNGs (>= 1024px either dimension): 3 files, {total:,} compressed bytes", out)
        static_total = infos["wide.png"].compress_size + infos["tall.png"].compress_size
        self.assertIn(f"static: 2 files, {static_total:,} compressed bytes", out)
        self.assertIn(f"animated: 1 files, {infos['strip.png'].compress_size:,} compressed bytes", out)
        self.assertIn("1024x16 static", out)
        self.assertIn("16x1024 static", out)    # tall strip, mcmeta lacks "animation" key
        self.assertIn("16x1024 animated", out)  # strip, mcmeta has the key
        self.assertNotIn("1023x1023", out)

        # PBR totals and largest-entries section.
        pbr_total = infos["thing_n.png"].compress_size + infos["thing_s.png.mcmeta"].compress_size
        self.assertIn(f"PBR maps (_n/_s): 2 entries, {pbr_total:,} compressed bytes", out)
        self.assertIn("largest entries by compressed size:", out)



class ErrorBehaviourUnchangedTest(unittest.TestCase):
    def test_bad_signature_and_short_png(self):
        entries = [
            ("pack.mcmeta", PACK_MCMETA),
            ("bad.png", b"this is not a png at all, let alone a valid one"),
            ("short.png", b"\x89PNG\r\n\x1a\n"),  # signature only: no IHDR, must fail
        ]
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "bad.zip", entries)
            result = run_validator_dir(td)
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR:", result.stdout)
        self.assertIn("bad.png", result.stdout)
        self.assertIn("short.png", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        self.assertIn("oversize PNGs (>= 1024px either dimension): 0 files", result.stdout)

    def test_missing_pack_mcmeta(self):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "nopack.zip", [("a.png", make_png(8, 8, (1, 2, 3)))])
            result = run_validator_dir(td)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no pack.mcmeta at the zip root", result.stdout)


class PngStructureTest(unittest.TestCase):
    """Structurally broken PNGs must fail validation (issue #31)."""

    def run_png(self, data):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "pack.zip",
                      [("pack.mcmeta", PACK_MCMETA), ("test.png", data)])
            return run_validator_dir(td)

    def assertPngFails(self, data, *needles):
        result = self.run_png(data)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("test.png", out)
        self.assertNotIn("Traceback", out)
        for n in needles:
            self.assertIn(n, out)

    def assertPngPasses(self, data):
        result = self.run_png(data)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_valid_png_passes(self):
        self.assertPngPasses(make_png(8, 8, (1, 2, 3)))

    def test_signature_only_fails(self):
        self.assertPngFails(b"\x89PNG\r\n\x1a\n", "IHDR")

    def test_signature_plus_garbage_fails(self):
        self.assertPngFails(b"\x89PNG\r\n\x1a\ngarbage-not-a-chunk-data", "chunk")

    def test_truncated_mid_idat_fails(self):
        # Cut inside the IDAT data of an otherwise valid PNG.
        self.assertPngFails(make_png(8, 8, (1, 2, 3))[:40], "truncated")

    def test_bad_ihdr_crc_fails(self):
        data = bytearray(make_png(8, 8, (1, 2, 3)))
        data[29] ^= 0xFF  # first byte of the IHDR CRC (offset 8+4+4+13)
        self.assertPngFails(bytes(data), "CRC")

    def test_zero_dimension_ihdr_fails(self):
        for w, h in ((0, 8), (8, 0)):
            with self.subTest(w=w, h=h):
                self.assertPngFails(make_png(w, h, (1, 2, 3)), "IHDR")

    def test_missing_iend_fails(self):
        valid = make_png(8, 8, (1, 2, 3))
        self.assertPngFails(valid[:-12], "IEND")  # strip the empty IEND chunk

    def test_missing_idat_fails(self):
        def chunk(kind, payload):
            return struct.pack(">I", len(payload)) + kind + payload + struct.pack(
                ">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
        data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IEND", b""))
        self.assertPngFails(data, "IDAT")

    def test_trailing_data_after_iend_fails(self):
        self.assertPngFails(make_png(8, 8, (1, 2, 3)) + b"junk", "IEND")

    def test_loose_signature_only_png_fails(self):
        rc, out = run_validator_loose({
            "assets/minecraft/textures/loose.png": b"\x89PNG\r\n\x1a\n"})
        self.assertEqual(rc, 1, out)
        self.assertIn("loose.png", out)
        self.assertIn("IHDR", out)


class OggStructureTest(unittest.TestCase):
    """Structurally broken OGGs must fail validation (issue #33)."""

    def run_ogg(self, data):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "pack.zip",
                      [("pack.mcmeta", PACK_MCMETA), ("test.ogg", data)])
            return run_validator_dir(td)

    def assertOggFails(self, data, *needles):
        result = self.run_ogg(data)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("test.ogg", out)
        self.assertNotIn("Traceback", out)
        for n in needles:
            self.assertIn(n, out)

    def assertOggPasses(self, data):
        result = self.run_ogg(data)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_valid_single_page_passes(self):
        self.assertOggPasses(OGG)

    def test_valid_multi_page_passes(self):
        self.assertOggPasses(make_ogg(
            make_ogg_page(b"first page"), make_ogg_page(b"second page", seq=1)))

    def test_valid_empty_body_page_passes(self):
        self.assertOggPasses(make_ogg_page(b""))

    def test_signature_only_fails(self):
        self.assertOggFails(b"OggS", "truncated")

    def test_signature_plus_garbage_fails(self):
        self.assertOggFails(b"OggS\x00\x02not-a-real-page-at-all", "truncated")

    def test_truncated_header_fails(self):
        self.assertOggFails(OGG[:10], "truncated")

    def test_truncated_segment_table_fails(self):
        # Header fixed part intact, declared segment byte missing.
        self.assertOggFails(make_ogg_page(b"hello")[:27], "truncated")

    def test_truncated_mid_body_fails(self):
        self.assertOggFails(make_ogg_page(b"0123456789")[:-3], "truncated")

    def test_bad_version_fails(self):
        self.assertOggFails(make_ogg_page(b"test", version=9), "version")

    def test_bad_stored_crc_fails(self):
        data = bytearray(OGG)
        data[22] ^= 0xFF  # first byte of the stored little-endian CRC
        self.assertOggFails(bytes(data), "CRC")

    def test_corrupt_body_bad_crc_fails(self):
        data = bytearray(make_ogg_page(b"test"))
        data[-1] ^= 0xFF  # body no longer matches the stored CRC
        self.assertOggFails(bytes(data), "CRC")

    def test_second_page_missing_capture_fails(self):
        self.assertOggFails(OGG + b"X" * 30, "OggS")

    def test_trailing_data_after_final_page_fails(self):
        self.assertOggFails(OGG + b"junk", "truncated")

    def test_loose_signature_only_ogg_fails(self):
        rc, out = run_validator_loose({
            "assets/minecraft/sounds/loose.ogg": b"OggS"})
        self.assertEqual(rc, 1, out)
        self.assertIn("loose.ogg", out)
        self.assertIn("truncated", out)


class PngMcmetaAnimationTest(unittest.TestCase):
    """Semantically invalid .png.mcmeta animation metadata (issue #37)."""

    PNG = "assets/minecraft/textures/test.png"
    MCMETA = PNG + ".mcmeta"

    def run_mcmeta(self, mcmeta, png=None):
        entries = {"pack.mcmeta": valid_pack(), self.MCMETA: mcmeta}
        if png is not False:
            entries[self.PNG] = make_png(16, 16, (255, 0, 0)) if png is None else png
        return run_validator(entries)

    def assertAnimFails(self, mcmeta, *needles, png=None):
        rc, out = self.run_mcmeta(mcmeta, png=png)
        self.assertEqual(rc, 1, out)
        self.assertIn(self.MCMETA, out)
        self.assertNotIn("Traceback", out)
        for n in needles:
            self.assertIn(n, out)

    def assertAnimPasses(self, mcmeta, png=None):
        rc, out = self.run_mcmeta(mcmeta, png=png)
        self.assertEqual(rc, 0, out)

    # --- frame indices -------------------------------------------------

    def test_frame_index_out_of_range_int_form_fails(self):
        self.assertAnimFails({"animation": {"frames": [99]}},
                             "frames", "out of range")

    def test_frame_index_out_of_range_dict_form_fails(self):
        self.assertAnimFails({"animation": {"frames": [{"index": 99, "time": 1}]}},
                             "frames", "out of range")

    def test_frame_index_negative_fails(self):
        self.assertAnimFails({"animation": {"frames": [-1]}}, "out of range")
        self.assertAnimFails({"animation": {"frames": [{"index": -1}]}},
                             "out of range")

    def test_frame_index_uses_width_height_table_count(self):
        # 32x32 PNG with 16x16 frames has 4 frames (indices 0-3).
        png = make_png(32, 32, (0, 255, 0))
        self.assertAnimFails(
            {"animation": {"width": 16, "height": 16, "frames": [4]}},
            "out of range", png=png)

    def test_frame_entry_neither_int_nor_object_fails(self):
        for bad in ("x", 1.5, True, None, [1]):
            with self.subTest(bad=bad):
                self.assertAnimFails({"animation": {"frames": [bad]}}, "frames")

    def test_frame_index_wrong_type_fails(self):
        for bad in ("x", 1.5, True, None):
            with self.subTest(bad=bad):
                self.assertAnimFails(
                    {"animation": {"frames": [{"index": bad}]}}, "index")

    def test_frame_time_wrong_type_or_nonpositive_fails(self):
        for bad in ("fast", 1.5, True, None, 0, -1):
            with self.subTest(bad=bad):
                self.assertAnimFails(
                    {"animation": {"frames": [{"index": 0, "time": bad}]}},
                    "time")

    def test_frames_not_array_fails(self):
        self.assertAnimFails({"animation": {"frames": 5}}, "frames")
        self.assertAnimFails({"animation": {"frames": "x"}}, "frames")

    # --- width / height --------------------------------------------------

    def test_width_zero_or_noninteger_fails(self):
        for bad in (0, -1, "16", 16.0, True):
            with self.subTest(bad=bad):
                self.assertAnimFails({"animation": {"width": bad}}, "width")

    def test_width_not_dividing_png_fails(self):
        self.assertAnimFails({"animation": {"width": 5}}, "width", "divide")

    def test_height_zero_or_noninteger_fails(self):
        for bad in (0, -1, "16", 16.0, True):
            with self.subTest(bad=bad):
                self.assertAnimFails({"animation": {"height": bad}}, "height")

    def test_height_not_dividing_png_fails(self):
        self.assertAnimFails({"animation": {"height": 5}}, "height", "divide")

    # --- frametime / animation shape -------------------------------------

    def test_frametime_zero_negative_or_noninteger_fails(self):
        for bad in (0, -1, "fast", 1.5, True):
            with self.subTest(bad=bad):
                self.assertAnimFails({"animation": {"frametime": bad}},
                                     "frametime")

    def test_non_object_animation_fails(self):
        for bad in (5, "x", [], None):
            with self.subTest(bad=bad):
                self.assertAnimFails({"animation": bad}, "animation")

    def test_interpolate_nonboolean_fails(self):
        self.assertAnimFails({"animation": {"interpolate": "yes"}},
                             "interpolate")
        self.assertAnimFails({"animation": {"interpolate": 1}}, "interpolate")

    # --- valid shapes ------------------------------------------------------

    def test_valid_wiki_legal_passes(self):
        # 16x64 vertical strip: 4 square frames of 16x16 (smaller dimension).
        png = make_png(16, 64, (0, 0, 255))
        self.assertAnimPasses(
            {"animation": {"frametime": 2, "interpolate": True,
                           "frames": [0, 1, {"index": 2, "time": 5}, 3]}},
            png=png)

    def test_valid_width_height_table_passes(self):
        png = make_png(32, 32, (0, 255, 0))
        self.assertAnimPasses(
            {"animation": {"width": 16, "height": 16,
                           "frames": [0, 1, 2, 3, {"index": 0, "time": 10}]}},
            png=png)

    def test_valid_width_only_on_square_png_passes(self):
        self.assertAnimPasses({"animation": {"width": 8, "frames": [0, 1]}})

    def test_frame_object_missing_index_or_time_passes(self):
        # Missing index defaults to the entry's position; missing time to
        # frametime — neither is a failure the client would reject.
        png = make_png(16, 64, (0, 0, 255))
        self.assertAnimPasses(
            {"animation": {"frametime": 3,
                           "frames": [{"time": 3}, {"index": 2}, {}]}},
            png=png)

    def test_non_animated_mcmeta_passes(self):
        self.assertAnimPasses({"texture": {"blur": True}})
        self.assertAnimPasses({})
        self.assertAnimPasses({"animation": {}})
        self.assertAnimPasses({"animation": {"frametime": 1}})

    def test_orphan_mcmeta_still_type_checks_without_sibling(self):
        # No sibling PNG: dimension/range checks are skipped, not crashed on,
        # but type checks that need no dimensions still apply.
        self.assertAnimPasses({"animation": {"frametime": 1, "frames": [0]}},
                              png=False)
        self.assertAnimFails({"animation": {"frametime": -1}},
                             "frametime", png=False)

    def test_loose_bad_mcmeta_fails_and_valid_passes(self):
        bad = {self.PNG: make_png(16, 16, (255, 0, 0)),
               self.MCMETA: {"animation": {"frames": [99]}}}
        rc, out = run_validator_loose(bad)
        self.assertEqual(rc, 1, out)
        self.assertIn(self.MCMETA, out)

        good = {self.PNG: make_png(16, 64, (0, 0, 255)),
                self.MCMETA: {"animation": {
                    "frametime": 2,
                    "frames": [0, {"index": 1, "time": 3}]}}}
        rc, out = run_validator_loose(good)
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()

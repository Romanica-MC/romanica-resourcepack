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
  extension (namespace defaults to minecraft, "ns:path" overrides) and
  the client appends ".ogg" unconditionally, so a name that itself ends
  in ".ogg" (any case) resolves to a ".ogg.ogg" file (issue #88);
  {"name": ..., "type": "event"} names another sound event, not a file,
  and a sound entry's type is only "file" (the default) or "event". An
  "event" reference resolves against the target namespace's sounds.json
  when that file is in the pack; namespaces with no sounds.json in the
  pack define events elsewhere (issue #41). Entry volume/pitch are
  numbers, weight and attenuation_distance are integers (the latter
  cannot be 0 and must fit the signed 32-bit range), stream, preload
  and event-level replace are booleans, and event-level subtitle is a
  string (issues #53, #75).
  https://minecraft.wiki/w/Sounds.json
- PNG structure (issue #31): signature, chunk lengths within the data,
  per-chunk CRCs, IHDR first with non-zero width/height, IDAT present,
  IEND terminating the file with no trailing data.
- PNG IHDR fields + IDAT contents (issue #46, PNG spec IHDR): compression
  and filter bytes 0, interlace 0/1, color type one of 0/2/3/4/6 with a
  bit depth legal for that color type; concatenated IDAT inflates as one
  zlib stream to exactly the raw length for the geometry (incl. Adam7).
- PNG chunk semantics (issue #58, tests/test_png_chunk_semantics.py):
  unknown critical chunks rejected, PLTE at most once before IDAT (length
  a multiple of 3, required for color type 3), tRNS forbidden for the
  alpha color types 4 and 6.
- PNG IDAT consecutiveness (issue #64, tests/test_png_idat_consecutive.py):
  no chunk may appear between IDAT chunks (the IDATs are one contiguous
  sequence); a chunk after the final IDAT is not between IDATs.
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
  positive ints; an orphan .png.mcmeta (no sibling .png in the same pack)
  fails (issue #71, tests/test_orphan_png_mcmeta.py).
  https://minecraft.wiki/w/Resource_pack#Texture_animation
- PNG texture section (issues #109, #148): a .png.mcmeta "texture" object,
  when present, must be an object whose blur/clamp are booleans,
  mipmap_strategy is one of the enum strings auto/mean/cutout/
  strict_cutout/dark_cutout, and alpha_cutoff_bias is a number (int or
  float; bool is rejected) when present; checked independently of the
  animation section, so a texture-only file is validated too. Unknown
  keys inside texture are out of scope (consistent with animation).
  https://minecraft.wiki/w/Resource_pack
- Ogg stream semantics (issue #51, tests/test_ogg_stream_semantics.py):
  first packet is the >=30-byte Vorbis identification header, BOS only on
  page one, sequence numbers from 0 incrementing by one, constant serial,
  continued flag matching the previous page's final segment.
- Vorbis header packets (issue #63, tests/test_ogg_header_packets.py):
  packet 2 is the comment header (0x03 + "vorbis") and packet 3 the setup
  header (0x05 + "vorbis"); a stream ending before packet 3 is truncated.
<- Vorbis identification header fields (issue #70,
  tests/test_ogg_id_header_fields.py): version (uint32 LE at offset 7)
  is 0, channels (offset 11) and sample rate (uint32 LE at offset 12)
  are at least 1, and the framing bit (offset 29) has its LSB set.
- Entry names (issues #38/#48): per the Minecraft Wiki ResourceLocation spec,
  asset paths may only contain lowercase a-z, 0-9 and / . _ - ; uppercase,
  space, backslash or non-ASCII entry names are unaddressable by the Java
  client, and no segment may be empty, '.' or '..' (nor a leading slash) —
  the client only ever looks entries up by constructed paths such as
  assets/<namespace>/<path>. A single trailing slash on a directory entry
  is fine.
- items/, equipment/ and atlases/ JSON definitions (issue #86,
  tests/test_items_equipment_atlases.py): root/model/layers/sources
  shapes and per-type required fields are semantically checked, not
  just JSON well-formedness.
- Deep JSON nesting (issue #57): Python's recursive JSON scanner raises
  RecursionError on very deep arrays/objects; every decode site
  (check_entry, _parse_json feeding pack.mcmeta/sounds.json, and
  is_animated_mcmeta for .png.mcmeta) must report it as an invalid-JSON
  ERROR naming the file and continue with later entries, while moderately
  nested (~100 levels) JSON remains valid.
- Zip entry integrity (issue #43): a corrupt DEFLATED stream, a bad stored
  CRC-32, or an unsupported compression method (anything but STORED/DEFLATED,
  the only methods the Java client reads) must be a named ERROR with the
  usual summary — never a traceback that aborts the remaining entries/zips.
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


# 30-byte id header with field-valid values (issue #70: version 0 at
# offset 7, 2 channels at 11, 44100 Hz sample rate at 12, framing bit
# set at 29; blocksize byte 0xb8 at 28).
VORBIS_ID = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", 44100) + b"\x00" * 12 + b"\xb8\x01")

# Minimal well-formed comment header (issue #82: vendor length 0,
# comment count 0, framing byte 0x01).
VORBIS_COMMENT = (b"\x03vorbis" + struct.pack("<I", 0)
                  + struct.pack("<I", 0) + b"\x01")

# Minimal valid Vorbis stream: id + comment + setup header packets (issue #63).
# Final page carries EOS (0x04, issue #104).
OGG = make_ogg(
    make_ogg_page(VORBIS_ID),
    make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
    make_ogg_page(b"\x05vorbis" + b"\x00" * 10, header_type=0x04, seq=2))

# Same stream without EOS on the final page: the structural tests that
# append garbage after the final page use this so the structural error,
# not the issue #104 EOS error, is the first failure.
OGG_NO_EOS = make_ogg(
    make_ogg_page(VORBIS_ID),
    make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
    make_ogg_page(b"\x05vorbis" + b"\x00" * 10, header_type=0, seq=2))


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
            "assets/minecraft/items/foo.json": {
                "model": {"type": "minecraft:model",
                          "model": "minecraft:item/foo"}},
        })
        self.assertEqual(rc, 0, out)
        self.assertIn("feature floor", out)

    def test_min_format_at_feature_floor_does_not_warn(self):
        rc, out = run_validator({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/items/foo.json": {
                "model": {"type": "minecraft:model",
                          "model": "minecraft:item/foo"}},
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

    def test_name_with_ogg_suffix_needs_double_ogg_file(self):
        # Issue #88: the client appends ".ogg" unconditionally, so a
        # reference named "custom/play.ogg" resolves to
        # assets/minecraft/sounds/custom/play.ogg.ogg — never to play.ogg.
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json":
                {"custom.test": {"sounds": ["custom/play.ogg"]}},
            "assets/minecraft/sounds/custom/play.ogg": OGG,
        }, "custom/play.ogg",
            "assets/minecraft/sounds/custom/play.ogg.ogg")

    def test_name_with_ogg_suffix_passes_with_double_ogg_file(self):
        # Issue #88: the one arrangement the client would actually play.
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                "custom/play.ogg", {"name": "custom/play2.ogg"}]}},
            "assets/minecraft/sounds/custom/play.ogg.ogg": OGG,
            "assets/minecraft/sounds/custom/play2.ogg.ogg": OGG,
        })

    def test_uppercase_ogg_suffix_is_not_normalised_away(self):
        # Issue #88: "X.OGG"-style suffixes are not stripped either; the
        # client appends ".ogg" to the given name verbatim.
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json":
                {"custom.test": {"sounds": ["custom/play.OGG"]}},
            "assets/minecraft/sounds/custom/play.ogg": OGG,
        }, "assets/minecraft/sounds/custom/play.OGG.ogg")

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
        # The event entry names the defined entity.zombie.say event; no
        # .ogg is needed for the reference itself.
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {
                "entity.zombie.say": {"sounds": ["entity/zombie/say"]},
                "custom.test": {"sounds": [
                    {"name": "minecraft:entity.zombie.say", "type": "event"}]},
            },
            "assets/minecraft/sounds/entity/zombie/say.ogg": OGG,
        })

    def test_ghost_event_reference_fails(self):
        # Bare name defaults to the minecraft namespace, whose sounds.json
        # is this very file; ghost_event is defined nowhere in it.
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                {"name": "ghost_event", "type": "event"}]}},
        }, "ghost_event")
        # Namespaced reference whose target namespace's sounds.json is in
        # the pack but does not define the named event.
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                {"name": "mymod:ghost.event", "type": "event"}]}},
            "assets/mymod/sounds.json": {"mymod.event": {"sounds": ["mymod:custom/foo"]}},
            "assets/mymod/sounds/custom/foo.ogg": OGG,
        }, "ghost.event", "assets/mymod/sounds.json")

    def test_event_reference_into_namespace_without_sounds_json_passes(self):
        # No minecraft sounds.json in this pack: vanilla events are
        # defined elsewhere, so the reference cannot (and must not) fail.
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/mymod/sounds.json": {"custom.test": {"sounds": [
                {"name": "minecraft:entity.zombie.say", "type": "event"}]}},
        })
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                {"name": "otherns:some.event", "type": "event"}]}},
        })

    def test_event_reference_resolves_across_namespaces_in_pack(self):
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                {"name": "mymod:foo.event", "type": "event"}]}},
            "assets/mymod/sounds.json": {"foo.event": {"sounds": ["mymod:custom/foo"]}},
            "assets/mymod/sounds/custom/foo.ogg": OGG,
        })

    def test_event_entry_without_string_name_fails(self):
        for entry in ({"type": "event"}, {"name": 123, "type": "event"},
                      {"name": "", "type": "event"}):
            with self.subTest(entry=entry):
                self.assertFailsWith({
                    "pack.mcmeta": valid_pack(),
                    "assets/minecraft/sounds.json":
                        {"custom.test": {"sounds": [entry]}},
                }, "'name'")

    def test_bogus_entry_type_fails_even_when_ogg_present(self):
        for bad_type in ("bogus", 7):
            with self.subTest(bad_type=bad_type):
                self.assertFailsWith({
                    "pack.mcmeta": valid_pack(),
                    "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                        {"name": "stone", "type": bad_type}]}},
                    "assets/minecraft/sounds/stone.ogg": OGG,
                }, "type")

    def test_explicit_file_type_resolves_as_file(self):
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                {"name": "stone", "type": "file"}]}},
            "assets/minecraft/sounds/stone.ogg": OGG,
        })
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                {"name": "stone", "type": "file"}]}},
        }, "stone")

    def test_wrong_typed_entry_scalars_fail(self):
        # Issue #53: the .ogg resolves, so only the scalar type can fail
        # the entry. bool is not a number/integer, int is not a boolean.
        for field, bad in (("volume", "loud"), ("pitch", "high"),
                           ("volume", True), ("pitch", True),
                           ("weight", "heavy"), ("weight", 1.5),
                           ("weight", True), ("stream", "yes"),
                           ("stream", 1),
                           ("attenuation_distance", "far"),
                           ("attenuation_distance", 1.5),
                           ("attenuation_distance", True),
                           ("preload", "yes"), ("preload", 1)):
            with self.subTest(field=field, bad=bad):
                self.assertFailsWith({
                    "pack.mcmeta": valid_pack(),
                    "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                        {"name": "custom/present", field: bad}]}},
                    "assets/minecraft/sounds/custom/present.ogg": OGG,
                }, "sounds.json", "custom/present", f"'{field}'")

    def test_attenuation_distance_zero_and_out_of_range_fail(self):
        # Issue #75: wiki states attenuation_distance cannot be 0 and
        # exceeding the signed 32-bit integer limit fails the file.
        # Negative in-range values are out of scope (matching #53).
        for bad, needle in ((0, "cannot be 0"),
                            (2147483648, "32-bit"),
                            (-2147483649, "32-bit")):
            with self.subTest(bad=bad):
                self.assertFailsWith({
                    "pack.mcmeta": valid_pack(),
                    "assets/minecraft/sounds.json": {"custom.test": {"sounds": [
                        {"name": "custom/present",
                         "attenuation_distance": bad}]}},
                    "assets/minecraft/sounds/custom/present.ogg": OGG,
                }, "sounds.json", "custom/present",
                    "'attenuation_distance'", needle)

    def test_wrong_typed_event_scalars_fail(self):
        for field, bad in (("replace", "yes"), ("replace", 1),
                           ("subtitle", 123), ("subtitle", True)):
            with self.subTest(field=field, bad=bad):
                self.assertFailsWith({
                    "pack.mcmeta": valid_pack(),
                    "assets/minecraft/sounds.json": {"custom.test": {
                        field: bad, "sounds": ["custom/present"]}},
                    "assets/minecraft/sounds/custom/present.ogg": OGG,
                }, "sounds.json", f"'{field}'")

    def test_correctly_typed_scalars_pass(self):
        # JSON numbers may be int or float where the spec says number.
        self.assertPasses({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {"custom.test": {
                "replace": False,
                "subtitle": "subtitles.custom.test",
                "sounds": [
                    {"name": "custom/present", "volume": 1, "pitch": 0.5,
                     "weight": 2, "stream": True,
                     "attenuation_distance": 16, "preload": True},
                    {"name": "custom/present2", "volume": 1.5, "pitch": 2,
                     "weight": 1, "stream": False,
                     "attenuation_distance": 2147483647, "preload": False},
                ]}},
            "assets/minecraft/sounds/custom/present.ogg": OGG,
            "assets/minecraft/sounds/custom/present2.ogg": OGG,
        })

    def test_wrong_typed_scalar_on_event_entry_fails(self):
        # Scalars are checked on dict entries before the type:event
        # branch resolves the referenced event.
        self.assertFailsWith({
            "pack.mcmeta": valid_pack(),
            "assets/minecraft/sounds.json": {
                "entity.zombie.say": {"sounds": ["entity/zombie/say"]},
                "custom.test": {"sounds": [
                    {"name": "minecraft:entity.zombie.say", "type": "event",
                     "pitch": "high"}]},
            },
            "assets/minecraft/sounds/entity/zombie/say.ogg": OGG,
        }, "'pitch'")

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
            ("thing_n.png.mcmeta", b'{"texture":{}}'),         # PBR companion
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
        pbr_total = infos["thing_n.png"].compress_size + infos["thing_n.png.mcmeta"].compress_size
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

    # --- IHDR fields / IDAT contents (issue #46) ---

    def make_custom_png(self, *, w=8, h=8, bit_depth=8, color_type=2,
                        compression=0, filter_=0, interlace=0,
                        idat_payloads=None, raw=None):
        """PNG with correct CRCs but caller-chosen IHDR fields / IDAT data.
        Default raw is only correct for the default 8-bit RGB geometry."""
        def chunk(kind, payload):
            return struct.pack(">I", len(payload)) + kind + payload + struct.pack(
                ">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", w, h, bit_depth, color_type,
                           compression, filter_, interlace)
        if idat_payloads is None:
            if raw is None:
                raw = (b"\x00" + b"\x01\x02\x03" * w) * h
            idat_payloads = [zlib.compress(raw)]
        out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
        for payload in idat_payloads:
            out += chunk(b"IDAT", payload)
        return out + chunk(b"IEND", b"")

    def test_ihdr_compression_1_fails(self):
        self.assertPngFails(self.make_custom_png(compression=1), "IHDR", "compression")

    def test_ihdr_filter_1_fails(self):
        self.assertPngFails(self.make_custom_png(filter_=1), "IHDR", "filter")

    def test_ihdr_interlace_2_fails(self):
        self.assertPngFails(self.make_custom_png(interlace=2), "IHDR", "interlace")

    def test_ihdr_bad_color_types_fail(self):
        for ct in (1, 5):
            with self.subTest(color_type=ct):
                self.assertPngFails(self.make_custom_png(color_type=ct),
                                    "IHDR", "color type")

    def test_ihdr_bit_depth_3_fails(self):
        self.assertPngFails(self.make_custom_png(bit_depth=3), "IHDR", "bit depth")

    def test_ihdr_bit_depth16_indexed_fails(self):
        self.assertPngFails(self.make_custom_png(bit_depth=16, color_type=3),
                            "IHDR", "bit depth")

    def test_idat_not_zlib_fails(self):
        self.assertPngFails(
            self.make_custom_png(idat_payloads=[b"not a zlib stream at all"]),
            "IDAT", "zlib")

    def test_idat_wrong_scanline_length_fails(self):
        self.assertPngFails(self.make_custom_png(raw=b"\x00\x01\x02\x03"),
                            "IDAT", "inflated length")

    def test_idat_too_long_fails(self):
        raw = (b"\x00" + b"\x01\x02\x03" * 8) * 8 + b"\x00"
        self.assertPngFails(self.make_custom_png(raw=raw), "IDAT", "inflated length")

    def test_empty_idat_fails(self):
        self.assertPngFails(self.make_custom_png(idat_payloads=[b""]), "IDAT")

    def test_truncated_zlib_fails(self):
        good = zlib.compress((b"\x00" + b"\x01\x02\x03" * 8) * 8)
        self.assertPngFails(
            self.make_custom_png(idat_payloads=[good[:len(good) // 2]]),
            "IDAT", "zlib")

    def test_valid_split_across_two_idat_chunks_passes(self):
        compressed = zlib.compress((b"\x00" + b"\x01\x02\x03" * 8) * 8)
        mid = len(compressed) // 2
        self.assertPngPasses(self.make_custom_png(
            idat_payloads=[compressed[:mid], compressed[mid:]]))

    def test_valid_bit_depth1_grayscale_passes(self):
        # 8 px at 1 bit = 1 data byte per scanline (+ filter byte).
        self.assertPngPasses(self.make_custom_png(
            bit_depth=1, color_type=0, raw=(b"\x00\xff") * 8))

    def test_valid_bit_depth16_rgba_passes(self):
        # 8 px * 4 channels * 2 bytes = 64 data bytes per scanline.
        self.assertPngPasses(self.make_custom_png(
            bit_depth=16, color_type=6, raw=(b"\x00" + b"\x00\xff" * 32) * 8))

    def test_valid_interlaced_adam7_passes(self):
        # 8x8 Adam7 pass sizes (w,h): (1,1) (1,1) (2,1) (2,2) (4,2) (4,4)
        # (8,4) -> 207 raw bytes, vs 200 non-interlaced.
        raw = b"".join((b"\x00" + b"\x01\x02\x03" * pw) * ph for pw, ph in
                       ((1, 1), (1, 1), (2, 1), (2, 2), (4, 2), (4, 4), (8, 4)))
        self.assertEqual(len(raw), 207)
        self.assertPngPasses(self.make_custom_png(interlace=1, raw=raw))

    def test_valid_large_png_passes(self):
        # Inflated size (196,864 bytes) spans several bounded inflate
        # chunks — guards against dropping data between chunks.
        raw = (b"\x00" + b"\x01\x02\x03" * 256) * 256
        self.assertPngPasses(self.make_custom_png(w=256, h=256, raw=raw))

    def test_interlaced_flag_with_noninterlaced_length_fails(self):
        raw = (b"\x00" + b"\x01\x02\x03" * 8) * 8  # 200 bytes, Adam7 needs 207
        self.assertPngFails(self.make_custom_png(interlace=1, raw=raw),
                            "IDAT", "inflated length")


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

    def test_valid_ogg_passes(self):
        self.assertOggPasses(OGG)

    def test_valid_multi_page_passes(self):
        self.assertOggPasses(make_ogg(
            make_ogg_page(VORBIS_ID),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1),
            make_ogg_page(b"\x05vorbis" + b"\x00" * 10, header_type=0, seq=2),
            make_ogg_page(b"audio packet", header_type=0x04, seq=3)))

    def test_valid_empty_body_page_passes(self):
        # Empty-body page is valid as a later page; the first page must
        # still carry the Vorbis identification header (issue #51), and
        # the comment/setup header packets must still follow (issue #63).
        self.assertOggPasses(make_ogg(
            make_ogg_page(VORBIS_ID),
            make_ogg_page(b"", header_type=0, seq=1),
            make_ogg_page(VORBIS_COMMENT, header_type=0, seq=2),
            make_ogg_page(b"\x05vorbis" + b"\x00" * 10, header_type=0x04, seq=3)))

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
        self.assertOggFails(OGG_NO_EOS + b"X" * 30, "OggS")

    def test_trailing_data_after_final_page_fails(self):
        self.assertOggFails(OGG_NO_EOS + b"junk", "truncated")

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
        # but the orphan itself is reported (issue #71) and type checks that
        # need no dimensions still apply. See tests/test_orphan_png_mcmeta.py.
        self.assertAnimFails({"animation": {"frametime": 1, "frames": [0]}},
                             "orphan", png=False)
        self.assertAnimFails({"animation": {"frametime": -1}},
                             "frametime", "orphan", png=False)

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


class PngMcmetaTextureTest(unittest.TestCase):
    """Semantically invalid .png.mcmeta texture metadata (issues #109, #148).

    The texture section (blur/clamp booleans, mipmap_strategy enum string,
    alpha_cutoff_bias number) is checked independently of the animation
    section, so a texture-only file (no "animation" key) must not skip
    validation.
    """

    PNG = "assets/minecraft/textures/test.png"
    MCMETA = PNG + ".mcmeta"

    def run_mcmeta(self, mcmeta, png=None):
        entries = {"pack.mcmeta": valid_pack(), self.MCMETA: mcmeta}
        if png is not False:
            entries[self.PNG] = make_png(16, 16, (255, 0, 0)) if png is None else png
        return run_validator(entries)

    def assertTextureFails(self, mcmeta, *needles, png=None):
        rc, out = self.run_mcmeta(mcmeta, png=png)
        self.assertEqual(rc, 1, out)
        self.assertIn(self.MCMETA, out)
        self.assertNotIn("Traceback", out)
        for n in needles:
            self.assertIn(n, out)

    def assertTexturePasses(self, mcmeta, png=None):
        rc, out = self.run_mcmeta(mcmeta, png=png)
        self.assertEqual(rc, 0, out)

    # --- texture shape -----------------------------------------------------

    def test_non_object_texture_fails(self):
        for bad in ("yes", 5, [], None, True):
            with self.subTest(bad=bad):
                self.assertTextureFails({"texture": bad}, "texture")

    # --- blur / clamp types --------------------------------------------------

    def test_blur_nonboolean_fails(self):
        for bad in ("yes", 1, 0, 1.5, None, [], {}):
            with self.subTest(bad=bad):
                self.assertTextureFails(
                    {"texture": {"blur": bad}}, "texture.blur")

    def test_clamp_nonboolean_fails(self):
        for bad in ("yes", 1, 0, 1.5, None, [], {}):
            with self.subTest(bad=bad):
                self.assertTextureFails(
                    {"texture": {"clamp": bad}}, "texture.clamp")

    def test_blur_and_clamp_both_wrong_report_both(self):
        self.assertTextureFails(
            {"texture": {"blur": "yes", "clamp": 1}},
            "texture.blur", "texture.clamp")

    # --- mipmap_strategy / alpha_cutoff_bias types (issue #148) -------------

    MIPMAP_STRATEGIES = ("auto", "mean", "cutout", "strict_cutout", "dark_cutout")

    def test_mipmap_strategy_non_string_fails(self):
        for bad in (5, 1.5, True, None, [], {}):
            with self.subTest(bad=bad):
                self.assertTextureFails(
                    {"texture": {"mipmap_strategy": bad}},
                    "texture.mipmap_strategy")

    def test_mipmap_strategy_unknown_value_fails(self):
        for bad in ("bogus", "", "AUTO", "strict-cutout", "auto "):
            with self.subTest(bad=bad):
                self.assertTextureFails(
                    {"texture": {"mipmap_strategy": bad}},
                    "texture.mipmap_strategy")

    def test_alpha_cutoff_bias_non_number_fails(self):
        for bad in ("x", True, False, None, [], {}):
            with self.subTest(bad=bad):
                self.assertTextureFails(
                    {"texture": {"alpha_cutoff_bias": bad}},
                    "texture.alpha_cutoff_bias")

    def test_mipmap_strategy_and_alpha_cutoff_bias_both_wrong_report_both(self):
        self.assertTextureFails(
            {"texture": {"mipmap_strategy": "bogus", "alpha_cutoff_bias": "x"}},
            "texture.mipmap_strategy", "texture.alpha_cutoff_bias")

    def test_valid_mipmap_strategy_and_alpha_cutoff_bias_pass(self):
        for strategy in self.MIPMAP_STRATEGIES:
            with self.subTest(strategy=strategy):
                self.assertTexturePasses(
                    {"texture": {"mipmap_strategy": strategy}})
        for good in (0, 1, -1, 2, 0.5, -0.25):
            with self.subTest(bias=good):
                self.assertTexturePasses(
                    {"texture": {"alpha_cutoff_bias": good}})
        self.assertTexturePasses(
            {"texture": {"mipmap_strategy": "strict_cutout",
                         "alpha_cutoff_bias": 0.5}})

    # --- independence from the animation branch ------------------------------

    def test_texture_only_file_is_validated_without_animation(self):
        # No "animation" key: validation must still fire (the pre-fix
        # `if "animation" not in parsed: continue` skipped these files).
        self.assertTextureFails({"texture": {"blur": 1}}, "texture.blur")

    def test_bad_texture_fails_alongside_valid_animation(self):
        self.assertTextureFails(
            {"animation": {"frametime": 1, "frames": [0]},
             "texture": {"clamp": "no"}},
            "texture.clamp")

    def test_bad_texture_and_bad_animation_both_reported(self):
        self.assertTextureFails(
            {"animation": {"frametime": -1},
             "texture": {"blur": 1}},
            "texture.blur", "frametime")

    def test_bad_texture_still_reported_on_orphan(self):
        self.assertTextureFails(
            {"texture": {"blur": 1}},
            "texture.blur", "orphan", png=False)

    # --- valid shapes ----------------------------------------------------------

    def test_valid_texture_shapes_pass(self):
        for good in ({"texture": {"blur": True}},
                     {"texture": {"clamp": False}},
                     {"texture": {"blur": True, "clamp": False}},
                     {"texture": {"blur": False, "clamp": True}},
                     {"texture": {}}):
            with self.subTest(good=good):
                self.assertTexturePasses(good)

    def test_valid_texture_alongside_animation_passes(self):
        self.assertTexturePasses(
            {"animation": {"frametime": 1, "frames": [0]},
             "texture": {"blur": True, "clamp": True}})

    def test_no_texture_section_passes(self):
        self.assertTexturePasses({})
        self.assertTexturePasses({"animation": {"frametime": 1}})

    def test_unknown_texture_key_is_out_of_scope(self):
        # Consistent with the animation pass: unknown keys are ignored.
        self.assertTexturePasses({"texture": {"blur": True, "bogus": 1}})

    # --- loose tree --------------------------------------------------------------

    def test_loose_bad_texture_fails_and_valid_passes(self):
        bad = {self.PNG: make_png(16, 16, (255, 0, 0)),
               self.MCMETA: {"texture": {"clamp": 1}}}
        rc, out = run_validator_loose(bad)
        self.assertEqual(rc, 1, out)
        self.assertIn(self.MCMETA, out)
        self.assertIn("texture.clamp", out)

        good = {self.PNG: make_png(16, 16, (255, 0, 0)),
                self.MCMETA: {"texture": {"blur": True, "clamp": False}}}
        rc, out = run_validator_loose(good)
        self.assertEqual(rc, 0, out)


class EntryNameTest(unittest.TestCase):
    """Zip entry names the Java client can never address must fail (issue #38).

    A resource location path may only contain lowercase a-z, 0-9 and / . _ -;
    an uppercase letter, a space, a backslash separator or a non-ASCII
    character makes the entry unloadable (silent missing texture).
    """

    def run_entries(self, extra_names):
        png = make_png(8, 8, (1, 2, 3))
        with tempfile.TemporaryDirectory() as td:
            with zipfile.ZipFile(Path(td) / "pack.zip", "w") as zf:
                zf.writestr("pack.mcmeta", PACK_MCMETA)
                for name in extra_names:
                    if "\\" in name:
                        # ZipInfo/writestr and ZipFile reading fold OS separators
                        # to "/" (on Windows), so overwrite .filename after
                        # construction to plant raw backslash bytes in the header.
                        info = zipfile.ZipInfo(name.replace("\\", "/"))
                        info.filename = name
                        zf.writestr(info, png)
                    else:
                        zf.writestr(name, png)
            result = run_validator_dir(td)
        return result.returncode, result.stdout + result.stderr

    def assertRejectedNaming(self, entry):
        rc, out = self.run_entries([entry])
        self.assertEqual(rc, 1, f"expected exit 1 for {entry!r}:\n{out}")
        self.assertIn(entry, out)
        self.assertIn("invalid zip entry name", out)

    def test_uppercase_entry_rejected(self):
        self.assertRejectedNaming("assets/minecraft/textures/block/BadName.png")

    def test_space_entry_rejected(self):
        self.assertRejectedNaming("assets/minecraft/textures/block/bad name.png")

    def test_backslash_entry_rejected(self):
        self.assertRejectedNaming("assets\\minecraft\\textures\\block\\x.png")

    def test_non_ascii_entry_rejected(self):
        self.assertRejectedNaming("assets/minecraft/textures/block/café.png")

    def test_lowercase_names_accepted(self):
        rc, out = self.run_entries([
            "assets/minecraft/textures/block/good_name-1.0.png",
            "assets/minecraft/textures/block/a0.png",
        ])
        self.assertEqual(rc, 0, f"expected exit 0:\n{out}")


class EntryNameSegmentTest(unittest.TestCase):
    """Absolute / empty-segment / dot-segment zip entry names must fail (#48).

    The charset check for #38 is necessary but not sufficient: the Java
    client looks entries up by constructed paths such as
    assets/<namespace>/<path>, so a stored name with a leading slash, an
    empty segment (double slash), or a '.' / '..' segment can never be
    matched and is a silent dead entry. All of these names satisfy the
    [a-z0-9_.-/]+ charset fullmatch, so segment structure must be checked
    in addition.
    """

    BAD_NAMES = [
        "../evil.png",
        "assets/minecraft/../../evil.png",
        "/pack.mcmeta",
        "assets//x.png",
        "./assets/x.png",
        "assets/minecraft/textures/block/./stone.png",
        "assets/minecraft/textures/block/../stone.png",
        "assets//block/",  # directory entry, but with an empty segment
    ]

    def run_entries(self, extra_names):
        png = make_png(8, 8, (1, 2, 3))
        with tempfile.TemporaryDirectory() as td:
            with zipfile.ZipFile(Path(td) / "pack.zip", "w") as zf:
                zf.writestr("pack.mcmeta", PACK_MCMETA)
                for name in extra_names:
                    if name.endswith("/"):
                        data = b""  # directory entry
                    elif name.endswith(".mcmeta"):
                        data = PACK_MCMETA
                    else:
                        data = png
                    # Plant the raw stored name: ZipInfo/writestr may
                    # normalise leading "/" or "./" prefixes.
                    info = zipfile.ZipInfo(name)
                    info.filename = name
                    zf.writestr(info, data)
            result = run_validator_dir(td)
        return result.returncode, result.stdout + result.stderr

    def test_absolute_and_dot_segment_entries_rejected(self):
        for entry in self.BAD_NAMES:
            with self.subTest(entry=entry):
                rc, out = self.run_entries([entry])
                self.assertEqual(rc, 1, f"expected exit 1 for {entry!r}:\n{out}")
                self.assertIn(entry, out)
                self.assertIn("invalid zip entry name", out)

    def test_plain_names_accepted(self):
        rc, out = self.run_entries([
            "assets/minecraft/textures/block/good_name-1.0.png",
            "assets/minecraft/textures/block/a0.png",
        ])
        self.assertEqual(rc, 0, f"expected exit 0:\n{out}")

    def test_directory_entry_trailing_slash_accepted(self):
        rc, out = self.run_entries(["assets/minecraft/textures/block/"])
        self.assertEqual(rc, 0, f"expected exit 0:\n{out}")


class DuplicateEntryTest(unittest.TestCase):
    """The same entry name stored twice must fail (issue #27).

    Which copy a Minecraft client loads is loader-dependent, so a pack with
    duplicate names must never validate clean.
    """

    def run_entries(self, entries):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "pack.zip", entries)
            result = run_validator_dir(td)
        return result.returncode, result.stdout + result.stderr

    def test_duplicate_entry_name_rejected(self):
        name = "assets/minecraft/textures/block/dup.png"
        rc, out = self.run_entries([
            ("pack.mcmeta", PACK_MCMETA),
            (name, make_png(8, 8, (255, 0, 0))),
            (name, make_png(8, 8, (0, 0, 255))),
        ])
        self.assertEqual(rc, 1, out)
        self.assertIn(name, out)
        self.assertIn("duplicate zip entry", out)
        self.assertIn("1 error(s)", out)

    def test_unique_entries_pass(self):
        rc, out = self.run_entries([
            ("pack.mcmeta", PACK_MCMETA),
            ("assets/minecraft/textures/block/a.png", make_png(8, 8, (255, 0, 0))),
            ("assets/minecraft/textures/block/b.png", make_png(8, 8, (0, 0, 255))),
        ])
        self.assertEqual(rc, 0, out)


class DeepJsonTest(unittest.TestCase):
    """Deeply nested JSON must fail as an ERROR, not abort (issue #57).

    Python's recursive JSON scanner raises RecursionError on very deep
    input. check_entry reports it as invalid JSON; _parse_json (feeding
    the pack.mcmeta and sounds.json checks) and is_animated_mcmeta must
    swallow it too, since they re-parse entries check_entry already saw.
    """

    @staticmethod
    def nested_array(depth=10000):
        return ("[" * depth + "1" + "]" * depth).encode()

    @staticmethod
    def nested_object(depth=5000):
        return ('{"a":' * depth + "1" + "}" * depth).encode()

    def run_entries(self, entries):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td) / "pack.zip", entries)
            return run_validator_dir(td)

    def assert_error_naming(self, result, *names):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        error_lines = [line for line in result.stdout.splitlines()
                       if line.startswith("ERROR:")]
        for name in names:
            self.assertTrue(
                any(name in line for line in error_lines),
                f"expected an ERROR line naming {name}:\n{result.stdout}")
        return error_lines

    def test_deep_array_in_regular_json_fails(self):
        result = self.run_entries([
            ("pack.mcmeta", PACK_MCMETA),
            ("assets/minecraft/items/deep.json", self.nested_array()),
        ])
        self.assert_error_naming(result, "assets/minecraft/items/deep.json")

    def test_deep_object_in_png_mcmeta_fails(self):
        result = self.run_entries([
            ("pack.mcmeta", PACK_MCMETA),
            ("assets/minecraft/textures/deep.png.mcmeta", self.nested_object()),
        ])
        # Reported once by check_entry; is_animated_mcmeta must not
        # re-raise (or double-report) when it re-parses the same entry.
        error_lines = self.assert_error_naming(
            result, "assets/minecraft/textures/deep.png.mcmeta")
        self.assertEqual(len(error_lines), 1, result.stdout)

    def test_deep_pack_mcmeta_fails(self):
        result = self.run_entries([("pack.mcmeta", self.nested_array())])
        # Reported once by check_entry; check_pack_mcmeta's _parse_json
        # must not re-raise when it re-parses pack.mcmeta.
        error_lines = self.assert_error_naming(result, "pack.mcmeta")
        self.assertEqual(len(error_lines), 1, result.stdout)

    def test_deep_sounds_json_fails(self):
        result = self.run_entries([
            ("pack.mcmeta", PACK_MCMETA),
            ("assets/minecraft/sounds.json", self.nested_array()),
        ])
        # check_sounds re-parses via _parse_json after check_entry.
        error_lines = self.assert_error_naming(
            result, "assets/minecraft/sounds.json")
        self.assertEqual(len(error_lines), 1, result.stdout)

    def test_deep_entry_does_not_mask_second_error(self):
        result = self.run_entries([
            ("pack.mcmeta", PACK_MCMETA),
            ("assets/minecraft/items/deep.json", self.nested_array()),
            ("assets/minecraft/textures/bad.png", b"not a png"),
        ])
        error_lines = self.assert_error_naming(
            result, "assets/minecraft/items/deep.json", "bad.png")
        self.assertEqual(len(error_lines), 2, result.stdout)

    def test_deep_loose_json_fails(self):
        rc, out = run_validator_loose({
            "assets/minecraft/items/loose_deep.json": self.nested_array()})
        self.assertEqual(rc, 1, out)
        self.assertIn("loose_deep.json", out)
        self.assertIn("ERROR:", out)
        self.assertNotIn("Traceback", out)

    def test_moderately_nested_json_passes(self):
        # Outside items/ (issue #86): a nested-array JSON document is
        # legitimately parseable JSON there; under items/ it would now
        # also fail the root-object definition check.
        result = self.run_entries([
            ("pack.mcmeta", PACK_MCMETA),
            ("assets/minecraft/moderate.json", self.nested_array(100)),
        ])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)


CORRUPTIBLE = "assets/minecraft/data.txt"
CORRUPTIBLE_PAYLOAD = b"hello romanica corrupt me " * 200


def _zip_info(path, filename):
    with zipfile.ZipFile(path) as zf:
        return {i.filename: i for i in zf.infolist()}[filename]


def _central_dir_offset(data, info):
    pos = 0
    while True:
        idx = data.find(b"PK\x01\x02", pos)
        if idx == -1:
            raise AssertionError("central directory entry not found")
        local_off, = struct.unpack_from("<I", data, idx + 42)
        if local_off == info.header_offset:
            return idx
        pos = idx + 4


def corrupt_deflated_stream(path, filename):
    data = bytearray(Path(path).read_bytes())
    info = _zip_info(path, filename)
    nlen, elen = struct.unpack_from("<HH", data, info.header_offset + 26)
    start = info.header_offset + 30 + nlen + elen
    mid = start + info.compress_size // 2
    for i in range(mid, min(mid + 8, start + info.compress_size)):
        data[i] ^= 0xFF
    Path(path).write_bytes(bytes(data))


def rewrite_compression_method(path, filename, method):
    data = bytearray(Path(path).read_bytes())
    info = _zip_info(path, filename)
    struct.pack_into("<H", data, info.header_offset + 8, method)
    struct.pack_into("<H", data, _central_dir_offset(data, info) + 10, method)
    Path(path).write_bytes(bytes(data))


def corrupt_stored_crc(path, filename):
    data = bytearray(Path(path).read_bytes())
    idx = _central_dir_offset(data, _zip_info(path, filename))
    crc, = struct.unpack_from("<I", data, idx + 16)
    struct.pack_into("<I", data, idx + 16, crc ^ 0xFFFFFFFF)
    Path(path).write_bytes(bytes(data))


class ZipEntryIntegrityTest(unittest.TestCase):
    """Corrupt/unsupported zip entries are named ERRORs, never a crash (#43)."""

    def assertZipFails(self, result, *needles):
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn("ERROR:", result.stdout)
        self.assertNotIn("Traceback", out)
        self.assertIn("error(s)", result.stdout)  # summary still printed
        for n in needles:
            self.assertIn(n, result.stdout)

    def run_mutated(self, mutate):
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "pack.zip"
            write_zip(zpath, [
                ("pack.mcmeta", PACK_MCMETA),
                (CORRUPTIBLE, CORRUPTIBLE_PAYLOAD),
                ("bad.png", b"this is not a png"),
            ])
            mutate(zpath, CORRUPTIBLE)
            return run_validator_dir(td)

    def test_corrupt_deflated_entry_stream(self):
        result = self.run_mutated(corrupt_deflated_stream)
        # bad.png after the corrupt entry is still reported: the run continues.
        self.assertZipFails(result, CORRUPTIBLE, "corrupt or unreadable", "bad.png")

    def test_bad_crc32_entry(self):
        result = self.run_mutated(corrupt_stored_crc)
        self.assertZipFails(result, CORRUPTIBLE, "Bad CRC-32")

    def test_unsupported_method_99(self):
        result = self.run_mutated(
            lambda p, n: rewrite_compression_method(p, n, 99))
        self.assertZipFails(result, CORRUPTIBLE,
                            "unsupported compression method", "99")

    def test_bzip2_entry_is_unsupported(self):
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "pack.zip"
            try:
                with zipfile.ZipFile(zpath, "w") as zf:
                    zf.writestr("pack.mcmeta", PACK_MCMETA,
                                compress_type=zipfile.ZIP_DEFLATED)
                    zf.writestr(CORRUPTIBLE, CORRUPTIBLE_PAYLOAD,
                                compress_type=zipfile.ZIP_BZIP2)
            except (RuntimeError, OSError) as e:
                self.skipTest(f"bzip2 unavailable in this Python build: {e}")
            result = run_validator_dir(td)
        self.assertZipFails(result, CORRUPTIBLE,
                            "unsupported compression method",
                            str(zipfile.ZIP_BZIP2))

    def test_stored_entry_passes(self):
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "pack.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("pack.mcmeta", PACK_MCMETA,
                            compress_type=zipfile.ZIP_STORED)
                zf.writestr(CORRUPTIBLE, CORRUPTIBLE_PAYLOAD,
                            compress_type=zipfile.ZIP_STORED)
            result = run_validator_dir(td)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertNotIn("Traceback", out)

    def test_valid_zip_after_corrupt_zip_still_reported(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "a_bad.zip"
            good = Path(td) / "z_good.zip"
            entries = [("pack.mcmeta", PACK_MCMETA),
                       (CORRUPTIBLE, CORRUPTIBLE_PAYLOAD)]
            write_zip(bad, entries)
            write_zip(good, entries)
            corrupt_deflated_stream(bad, CORRUPTIBLE)
            result = run_validator_dir(td)
        self.assertZipFails(result, CORRUPTIBLE, "z_good.zip",
                            "size budget for z_good.zip", "2 zip(s)")


if __name__ == "__main__":
    unittest.main()

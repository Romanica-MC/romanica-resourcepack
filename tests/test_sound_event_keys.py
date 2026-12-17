#!/usr/bin/env python3
"""Planted-fixture reproduction for issue #97 (sounds.json event keys).

check_sounds in scripts/validate_packs.py validates event bodies and
resolves entry references, but never checks the top-level sound event
keys themselves. The client registers each key as a ResourceLocation
(optional namespace + path; namespace charset [a-z0-9_.-], path charset
[a-z0-9_./-]), so a key the client can never register is dead
configuration that silently never plays.

Every fixture below references a valid in-pack .ogg, so the event key
is the only possible defect: invalid keys must exit 1 naming the key,
and the valid controls (bare "e", "other:x", "a/b",
"mod_1:event-2.name") must keep passing exit 0. File-entry "name"
values are out of scope (issue #97): they already fail via resolution
when unresolvable.

Run: python -m unittest tests.test_sound_event_keys -v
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

PACK_MCMETA = json.dumps({"pack": {
    "description": "Romanica Texture Pack v2.0.10",
    "pack_format": 97,
    "min_format": [46, 0],
    "max_format": [97, 1],
    "supported_formats": {"min_inclusive": 46, "max_inclusive": 97},
}}).encode()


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


def make_ogg_page(body=b"test", *, header_type=2, seq=0):
    if body:
        segments = [len(body)]
    else:
        segments = []
    header = (b"OggS" + bytes([0, header_type]) + struct.pack("<q", 0)
              + struct.pack("<I", 1) + struct.pack("<I", seq)
              + struct.pack("<I", 0) + bytes([len(segments)])
              + bytes(segments))
    page = bytearray(header + body)
    page[22:26] = struct.pack("<I", ogg_crc(bytes(page)))
    return bytes(page)


VORBIS_ID = (b"\x01vorbis" + struct.pack("<I", 0) + bytes([2])
             + struct.pack("<I", 44100) + b"\x00" * 12 + b"\xb8\x01")

# Minimal well-formed comment header (issue #82: vendor length 0,
# comment count 0, framing byte 0x01).
VORBIS_COMMENT = (b"\x03vorbis" + struct.pack("<I", 0)
                  + struct.pack("<I", 0) + b"\x01")

# Final page carries EOS (0x04, issue #104).
OGG = (make_ogg_page(VORBIS_ID)
       + make_ogg_page(VORBIS_COMMENT, header_type=0, seq=1)
       + make_ogg_page(b"\x05vorbis" + b"\x00" * 10, header_type=0x04, seq=2))

SOUNDS = "assets/minecraft/sounds.json"
OGG_PATH = "assets/minecraft/sounds/custom/present.ogg"


def sounds_with_key(key):
    return {key: {"sounds": ["custom/present"]}}


def run_zip(entries):
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "pack.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
            for name, data in entries.items():
                if isinstance(data, (dict, list)):
                    data = json.dumps(data)
                if isinstance(data, str):
                    data = data.encode()
                zf.writestr(name, data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


def run_loose(entries):
    """Loose tree plus a minimal valid zip so the validator has a zip."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with zipfile.ZipFile(root / "pack.zip", "w") as zf:
            zf.writestr("pack.mcmeta", PACK_MCMETA)
        for rel, data in entries.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, (dict, list)):
                data = json.dumps(data)
            if isinstance(data, str):
                data = data.encode()
            p.write_bytes(data)
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR), td],
            capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout + proc.stderr


class SoundEventKeyTests(unittest.TestCase):
    def assertKeyFails(self, rc_out, key, label):
        rc, out = rc_out
        self.assertEqual(rc, 1, f"{label}: expected exit 1, got {rc}:\n{out}")
        self.assertIn(repr(key), out)
        self.assertNotIn("Traceback", out)

    def assertPasses(self, rc_out, label):
        rc, out = rc_out
        self.assertEqual(rc, 0, f"{label}: expected exit 0, got {rc}:\n{out}")

    # --- controls: valid ResourceLocation keys must keep passing ---

    def test_valid_keys_pass(self):
        for key in ("e", "other:x", "a/b", "mod_1:event-2.name",
                    "entity.zombie.say", "custom.test",
                    "a.b-c_d/e", "123:456"):
            with self.subTest(key=key):
                self.assertPasses(
                    run_zip({SOUNDS: sounds_with_key(key), OGG_PATH: OGG}),
                    f"valid key {key!r}")

    # --- issue #97 planted fixtures: invalid keys in a zip ---

    def test_invalid_keys_fail(self):
        for key in ("E", "other:E", ":x", "a:b:c", "a b", "a\\b",
                    "", "a:", "Other:x", "a:x y", "é"):
            with self.subTest(key=key):
                self.assertKeyFails(
                    run_zip({SOUNDS: sounds_with_key(key), OGG_PATH: OGG}),
                    key, f"invalid key {key!r}")

    def test_invalid_key_referenced_via_event_entry_still_fails(self):
        # Referencing the invalid key back via type:event makes the
        # validator's own ghost-reference check consider it consistent;
        # the key check itself must still fail the pack.
        key = "E"
        sounds = {
            key: {"sounds": ["custom/present"]},
            "custom.test": {"sounds": [
                {"name": key, "type": "event"}]},
        }
        self.assertKeyFails(
            run_zip({SOUNDS: sounds, OGG_PATH: OGG}),
            key, "invalid key referenced via type:event")

    # --- issue #97 planted fixture: invalid key in the loose tree ---

    def test_loose_invalid_key_fails(self):
        self.assertKeyFails(
            run_loose({SOUNDS: sounds_with_key("E"), OGG_PATH: OGG}),
            "E", "loose invalid key")

    def test_loose_valid_key_passes(self):
        self.assertPasses(
            run_loose({SOUNDS: sounds_with_key("mod_1:event-2.name"),
                       OGG_PATH: OGG}),
            "loose valid key")


if __name__ == "__main__":
    unittest.main()

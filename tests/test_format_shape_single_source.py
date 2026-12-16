#!/usr/bin/env python3
"""Single-source tests for the min/max_format shape rule (issue #65).

The integer-or-[major, minor] rule must exist exactly once, in
validate_packs, returning (major, minor, explicit_minor) or None.
fix_effects_pack must reuse that core (keeping its SystemExit refusal)
and the validator must keep appending an error and returning None.
Before the refactor this file fails: validate_packs has no pure
norm_format and fix_effects_pack carries its own _is_int/_min_major
copy, so the two can drift (the #42 class of bug).

Run: python -m unittest tests.test_format_shape_single_source
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import fix_effects_pack  # noqa: E402
import validate_packs  # noqa: E402

VALUES = [
    46, 97, 1, 0, -1,
    True, False,
    88.0, 46.5,
    "88", "", None,
    [], [46], [46, 0], [46, 1], [88, 0],
    [0, 0], [-1, 0], [46, -1],
    [46, 0, 0], [[46], 0], [True, 0], [46, True],
    [46.0, 0], [88, "0"], {"major": 88}, (46, 0),
]


class SingleSourceTest(unittest.TestCase):
    def test_shared_core_exists_and_is_the_same_object(self):
        self.assertTrue(
            hasattr(validate_packs, "norm_format"),
            "validate_packs must expose the pure shared norm_format core",
        )
        self.assertIs(
            fix_effects_pack.norm_format,
            validate_packs.norm_format,
            "fix_effects_pack must reuse validate_packs.norm_format, "
            "not carry its own copy of the format-shape rule",
        )

    def test_fix_effects_does_not_define_its_own_is_int(self):
        if "_is_int" in vars(fix_effects_pack):
            self.assertIs(fix_effects_pack._is_int, validate_packs._is_int)


class AgreementTest(unittest.TestCase):
    def test_callers_agree_on_every_value(self):
        for value in VALUES:
            with self.subTest(value=value):
                expected = validate_packs.norm_format(value, False)
                try:
                    major = fix_effects_pack._min_major(value)
                except SystemExit:
                    major = None
                if expected is None:
                    self.assertIsNone(major)
                else:
                    self.assertEqual(major, expected[0])

    def test_shared_core_is_pure_and_max_semantics_hold(self):
        errors_before = list(validate_packs.errors)
        self.assertEqual(validate_packs.norm_format(97, True),
                         (97, validate_packs.ANY_MINOR, False))
        self.assertEqual(validate_packs.norm_format([97], True),
                         (97, validate_packs.ANY_MINOR, False))
        self.assertEqual(validate_packs.norm_format([97, 1], True), (97, 1, True))
        self.assertEqual(validate_packs.norm_format(88, False), (88, 0, False))
        self.assertEqual(validate_packs.norm_format([46], False), (46, 0, False))
        self.assertEqual(validate_packs.norm_format([46, 0], False), (46, 0, True))
        self.assertIsNone(validate_packs.norm_format(True, False))
        self.assertIsNone(validate_packs.norm_format(88.0, False))
        self.assertEqual(validate_packs.errors, errors_before,
                         "the shared core must not record errors; callers report")

    def test_callers_keep_their_refusal_styles(self):
        validate_packs.errors.clear()
        self.assertIsNone(
            validate_packs._norm_format("where", "min_format", True, False))
        self.assertTrue(validate_packs.errors)
        validate_packs.errors.clear()
        with self.assertRaises(SystemExit) as cm:
            fix_effects_pack._min_major(True)
        self.assertIn("min_format", str(cm.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)

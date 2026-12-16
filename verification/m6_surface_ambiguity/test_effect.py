"""Verify assistant-facing claims separately from owner-only coordinates."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import effect_note
import patch_check
import verify
from hashlib import sha256


def safe(test, note):
    test.assertIs(note["read_only"], True)
    test.assertIs(note["edit_authorized"], False)
    test.assertIs(note["trial_authorized"], False)
    test.assertEqual(note["writes"], 0)
    test.assertEqual(note["health"], "unknown")
    test.assertIsNone(note["target"])
    test.assertIsNone(note["perceived_difference"])
    test.assertEqual(note["unit"], "mm")
    enc = json.dumps(note, allow_nan=False, separators=(",", ":"))
    test.assertNotRegex(enc.lower(), "origin_xy|file|hash|session|credential|ticket|token|barycentric|sha256|path")
    return len(enc)


class EffectNote(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        row = json.loads((HERE/"EFFECT.json").read_bytes())
        cls.pairs = row["pairs"]
        cls.proof = row["independent"]
        cls.geometry = json.loads((HERE/"profile.json").read_bytes())

    def test_missing_or_non_owner_input(self):
        for a, b in ((None, None), ((), ()), ([], None), ({"target": "a"}, {"target": "b"}),
                     ((None,)*5, (None,)*5), (7, 8)):
            note, point = effect_note.explain(a, b)
            safe(self, note)
            self.assertEqual(note["status"], "unknown")
            self.assertIsNone(point)
            self.assertNotIn("estimated_changes_mm", note)

    def test_summary_is_not_authority(self):
        self.assertEqual(len(self.pairs), 10)
        for case, row in self.pairs.items():
            note = row["note"]
            self.assertEqual(safe(self, note), row["length_bytes"])
            if case in ("distant", "self"):
                self.assertEqual(note["status"], "equal_local_axial_effect")
                self.assertEqual(note["reference_identity_equal"], case == "self")
            elif case in ("interior", "reverse"):
                self.assertEqual(note["status"], "supported_difference")
                self.assertTrue(note["stations_and_projections_equal"])
            else:
                self.assertEqual(note["status"], "unknown")
                self.assertNotIn("square_side_px", note)

    def test_order_is_material(self):
        a = self.pairs["interior"]["note"]
        b = self.pairs["reverse"]["note"]
        self.assertEqual(a, dict(b, estimated_changes_mm=b["estimated_changes_mm"][::-1]))
        patch_check.compare_note(a, self.proof, self.geometry)
        with self.assertRaises(ValueError):
            patch_check.compare_note(b, self.proof, self.geometry)

    def test_bad_numbers_or_claims(self):
        original = self.pairs["interior"]["note"]
        for key, value in (("minimum_separation_mm", 0.02431), ("square_side_px", 10.5),
                           ("unit", "cm"), ("target", "left"), ("trial_authorized", True),
                           ("edit_authorized", True), ("writes", 1), ("read_only", False),
                           ("covered_faces", 7), ("perceived_difference", True),
                           ("health", "healthy"), ("axis", "positive_toward"),
                           ("reference_identity_equal", True),
                           ("stations_and_projections_equal", False)):
            with self.subTest(field=key), self.assertRaises(ValueError):
                patch_check.compare_note(dict(original, **{key: value}), self.proof, self.geometry)

    def test_integrity_and_scope(self):
        name = "EFFECT.json"
        raw = (HERE/name).read_bytes()
        row = dict(file=name, bytes=len(raw), sha256=sha256(raw).hexdigest())
        self.assertEqual(verify.checked(HERE, [row]), dict(files=1, bytes=len(raw)))
        cases = [[row, row], [dict(row, bytes=1)], [dict(row, sha256="0"*64)]]
        for rel in ("/outside", "../outside", "./EFFECT.json", "file:alternate", "x\\y"):
            cases.append([dict(row, file=rel)])
        for inputs in cases:
            with self.assertRaises(ValueError):
                verify.checked(HERE, inputs)

    def test_wrong_source_depth(self):
        changed = deepcopy(self.geometry)
        changed["native"][1]["reads"][1]["front"]["depth_m"] += 0.000001
        with self.assertRaises(ValueError):
            patch_check.compare_note(self.pairs["interior"]["note"], self.proof, changed)


if __name__ == "__main__":
    unittest.main()

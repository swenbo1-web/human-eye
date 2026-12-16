"""Portable evidence, counterfactual readbacks and safe abstention."""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import json
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import check_profile
from compare_estimates import compare, exposure
import outcomes


def sample():
    return json.loads((HERE/"profile.json").read_bytes())


class Lateral(unittest.TestCase):
    def test_identity_without_inference(self):
        result = check_profile.check()
        self.assertEqual(result["actual_station_values"], 4)
        self.assertAlmostEqual(result["off_axis_depth_difference_mm"], .068718471084)
        self.assertEqual(result["within_same_domain_remote_difference_mm"], 0)

    def test_evidence_and_permissions(self):
        for inp in ((None, None), (None, ()), ((), ()), (dict(), ())):
            result = compare(*inp)
            self.assertEqual(result["status"], "unknown")
            self.assertFalse(result["writes"] or result["trial_authorized"] or
                             result["geometry_edit_authorized"] or result["target_authorized"])
            self.assertIsNone(result["preferred_reference"])

    def test_no_substitute(self):
        for k, v in (("trial_authorized", True), ("writes", 1), ("read_only", False)):
            with self.assertRaises(ValueError):
                check_profile.calculate(dict(sample(), **{k: v}))
        data = sample()
        data["profile"]["lines"][0]["change_mm"] = 0.
        with self.assertRaises(ValueError):
            check_profile.calculate(data)

    def test_oblique_mismatch(self):
        data = sample()
        data["native"][1]["reads"][1]["oblique"]["triangle"] += 1
        with self.assertRaises(ValueError):
            check_profile.calculate(data)

    def test_unrounded(self):
        data = sample()
        data["native"][0]["reads"][1] = data["native"][0]["reads"][2]
        with self.assertRaises(ValueError):
            check_profile.calculate(data)

    def test_full_threshold(self):
        for x in product(map(F, (-4, -1, 0, 1, 2, 3)), repeat=3):
            for t in (F(0), F(1), F(3, 2)):
                ratio = sum(check_profile.fraction([s*u for u in x], t) for s in (1, -1))
                self.assertEqual(exposure(x, t), ratio)
                self.assertTrue(0 <= ratio <= 1)


class Consequences(unittest.TestCase):
    def test_labelled_readbacks(self):
        r = outcomes.check()
        self.assertEqual((r["grid_runs"], r["initially_asked"]), (144, 128))
        self.assertEqual(r["B"]["distinct_over_mm"]["0.021"], 75)
        self.assertEqual(r["B"]["recovered"], 13)
        self.assertEqual(r["A"]["rejected"], 14)

    def test_duplicated_grid(self):
        rows = json.loads((HERE/"trials.json").read_bytes())
        with self.assertRaises(ValueError):
            outcomes.tally(rows[1:]+rows[1:2])

    def test_coordinate_swapped(self):
        first = json.loads((HERE/"trials.json").read_bytes())[0]
        for v in first["ticks"].values():
            v.clear()
        with self.assertRaises((KeyError, ValueError)):
            outcomes.reconstruct(first)


if __name__ == "__main__":
    unittest.main()

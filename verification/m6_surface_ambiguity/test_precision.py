"""Tests for the post-discovery proofs and alternative representations."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
import json
from pathlib import Path
import random
import sys
import time
import unittest
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import audit
import baseline
import certificate
import precision_advice as note
from carrier import proposal, encode
from independent import rational_triangle
from matched import basis, original, propose
from regularity import with_normal_guard, normal_change
from representation import metric
from ring import chain, NoRoute, refine
from human_eye_plugin.reference_snapshot import digest
from dataclasses import asdict


class Advisory(unittest.TestCase):
    def test_closed_form(self):
        rng = random.Random(7506)
        for _ in range(1500):
            active = [bool(rng.getrandbits(1)) for _ in range(3)]
            active[rng.randrange(3)] = True
            r = [F(rng.randrange(2, 20) if v else rng.randrange(-2, 3), 64) for v in active]
            k = F(rng.randrange(1, 65), 64)
            b = [v*k if a else 0 for v, a in zip(r, active)]
            gap, peak, area = rational_triangle(r, b)
            self.assertEqual(note._tails(r, k, active), (area, peak))
            self.assertEqual(gap, peak)

    def test_no_evidence(self):
        r = note.review(None)
        self.assertFalse(r["trial_authorized"])
        self.assertIsNone(r["axial"])
        self.assertEqual(note.review(1)["status"], "unknown")

    def test_constant_case(self):
        for s in [-1, 1]:
            obj = note._evaluate([s*.4, s*.4, -s*.008], [[0, 1, 2]], [1.], [0, 1], .5, .008)
            row = obj["axial"]
            self.assertAlmostEqual(row["area_with_increase_mm2"], 4/5929, 8)
            self.assertAlmostEqual(row["worst_increase_upper_mm"], 1/255, 9)
            self.assertIsNone(row["accepted_error_budget_mm"])
            self.assertFalse(row["positive_common_fraction_can_meet_zero_increase"])
        with self.assertRaises(ValueError):
            note._evaluate([.4, -.4, -.008], [[0, 1, 2]], [1.], [0, 1], .5, .008)

    def test_owner_context(self):
        current, old, points, scope = baseline.carriers()
        report = {}
        level = baseline._study(current, old, points, scope, scope.region, time.perf_counter()+15., report)
        report["stage"] = "complete"
        study = dict(report=report, candidate=level, status="bounded_estimate", read_only=True,
                     geometry_edit_authorized=False, trial_authorized=False, health="unknown", writes=0,
                     source_scope_sha256=digest(asdict(scope)))

        def consume(a):
            return note.review((current, old, points[2], scope, a))

        valid = consume(study)
        self.assertTrue(valid["axial"]["any_distance_increase"])
        self.assertFalse(valid["geometry_edit_authorized"])
        for d in [dict(status="unknown"), dict(writes=1), dict(trial_authorized=True),
                  dict(source_scope_sha256="a"*64), dict(geometry_edit_authorized=True),
                  dict(report=dict(report, affected_faces=report["affected_faces"][1:])),
                  dict(candidate=dict(level, numerator=1)), dict(candidate=None)]:
            self.assertIsNone(consume(dict(study, **d))["axial"])


class Witness(unittest.TestCase):
    def test_check(self):
        result = audit.run()
        self.assertGreater(result["coarse"]["0"]["lower_mm2"], 109.52)
        self.assertGreater(result["coarse"]["1/2000"]["lower_mm2"], 99.73)
        self.assertLess(result["encoded"]["stored_values"]["1.0"]["excess_upper_mm2"], 92.187)

    def test_pinned_input(self):
        d = json.loads((HERE/"bound.json").read_bytes())
        d["input"]["xyzr"][0][0] += .002
        with self.assertRaises(ValueError):
            certificate.check(d)
        d = json.loads((HERE/"bound.json").read_bytes())
        d["bounds"]["0"][0][0].append([0, -1])
        with self.assertRaises(ValueError):
            certificate.check(d)

    def test_bad_refinement(self):
        core = json.loads((HERE/"bound.json").read_bytes())["input"]
        capture = json.loads((HERE/"capture.json").read_bytes())
        for key in ("faces", "basis_m", "parents", "cuts"):
            d = deepcopy(capture)
            if key == "faces":
                d[key][0].reverse()
            elif key == "basis_m":
                d[key][0][2] = 3.
            elif key == "parents":
                d[key][0] = len(core["faces"])-1
            else:
                d[key][0][-1] = 0.
            with self.assertRaises(ValueError):
                audit.mapping(core, d)

    def test_hidden_interior_angle_violation(self):
        # Positive values at both ends do not prove the polynomial positive.
        with self.assertRaises(ValueError):
            audit.positive([F(1, 10), -1, 1])
        audit.positive([F(26, 100), F(-1), F(1)])


class Layout(unittest.TestCase):
    def test_finite_optimum_vs_exhaustion(self):
        rng = np.random.default_rng(25)
        for cycle in (False, True):
            for _ in range(60):
                a = rng.integers(-7, 8, (4, 3, 3)).astype(float)
                a[rng.random(a.shape) < .4] = -np.inf
                expected = -np.inf
                for labels in product(range(3), repeat=4 if cycle else 5):
                    v = sum(a[i, labels[i], labels[(i+1) % len(labels)]] for i in range(4))
                    expected = max(v, expected)
                if not np.isfinite(expected):
                    with self.assertRaises(NoRoute):
                        chain(list(a), cycle)
                    continue
                labels, value = chain(list(a), cycle)
                self.assertEqual(expected, value)
                self.assertEqual(value, sum(a[i, labels[i], labels[(i+1) % len(labels)]]
                                            for i in range(4)))

    def test_route_constraints(self):
        data, _ = original()
        x, f, free, n = data
        with self.assertRaises(NoRoute):
            refine(data, 22)
        for invalid in (0., 2.):
            y = x.copy()
            y[~free, 3] = invalid
            with self.assertRaises(NoRoute):
                refine((y, f, free, n))

    def test_rebuild(self):
        data, cuts, parents, lift, evidence = proposal()
        self.assertEqual(len(cuts), 71)
        self.assertEqual(len(parents), 366)
        self.assertEqual(evidence["route"]["cycles"], 1)
        self.assertNotIn(1., [t for _, t in cuts.values()])
        self.assertTrue(evidence["unrounded"]["verified"])
        self.assertEqual(evidence["unrounded"]["harm_mm"], 0)
        self.assertLess(evidence["unrounded"]["excess_mm2"], 92.187)
        self.assertLess(evidence["normal"]["max_regression_deg"], 1e-7)
        self.assertTrue(np.all(lift[138:] == 0))
        xs = data[0][:, 2]
        corrected = encode(xs/1000., (xs+lift)/1000.)
        self.assertTrue(np.array_equal(encode(xs/1000., corrected), corrected))

    def test_scaled_hinge(self):
        data, _ = original()
        d = basis(data, .535, 15., 4., 7., oriented=True)
        b = propose(with_normal_guard(d, divisions=20, reserve=.00002))
        self.assertLess(metric(data, b)["added_deg"], 4.000001)
        self.assertLess(normal_change(data, b)["max_regression_deg"], 1.e-7)


if __name__ == "__main__":
    unittest.main()

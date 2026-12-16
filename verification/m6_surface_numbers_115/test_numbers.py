"""Generated, owner-only numeric reporting controls. No Blender or archive."""
import copy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / "m6_reference_surface_114")]
from test_context import capture, digest, encode, mesh
from test_scope import generated
from human_eye_plugin.reference_neighbourhood import analyse_current
from human_eye_plugin.reference_numbers import _chord, _surface_numbers
from human_eye_plugin.reference_owner import review_region
from human_eye_plugin.reference_snapshot import open_snapshot
from human_eye_plugin.reference_surface_plan import MAX_BEND_DEG, study_registered_surface


def summary(bundle, study=None):
    return _surface_numbers(json.loads(bundle["profile"]), json.loads(bundle["observation"]),
                            analyse_current(**bundle), study, MAX_BEND_DEG)


def size(data):
    return len(json.dumps(data, separators=(",", ":"), allow_nan=False).encode())


def rewrite(bundle, fn):
    p, o, live = [json.loads(bundle[k]) for k in ("profile", "observation", "live")]
    fn(p, o)
    live["evidence_sha256"] = digest(o)
    return dict(bundle, profile=encode(p), observation=encode(o), live=encode(live),
                profile_sha256=digest(p), live_sha256=digest(live))


def vertical():
    source = capture(mesh(-.002))
    surface, _ = open_snapshot(**source)

    def adjust(p, o):
        for line in (p["profile"], o["profile"]):
            line["image_axis"] = "y"
        for i, y in enumerate((251.5, 307.75, 320., 346.125, 371.)):
            if i == 2:
                continue
            point = p["profile"]["stations"][i]["point"]
            xy = [320., y]
            j, w, depth, target, tilt = surface.dual_hit(xy)
            point.update(pixel=xy, triangle=j, polygon=j, ordered_vertices=surface.faces[j].tolist(),
                         loop_indices=surface.mesh["triangle_loops"][j].tolist(),
                         barycentric=w.tolist(), world_m=(w@surface.world[surface.faces[j]]).tolist())
            for view, pixel, value in (("front", xy, depth), ("oblique", target.tolist(), tilt)):
                point[view].update(pixel=pixel, triangle=j, depth_m=value, barycentric=w.tolist())
            o["profile"]["stations"][i].update(pixel=xy, triangle=j, depth_m=depth)
    return rewrite(source, adjust)


class CurrentReport(unittest.TestCase):
    def test_nonuniform_chord(self):
        self.assertEqual(_chord([2, 5, 4, 5, 10], [-1, 0, 1, 5, 7]), [0., 2., 0., -3., 0.])
        self.assertEqual(_chord([2.], [1.]), [None])

    def test_read_only_without_intent(self):
        result = summary(capture(mesh(-.002)))
        self.assertEqual("measured", result["status"])
        self.assertEqual(result["reason"], "no_designated_reference")
        self.assertIsNone(result["reference"])
        self.assertIsNone(result["estimate"])
        self.assertFalse(result["chord_is_target"])
        self.assertEqual(result["current"]["primary_fit"]["status"], "review_shape")
        self.assertEqual(result["writes"], 0)
        for k in ("trial_authorized", "geometry_edit_authorized"):
            self.assertIs(result[k], False)

    def test_sign_is_in_camera_axes(self):
        for h, sign in ((-.002, "deeper"), (.002, "nearer"), (0., "unresolved")):
            r = summary(capture(mesh(h)))["current"]
            self.assertEqual(r["chord_check"]["primary_relative_to_endpoints"], sign)
            self.assertEqual(r["image_axis"], "x")
            self.assertEqual(r["primary_index"], 2)
            self.assertEqual(r["mm_per_px"], 100/640)
            self.assertAlmostEqual(r["span_mm"], 4 * 352/13 * .15625)
            self.assertIsNone(r["absolute_uncertainty_mm"])
            self.assertEqual(r["stations"][2]["offset_mm"], 0.)
            self.assertEqual(r["stations"][0]["minus_chord_mm"], 0.)

    def test_vertical_uses_actual_pixels(self):
        result = summary(vertical())["current"]
        self.assertEqual(result["image_axis"], "y")
        self.assertEqual(result["span_mm"], (371-251.5)*.15625)
        rows = result["stations"]
        self.assertEqual(rows[1]["pixel"], [320., 307.75])
        self.assertEqual(rows[1]["offset_mm"], -12.25*.15625)
        for row in rows:
            a, b = rows[0]["depth_mm"], rows[-1]["depth_mm"]
            t = (row["pixel"][1]-251.5)/(371.-251.5)
            self.assertAlmostEqual(row["minus_chord_mm"], row["depth_mm"] - (1-t)*a - t*b, places=7)

    def test_nonzero_error_is_not_a_resolution(self):
        def shift(p, o):
            o["point"]["world_m"][0] += 3.e-6
            o["profile"]["stations"][3]["depth_m"] -= 4.e-6
            p["profile"]["stations"][1]["point"]["oblique"]["native_hit_error_mm"] = .002
        current = summary(rewrite(capture(mesh()), shift))["current"]
        self.assertAlmostEqual(current["primary_world_gap_mm"], .003)
        self.assertAlmostEqual(current["stations"][3]["m4_depth_gap_mm"], .004)
        self.assertAlmostEqual(current["stations"][1]["native_gap_mm"], .002)
        self.assertAlmostEqual(current["chord_check"]["max_m4_m6_gap_mm"], .004)
        self.assertEqual(current["match_limit_mm"], .008)

    def test_primary_only_has_no_line(self):
        c = summary(capture(mesh(), profile=False))["current"]
        self.assertEqual((len(c["stations"]), c["primary_index"]), (1, 0))
        for k in ("image_axis", "span_mm", "chord_check"):
            self.assertIsNone(c[k])
        self.assertIsNone(c["stations"][0]["minus_chord_mm"])

    def test_missing_station_unknown(self):
        def drop(p, _):
            p["profile"]["stations"].pop()
        item = summary(rewrite(capture(mesh()), drop))
        self.assertEqual(item["status"], "unknown")
        self.assertIsNone(item["current"])
        self.assertIsNone(item["estimate"])

    def test_stale_proof_no_fallback(self):
        result = summary(dict(capture(mesh()), live_sha256="0"*64))
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["current"])
        self.assertEqual(result["reason"], "owner_digest_mismatch")

    def test_wrong_pixel_same_face_rejected(self):
        def shift(p, _):
            p["profile"]["stations"][3]["point"]["pixel"][0] += .001
        self.assertIsNone(summary(rewrite(capture(mesh()), shift))["current"])

    def test_nan_in_untrusted_point(self):
        raw = capture(mesh())
        p = json.loads(raw["profile"])
        p["profile"]["stations"][0]["point"]["oblique"]["depth_m"] = float("nan")
        payload = json.dumps(p, allow_nan=True).encode("ascii")
        d = summary(dict(raw, profile=payload, profile_sha256=sha256(payload).hexdigest()))
        self.assertEqual(d["status"], "unknown")
        self.assertIsNone(d["current"])
        size(d)

    def test_numeric_flag_is_boolean_owner_option(self):
        for value in (1, "true", {}, [], None):
            with self.assertRaisesRegex(ValueError, "invalid_numbers_option"):
                review_region(owner_session=None, binding_pin=None, workspace=None, host_port=None,
                              region_xyxy_px=None, include_numbers=value)


class ReferenceReport(unittest.TestCase):
    def setUp(self):
        self.data, self.now, self.old, self.scope, self.points = generated()

    def study(self, scope=None, *, option=True, signature=None):
        scope = scope or self.scope
        # Isolate registered file loading here. The separate real owner run
        # exercises both immutable registrations and the actual installation.
        with patch("human_eye_plugin.reference_surface_plan._previous", return_value=self.old):
            return study_registered_surface(snapshot=self.data, registration=None, intent=None, scope=scope,
                        scope_sha256=signature or digest(asdict(scope)), deadline=time.perf_counter()+20.,
                        include_numbers=option)

    def test_projection_matches_corner_motion(self):
        study = self.study()
        r = summary(self.data, study)
        e = r["estimate"]
        self.assertIsNotNone(e)
        self.assertEqual(e["outcome"], "partial_only_under_limits")
        self.assertIn("peak_mm", e["insufficient_limits"])
        self.assertLessEqual(e["peak_mm"], self.scope.peak_mm)
        self.assertLessEqual(e["total_mm"], self.scope.total_mm)
        self.assertEqual(e["fixed_control_points"], len(self.scope.held))
        self.assertGreater(e["fixed_boundary_vertices"], 0)
        z0 = self.now.world[:, 2] * 1000
        z1 = self.old.world[:, 2] * 1000
        zf = z0.copy()
        moving = study["report"]["vertices"]
        zf[moving] += (z1[moving] - z0[moving]) * e["fraction"]
        for i, point in enumerate(self.points):
            ids = point["ordered_vertices"]
            w = np.array(point["barycentric"])
            d = r["reference"]["stations"][i]["current_minus_target_mm"]
            self.assertAlmostEqual(d, w @ (z1-z0)[ids])
            self.assertAlmostEqual(e["station_depth_change_mm"][i], w @ (z0-zf)[ids])
            self.assertAlmostEqual(e["station_remaining_mm"][i], w @ (z1-zf)[ids])
        self.assertLess(size(r), 4096)
        for s in ("sha256", "token", "path", "port", "session", "ordered_vertices", "world_m",
                  "object_name", "photo_ref", "barycentric", "ticket", "credential", "Synthetic"):
            self.assertNotIn('"'+s+'"', json.dumps(r))

    def test_fixed_corners_cannot_be_scaled(self):
        # An edge station with a sub-repeat, non-zero corner and active corners.
        # Keep the historic projected chart identical while varying axial depth.
        v = self.points[0]["ordered_vertices"]
        z0 = self.now.world[:,2]
        fixed = next(j for j in v if abs(self.old.world[j,2] - z0[j]) < .000001)
        world = self.old.world.copy()
        world[fixed,2] = z0[fixed] + .000012
        self.old = type(self.old)(dict(self.old.mesh, world=world), self.old.source, self.old.cameras)
        r = summary(self.data, self.study())
        e = r["estimate"]
        expected_wrong = -e["fraction"] * r["reference"]["stations"][0]["current_minus_target_mm"]
        self.assertGreater(abs(e["station_depth_change_mm"][0] - expected_wrong), 1.e-6)

    def test_diagnostic_not_an_estimate(self):
        r = summary(self.data, self.study(replace(self.scope, radius_mm=.1)))
        self.assertEqual(r["status"], "measured")
        self.assertEqual(r["reason"], "radius_exceeded")
        self.assertEqual(r["reference"]["status"], "unknown")
        self.assertIsNotNone(r["reference"]["stations"][2]["current_minus_target_mm"])
        self.assertIsNone(r["estimate"])

    def test_stale_scope_consumes_no_reference(self):
        r = summary(self.data, self.study(signature="0"*64))
        self.assertIsNone(r["estimate"])
        self.assertIsNone(r["reference"]["stations"])
        self.assertEqual(r["reason"], "missing_or_changed_scope")

    def test_no_difference_no_scale(self):
        self.old = self.now
        self.scope = replace(self.scope, historical_sha256=self.scope.current_sha256)
        r = summary(self.data, self.study())
        self.assertEqual(r["reason"], "no_supported_anchor")
        self.assertIsNone(r["estimate"])
        self.assertTrue(all(x["current_minus_target_mm"] == 0 for x in r["reference"]["stations"]))

    def test_default_result_equal_except_private_observations(self):
        original = self.study(option=False)
        optional = self.study()
        self.assertIn("sample_projection", optional["report"])
        del optional["report"]["sample_projection"]
        self.assertEqual(original, optional)

    def test_reference_cannot_grant_authority(self):
        study = self.study()
        for key in ("trial_authorized", "geometry_edit_authorized", "writes"):
            with self.assertRaisesRegex(ValueError, "invalid_study"):
                summary(self.data, dict(study, **{key: True}))
        with self.assertRaisesRegex(ValueError, "different_study"):
            summary(self.data, dict(study, binding_sha256="0"*64))

    def test_matched_inputs_stay_unchanged(self):
        original = copy.deepcopy(self.data)
        before = self.now.world.copy(), self.old.world.copy()
        report = self.study()
        frozen = copy.deepcopy(report)
        summary(self.data, report)
        self.assertEqual(report, frozen)
        self.assertEqual(self.data, original)
        for initial, final in zip(before, (self.now.world, self.old.world)):
            np.testing.assert_array_equal(initial, final)


if __name__ == "__main__":
    unittest.main()

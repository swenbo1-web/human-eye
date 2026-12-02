import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np

from human_eye_plugin.contour_rank import (
    View, _SurfaceSupport, _opposing_contour, _opposing_section, _opposing_view,
)


class OpposingContourTests(unittest.TestCase):
    def setUp(self):
        self.view = View(0, (0., 0., 0.), 10., 1., 10, 10)
        self.world = np.array([
            [2., -.75, -2.7], [2., .75, -2.7], [2., .75, 2.7], [2., -.75, 2.7],
            [-2., -.75, -2.7], [-2., .75, -2.7], [-2., .75, 2.7], [-2., -.75, 2.7],
        ])
        self.faces = np.array([
            [0, 1, 2], [0, 2, 3], [4, 7, 6], [4, 6, 5], [0, 3, 7], [0, 7, 4],
        ])
        self.front = {"pixel_rc": [4, 4], "triangle": 1, "xyz_world": [2., -.5, .5]}
        self.back = {"pixel_rc": [4, 5], "triangle": 2, "xyz_world": [-2., -.5, .5]}

    def trace(self, world, faces):
        surface = _SurfaceSupport(world, faces, 1., lambda: None)
        surface._index()
        return _opposing_section(surface, self.view, self.front, self.back, -1, 1e-7)

    def test_section_proof_requires_original_oriented_manifold_edges(self):
        proof = self.trace(self.world, self.faces)
        self.assertEqual(proof["triangles"][0], self.front["triangle"])
        self.assertEqual(proof["triangles"][-1], self.back["triangle"])
        self.assertAlmostEqual(proof["length_world"], 4.5)
        self.assertEqual(proof["endpoint_distance_world"], 4.)
        soup = self.world[self.faces].reshape(-1, 3)
        soup_faces = np.arange(self.faces.size).reshape(-1, 3)
        np.testing.assert_array_equal(self.world[self.faces], soup[soup_faces])
        self.assertIsNone(self.trace(soup, soup_faces))
        self.assertIsNone(self.trace(self.world, np.vstack((self.faces, self.faces[4]))))
        reversed_face = self.faces.copy()
        reversed_face[4] = reversed_face[4, ::-1]
        self.assertIsNone(self.trace(self.world, reversed_face))

    def test_camera_pair_requires_unchanged_row_and_mirrored_column(self):
        rear = replace(self.view, yaw=180)
        self.assertTrue(_opposing_view(self.view, rear))
        self.assertFalse(_opposing_view(self.view, replace(rear, yaw=155)))
        self.assertFalse(_opposing_view(self.view, replace(rear, width=12)))
        self.assertFalse(_opposing_view(self.view, replace(rear, pivot=(0., 0., 1.))))

        class FlippedUp(View):
            up = np.array([0., 0., -1.])

        flipped = FlippedUp(rear.yaw, rear.pivot, rear.near, rear.step, rear.width, rear.height)
        self.assertFalse(_opposing_view(self.view, flipped))


class OpposingPoolTests(unittest.TestCase):
    def setUp(self):
        self.views = {yaw: View(yaw, (0., 0., 0.), 10., 1., 80, 80)
                      for yaw in (0, -25, 180, 155)}
        self.depths = {yaw: np.full((80, 80), np.inf) for yaw in self.views}
        self.depths[0][:, 4:6] = 5.
        self.depths[180][:, 74:76] = 5.
        self.surface = _SurfaceSupport(np.eye(3), np.array([[0, 1, 2]]), 1., lambda: None)
        self.published = [[self.hit(0, 79, 40)]]
        self.receipts = []
        self.region(0, (180, 155), range(1, 72), 75)

    @staticmethod
    def hit(yaw, row, column):
        return {"yaw": yaw, "pixel_rc": [row, column], "triangle": 0 if yaw <= 0 else 1,
                "camera_ray_distance_world": 5.}

    def region(self, ordinal, yaws, rows, column):
        region = {"kind": "localized_outline_turn", "status": "suggested_review",
                  "sign": "outward_of_local_profile", "_independent_detection_yaws": yaws}
        samples = [self.hit(yaw, row, column) for yaw in yaws for row in rows]
        self.receipts.append((region, samples))
        return ordinal, region, samples

    def prove(self, retained, supplement):
        def current(samples, *, allowed_yaws):
            return [hit for hit in samples if hit["yaw"] in allowed_yaws]

        return _opposing_contour(retained, self.published, self.receipts, self.views, self.depths,
                                 self.surface, current, 1e-7, supplement=supplement)

    @patch("human_eye_plugin.contour_rank._opposing_section", return_value={"triangles": [0, 1]})
    def test_retained_proof_finishes_before_supplement_is_examined(self, trace):
        retained = self.region(2, (0, -25), range(1, 4), 4)
        supplemental = self.region(10, (0, -25), range(10, 13), 4)
        examined = []
        result, audit = self.prove([retained], lambda: (examined.append(supplemental) or examined, []))
        self.assertEqual(result[0], 2)
        self.assertEqual(audit["selected_pool"], "retained")
        self.assertEqual(audit["retained_path_attempts"], 3)
        self.assertEqual(audit["supplemental_path_attempts"], 0)
        self.assertEqual(trace.call_count, 3)
        self.assertEqual(examined, [])

    @patch("human_eye_plugin.contour_rank._opposing_section", return_value={"triangles": [0, 1]})
    def test_supplement_reuses_same_row_searches_and_states_original_ordinals(self, trace):
        ordinal, retained, _ = self.region(4, (0, -25), range(1, 4), 4)
        supplemental = self.region(11, (0, -25), range(1, 5), 4)
        # The retained summary's excerpt has no certified anchor.
        retained = (ordinal, retained, [self.hit(-25, 1, 4)])
        result, audit = self.prove([retained], lambda: ([supplemental], []))
        self.assertEqual(result[0], 11)
        self.assertEqual(audit["selected_merged_ordinal"], 11)
        self.assertNotIn("selected_detail_ordinal", audit)
        self.assertEqual(audit["selected_path_attempts"], [1, 2, 3, 4])
        self.assertEqual(audit["retained_path_attempts"], 3)
        self.assertEqual(audit["supplemental_path_attempts"], 1)
        self.assertEqual(audit["path_cache_reuses"], 3)
        self.assertEqual(trace.call_count, 4)

    @patch("human_eye_plugin.contour_rank._opposing_section", return_value=None)
    def test_path_limit_applies_across_both_pools(self, trace):
        retained = self.region(5, (0, -25), range(1, 19), 4)
        supplemental = self.region(15, (0, -25), range(19, 40), 4)
        result, audit = self.prove([retained], lambda: ([supplemental], []))
        self.assertIsNone(result)
        self.assertEqual(audit["decision"], "row_attempt_limit")
        self.assertEqual(audit["retained_path_attempts"], 18)
        self.assertEqual(audit["supplemental_path_attempts"], 14)
        self.assertTrue(audit["supplemental_index_reused"])
        self.assertEqual(trace.call_count, 32)

    @patch("human_eye_plugin.contour_rank._opposing_section", return_value={"triangles": [0, 1]})
    def test_two_independently_proven_supplemental_regions_are_ambiguous(self, trace):
        first = self.region(11, (0, -25), range(1, 4), 4)
        second = self.region(15, (0, -25), range(8, 11), 4)
        result, audit = self.prove([], lambda: ([first, second], []))
        self.assertIsNone(result)
        self.assertEqual(audit["decision"], "multiple_proven_regions")
        self.assertEqual(audit["qualified_merged_ordinals"], [11, 15])
        self.assertNotIn("selected_merged_ordinal", audit)
        self.assertEqual(trace.call_count, 6)

    def test_cancelled_retained_phase_does_not_examine_supplement(self):
        def stop():
            raise TimeoutError("whole shape scan cancelled")

        self.surface.check = stop
        with self.assertRaises(TimeoutError):
            self.prove([], lambda: self.fail("supplement was examined after cancellation"))

if __name__ == "__main__":
    unittest.main()

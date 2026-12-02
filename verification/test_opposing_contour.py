import unittest
from dataclasses import replace

import numpy as np

from human_eye_plugin.contour_rank import View, _SurfaceSupport, _opposing_section, _opposing_view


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


if __name__ == "__main__":
    unittest.main()
